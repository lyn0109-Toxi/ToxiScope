"""SAR decoration preserves native tabs, recorded counts and exact exports."""
import base64
from collections import Counter
from copy import deepcopy
from io import BytesIO
import re
from unittest.mock import patch

from PIL import Image
import pytest
from streamlit.testing.v1 import AppTest

from presentation import result_design
from test_language_ui import _download_capture, _named_assessment, _switch
from test_motion_ui import (
    _animation_end, _animation_state, _base_rules, _class, _markup,
    _media_block, _motion_styles, _selector_parts,
)


KINDS = ("evidence", "properties", "impurities", "export")
EXPORT_FILES = ("toxiguard-evidence.json", "toxiguard-review.txt", "toxiguard-structure-review.json",
                "toxiguard-pharmacopoeial-review.json")
RESULT_CARD_FAMILY = ':is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"],.st-key-sar-reaction-detail,.tg-evidence-inventory .tg-record,.tg-evidence-composition)'
RESULT_CARDS = '.st-key-sar-results-graphics ' + RESULT_CARD_FAMILY
RESULT_ACTIVE = '.st-key-sar-results-graphics [role="tabpanel"]:not([hidden])'
RESULT_EFFECTS = ('.st-key-sar-results-graphics [role="tab"][aria-selected="true"]::before',
                  RESULT_ACTIVE + ' .tg-result-section-art img',
                  RESULT_ACTIVE + ' ' + RESULT_CARD_FAMILY + '::after')


def test_four_result_assets_are_actual_static_local_pngs_without_external_fallback():
    assert tuple(result_design.RESULT_ASSETS) == KINDS
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Result art must stay local")) as network:
        for kind in KINDS:
            uri = result_design.result_asset_uri(kind)
            assert uri and uri.startswith("data:image/png;base64,")
            raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
            assert raw == result_design.RESULT_ASSETS[kind].read_bytes()
            with Image.open(BytesIO(raw)) as artwork:
                assert artwork.format == "PNG" and min(artwork.size) > 0
                assert getattr(artwork, "n_frames", 1) == 1
                artwork.verify()
        assert result_design.result_asset_uri("unknown") is None
        assert result_design.result_asset_uri("https://example.invalid/result.png") is None
        assert result_design.result_asset_uri("../../private/source.png") is None
        assert network.call_count == 0


def _heading_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.result_design import RESULT_ASSETS, install_result_styles, render_result_heading

    render_language_selector(extra_control=render_motion_control)
    install_motion_styles(st.session_state["ui_motion_enabled"])
    install_result_styles()
    with st.container(key="sar-results-graphics"):
        for kind in RESULT_ASSETS:
            render_result_heading(kind, st.session_state["title"], st.session_state["subtitle"])
        render_result_heading('unknown<script>', "Unknown heading must not render")


@pytest.mark.parametrize("locale,enabled", [("ko", True), ("en", False)])
def test_result_headings_preserve_localized_text_escape_markup_and_keep_images_decorative(locale, enabled):
    title = ('원문 제목 ' if locale == "ko" else 'Original title ') + '<img data-hostile="yes" src=x onerror="alert(1)">'
    subtitle = '<script>notExecutable()</script> & supplied source scope'
    app = AppTest.from_function(_heading_shell)
    for key, value in {"title": title, "subtitle": subtitle, "ui_language": locale,
                       "ui_motion_enabled": enabled}.items():
        app.session_state[key] = value
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    sections = [node for node in markup.nodes if _class(node, "tg-result-section")]
    assert [node["attrs"]["data-area"] for node in sections] == list(KINDS)
    for section in sections:
        assert section["tag"] == "section"
        descendants = [node for node in markup.nodes if section in node["ancestors"]]
        art = next(node for node in descendants if _class(node, "tg-result-section-art"))
        assert art["attrs"]["data-art-source"] == "local-png"
        assert art["attrs"]["aria-hidden"] == art["attrs"]["data-decorative"] == "true"
        image = next(node for node in descendants if node["tag"] == "img" and art in node["ancestors"])
        assert image["attrs"]["src"] == result_design.result_asset_uri(section["attrs"]["data-area"])
        assert image["attrs"]["alt"] == "" and image["attrs"]["aria-hidden"] == "true"
        assert image["attrs"]["data-decorative"] == "true" and image["attrs"]["draggable"] == "false"
        assert image["attrs"]["width"] == image["attrs"]["height"] == "44"
        copy = next(node for node in descendants if _class(node, "tg-result-section-copy"))
        assert copy["attrs"].get("aria-hidden") != "true" and art not in copy["ancestors"]
        heading = next(node for node in descendants if node["tag"] == "h3")
        assert "".join(heading["text"]) == title and subtitle in "".join(copy["text"])
        assert all("tabindex" not in node["attrs"] and "autofocus" not in node["attrs"]
                   for node in [art, image])
    assert not any(node["tag"] in {"script", "iframe"} or "data-hostile" in node["attrs"] for node in markup.nodes)
    assert not any(key.lower().startswith("on") for node in markup.nodes for key in node["attrs"])


def test_missing_result_images_keep_all_readable_headings_and_local_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(result_design, "_ASSET_DIR", tmp_path)
    monkeypatch.setattr(result_design, "RESULT_ASSETS", {kind: tmp_path / (kind + ".png") for kind in KINDS})
    with patch("requests.sessions.Session.request", side_effect=AssertionError("No remote fallback")) as network:
        assert all(result_design.result_asset_uri(kind) is None for kind in KINDS)
        app = AppTest.from_function(_heading_shell)
        app.session_state["title"], app.session_state["subtitle"] = "Readable source heading", "Original conditions remain available"
        app.run(timeout=30)
        assert not app.exception
        markup = _markup(app)
        sections = [node for node in markup.nodes if _class(node, "tg-result-section")]
        assert len(sections) == 4
        assert all("Readable source heading" in "".join(node["text"]) for node in sections)
        art = [node for node in markup.nodes if _class(node, "tg-result-section-art")]
        assert len(art) == 4 and all(node["attrs"]["data-art-source"] == "css-fallback" for node in art)
        assert not any(node["tag"] == "img" for node in markup.nodes)
        assert network.call_count == 0


def _inventory_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.screening_visuals import render_record_inventory

    render_language_selector(extra_control=render_motion_control)
    install_motion_styles(st.session_state["ui_motion_enabled"])
    render_record_inventory(st.session_state["fixture"])


def _mixed_records():
    return ([{"evidence_type": "structural screening observation", "raw_note": "rule-slot-" + str(index)} for index in range(3)]
            + [{"evidence_type": "unverified local assay assertion", "source_excerpt": "Original unverified source"} for _ in range(3)]
            + [{"evidence_type": "unsupported experimental claim", "confidence": 0.99} for _ in range(4)]
            + [None, "unparsed original slot", 17])


def test_evidence_bar_uses_actual_three_three_seven_record_slots_and_keeps_widths_static():
    fixture = {"evidence_objects": _mixed_records()}
    original = deepcopy(fixture)
    app = AppTest.from_function(_inventory_shell)
    app.session_state["fixture"] = fixture
    widths_before = None
    for locale, enabled in (("ko", True), ("en", False), ("ko", False)):
        app.session_state["ui_language"], app.session_state["ui_motion_enabled"] = locale, enabled
        app.run(timeout=30)
        assert not app.exception
        markup = _markup(app)
        bar = next(node for node in markup.nodes if _class(node, "tg-evidence-composition"))
        assert bar["attrs"]["data-inventory-state"] == "available" and bar["attrs"]["data-total-records"] == "13"
        assert bar["attrs"]["role"] == "img"
        segments = [node for node in markup.nodes if _class(node, "tg-evidence-segment")]
        counts = {node["attrs"]["data-bucket-id"]: int(node["attrs"]["data-record-count"]) for node in segments}
        assert counts == {"rule_screen": 3, "unverified_local": 3, "other": 7}
        widths = {node["attrs"]["data-bucket-id"]: float(re.fullmatch(r"width:([\d.]+)%", node["attrs"]["style"])[1])
                  for node in segments}
        assert sum(widths.values()) == pytest.approx(100)
        assert widths == {key: pytest.approx(count / 13 * 100) for key, count in counts.items()}
        assert all(node["attrs"]["aria-hidden"] == "true" for node in segments)
        assert widths_before is None or widths == widths_before
        widths_before = widths
        cards = [node for node in markup.nodes if _class(node, "tg-record")]
        assert {node["attrs"]["data-bucket-id"]: int(node["attrs"]["data-record-count"]) for node in cards} == counts
        assert all(str(count) in bar["attrs"]["aria-label"] for count in counts.values())
        rules = _base_rules("\n".join("".join(style["text"]) for style in markup.styles))
        for node in [bar] + segments + cards:
            state = _animation_state(rules, set(node["attrs"].get("class", "").split()))
            assert state.get("animation", "none") == "none" and state.get("transform", "none") == "none"
            assert state.get("opacity", "1") == "1"
        assert app.session_state["fixture"] == original


def test_confirmed_empty_record_list_and_unavailable_inventory_do_not_share_a_zero_bar():
    app = AppTest.from_function(_inventory_shell)
    app.session_state["fixture"] = {"evidence_objects": []}
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    bar = next(node for node in markup.nodes if _class(node, "tg-evidence-composition"))
    assert bar["attrs"]["data-inventory-state"] == "empty" and bar["attrs"]["data-total-records"] == "0"
    assert not any(_class(node, "tg-evidence-segment") for node in markup.nodes)
    cards = [node for node in markup.nodes if _class(node, "tg-record")]
    assert len(cards) == 3 and all(node["attrs"]["data-record-count"] == "0" for node in cards)
    for fixture in ({}, {"evidence_objects": None}):
        app.session_state["fixture"] = fixture
        app.run(timeout=30)
        assert not app.exception
        markup = _markup(app)
        assert not any(_class(node, "tg-evidence-composition") or _class(node, "tg-record") for node in markup.nodes)
        assert any("확인할 수 없습니다" in item.value for item in app.info)


def test_result_cards_keep_native_four_tab_selection_metrics_and_exact_exports_across_locales(monkeypatch):
    downloads = _download_capture(monkeypatch)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Result design must stay offline")) as network:
        app = _named_assessment()
        app.session_state["_i18n_tab_index:sar_results"] = 3
        app.run(timeout=45)
        assert not app.exception
        scientific = {key: deepcopy(app.session_state[key]) for key in
            ("results", "evidence_package", "structure_review_export", "evidence_export", "impurity_inventory_export", "pharmacopoeial_review_export")}
        files = {name: downloads[name] for name in EXPORT_FILES}
        metrics = Counter(item.value for item in app.metric if item.label in {"분자량", "Molecular weight", "cLogP", "TPSA"})
        assert len(metrics) >= 3
        for locale in ("en", "ko"):
            downloads.clear()
            _switch(app, locale)
            suffix = "_i18n_tab_widget:sar_results:" + locale
            block = next(block for block in app.get("tab_container") if block.proto.id.endswith(suffix))
            assert block.proto.tab_container.default_tab_index == 3
            assert app.session_state["_i18n_tab_index:sar_results"] == 3
            assert app.session_state[suffix] == ("Review and export" if locale == "en" else "검토·내보내기")
            expected = ("Evidence inventory", "Structure and properties", "Degradation and impurities", "Review and export") if locale == "en" else (
                "근거의 구성", "구조·물성", "분해·불순물", "검토·내보내기")
            assert set(expected) <= {tab.label for tab in app.get("tab")}
            assert {key: app.session_state[key] for key in scientific} == scientific
            assert {name: downloads[name] for name in EXPORT_FILES} == files
            assert Counter(item.value for item in app.metric if item.label in {"분자량", "Molecular weight", "cLogP", "TPSA"}) == metrics
        assert network.call_count == 0


def _assert_result_effects_stopped(css):
    targets = ('.st-key-sar-results-graphics [role="tab"]::before', '.tg-result-section-art img',
               '.tg-result-section-copy', RESULT_CARDS, RESULT_CARDS + '::after')
    rules = [(selector, re.sub(r"\s+", "", body))
             for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
             for selector in _selector_parts(selectors)]
    for target in targets:
        assert any(selector == target and all(name + ':none!important' in body
                   for name in ('animation', 'transition', 'transform')) for selector, body in rules), target
    assert any(selector == RESULT_CARDS + '::after' and 'opacity:0!important' in body for selector, body in rules)


@pytest.mark.parametrize("enabled", [True, False])
def test_result_effects_only_decorate_selected_tab_art_and_empty_card_edges_and_respect_opt_out(enabled):
    app = AppTest.from_function(_heading_shell)
    app.session_state["title"], app.session_state["subtitle"] = "Original result title", "Original conditions and sources"
    app.session_state["ui_motion_enabled"] = enabled
    app.run(timeout=30)
    assert not app.exception
    policy, css = _motion_styles(app)
    assert policy == ("enabled" if enabled else "disabled")
    _assert_result_effects_stopped(_media_block(css, r"prefers-reduced-motion\s*:\s*reduce"))
    rules = _base_rules(css)
    for target in (RESULT_CARDS, '.tg-result-section-copy'):
        assert any(selector == target and all(values.get(key) == value for key, value in
                   (('opacity', '1'), ('animation', 'none'), ('transform', 'none')))
                   for selector, values in rules)
    if not enabled:
        _assert_result_effects_stopped(css)
        assert '@keyframes' not in css
    else:
        for target in RESULT_EFFECTS:
            properties = {}
            for selector, values in rules:
                if selector == target or (target.endswith('::after') and selector == RESULT_CARDS + '::after'):
                    properties.update(values)
            assert 0 < _animation_end(properties, {}) <= 3
            if target.endswith('::after'):
                assert properties['content'] == '\"\"' and properties['pointer-events'] == 'none'
    # Opting out stops the pulse without hiding the decorative PNG itself.
    for selector, values in rules:
        if selector == '.tg-result-section-art img':
            assert values.get('opacity', '1') != '0' and values.get('display') != 'none'
