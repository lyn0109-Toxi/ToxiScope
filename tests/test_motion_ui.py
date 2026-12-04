"""Decorative motion must preserve scientific records and accessible opt-outs."""
import base64
import copy
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Any
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pandas as pd
from PIL import Image
import pytest
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from nora.evidence import EvidenceAssertion, extract_document


ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "streamlit_app.py")


class _Markup(HTMLParser):
    def __init__(self, payloads):
        super().__init__(convert_charrefs=True)
        self.nodes: list[dict[str, Any]] = []
        self.styles: list[dict[str, Any]] = []
        self.active_style: dict[str, Any] | None = None
        for payload in payloads:
            self.feed(payload)

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs)}
        self.nodes.append(node)
        if tag == "style":
            self.active_style = {"attrs": dict(attrs), "text": []}
            self.styles.append(self.active_style)

    def handle_data(self, data):
        if self.active_style is not None:
            self.active_style["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "style":
            self.active_style = None


def _markup(app):
    return _Markup([item.proto.body for item in app.get("html")])


def _class(node, name):
    return name in (node["attrs"].get("class") or "").split()


def _motion_styles(app):
    styles = [style for style in _markup(app).styles if style["attrs"].get("data-motion-policy")]
    assert styles
    return styles[-1]["attrs"]["data-motion-policy"], "".join(styles[-1]["text"])


def _media_block(css, query):
    match = re.search(r"@media\s*\(" + query + r"\)\s*\{", css)
    assert match is not None
    start, depth = match.end(), 1
    for index in range(start, len(css)):
        depth += (css[index] == "{") - (css[index] == "}")
        if depth == 0:
            return css[start:index]
    raise AssertionError("The reduced-motion media query is incomplete")


def _assert_motion_stopped(css):
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    for target in (".tg-hero-art", ".tg-motion-card"):
        declarations = [re.sub(r"\s+", "", declarations).lower()
                        for selector, declarations in rules if target in selector]
        assert any(all(property + ":none!important" in rule
                       for property in ("animation", "transition", "transform")) for rule in declarations)


def _shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.workbench import brand_header, install_brand

    render_language_selector(extra_control=render_motion_control)
    install_brand()
    install_motion_styles(st.session_state["ui_motion_enabled"])
    brand_header()
    st.text_input("Untranslated customer note", key="customer_note")


def test_bundled_hero_is_actual_local_png_and_unavailable_or_non_png_assets_have_no_external_fallback(tmp_path):
    from presentation.motion import motion_asset_uri

    with patch("requests.sessions.Session.request", side_effect=AssertionError("Local art must not fetch a remote asset")) as network:
        uri = motion_asset_uri()
        assert uri is not None and uri.startswith("data:image/png;base64,")
        raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
        assert raw == (ROOT / "assets" / "toxiscope-motion-hero.png").read_bytes()
        assert raw.startswith(b"\x89PNG\r\n\x1a\n")
        with Image.open(BytesIO(raw)) as artwork:
            assert artwork.format == "PNG" and min(artwork.size) > 0
            artwork.verify()
        assert motion_asset_uri(tmp_path / "missing.png") is None
        assert motion_asset_uri(tmp_path) is None
        invalid = tmp_path / "not-a-png.png"
        invalid.write_text("<svg>not decorative PNG data</svg>")
        assert motion_asset_uri(invalid) is None
        invalid.write_bytes(b"\x89PNG\r\n\x1a\n")
        assert motion_asset_uri(invalid) is None
        oversized = tmp_path / "oversized.png"
        with oversized.open("wb") as artifact:
            artifact.write(b"\x89PNG\r\n\x1a\n")
            artifact.truncate(16 * 1024 * 1024 + 1)
        assert motion_asset_uri(oversized) is None
        assert network.call_count == 0


@pytest.mark.parametrize("enabled,locale", [(True, "ko"), (False, "ko"), (True, "en"), (False, "en")])
def test_decorative_header_has_accessible_motion_control_and_reduced_motion_override(enabled, locale):
    app = AppTest.from_function(_shell)
    app.session_state["ui_motion_enabled"] = enabled
    app.session_state["ui_language"] = locale
    app.session_state["customer_note"] = "고객 원문 {keep} — negative only in tested conditions"
    app.run(timeout=45)
    assert not app.exception
    assert app.toggle(key="ui_motion_enabled").value is enabled
    assert app.toggle(key="ui_motion_enabled").label == ("화면 움직임" if locale == "ko" else "Interface motion")
    markup = _markup(app)
    hero = next(node for node in markup.nodes if _class(node, "tg-brand-hero"))
    art = next(node for node in markup.nodes if _class(node, "tg-hero-art"))
    assert hero["tag"] == "header" and hero["attrs"]["data-motion-enabled"] == str(enabled).lower()
    assert art["attrs"]["aria-hidden"] == "true" and art["attrs"]["data-decorative"] == "true"
    assert "data:image/png;base64," in art["attrs"]["style"]
    assert not art["attrs"].get("tabindex") and not art["attrs"].get("aria-label")
    assert any(node["tag"] == "h1" for node in markup.nodes)
    policy, css = _motion_styles(app)
    assert policy == ("enabled" if enabled else "disabled")
    _assert_motion_stopped(_media_block(css, r"prefers-reduced-motion\s*:\s*reduce"))
    if enabled:
        assert "@keyframes tg-ambient-pan" in css and "@keyframes tg-card-enter" in css
    else:
        _assert_motion_stopped(css)
        assert "@keyframes" not in css
    assert app.text_input(key="customer_note").value == "고객 원문 {keep} — negative only in tested conditions"


def test_animation_targets_only_decorative_layer_and_card_containers_without_animating_scientific_paths_or_outcomes():
    app = AppTest.from_function(_shell).run(timeout=45)
    assert not app.exception
    _, css = _motion_styles(app)
    animated = [(selector, declarations) for selector, declarations in
                re.findall(r"([^{}]+)\{([^{}]*)\}", css)
                if re.search(r"(?:^|;)\s*(?:animation|transition)\s*:", declarations)
                and "none!important" not in re.sub(r"\s+", "", declarations)]
    assert animated
    for selector, _ in animated:
        assert ".tg-hero-art" in selector or ".tg-motion-card" in selector
        assert not re.search(r"(?:^|[\s,>])(?:svg|path|ellipse|canvas)\b", selector)
        assert all(token not in selector for token in ("tg-result-label", "tg-outcome-symbol", "stMetric", "vega"))
    frames = re.findall(r"(?:from|to)\s*\{([^{}]*)\}", css)
    assert frames
    for frame in frames:
        properties = {item.split(":", 1)[0].strip() for item in frame.split(";") if ":" in item}
        assert properties <= {"opacity", "transform"}


def _prefixed(app, widget, prefix):
    return next(item for item in getattr(app, widget) if str(item.key).startswith(prefix))


def _capture_downloads(monkeypatch):
    captured = {}
    module_original, bound_original = st.download_button, DeltaGenerator.download_button

    def record(data, file_name):
        if file_name and file_name.endswith((".json", ".txt")):
            captured[file_name] = data

    def module_button(label, data, file_name=None, *args, **kwargs):
        record(data, file_name)
        return module_original(label, data, file_name, *args, **kwargs)

    def bound_button(self, label, data, file_name=None, *args, **kwargs):
        record(data, file_name)
        return bound_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_button)
    monkeypatch.setattr(DeltaGenerator, "download_button", bound_button)
    return captured


def _parent_drawing(app):
    # UUID title/description IDs are deliberately unique on every draw. Compare
    # graph/highlight semantics and bond/atom classes rather than wrapper bytes.
    bodies = [str(item.value) for item in app.markdown] + [item.proto.body for item in app.get("html")]
    body = next(body for body in bodies if 'class="tg-molecule-stage"' in body)
    match = re.search(r"<svg\b.*?</svg>", body, re.S)
    assert match is not None
    root = ET.fromstring(match.group())
    description = root.find("{http://www.w3.org/2000/svg}desc")
    assert description is not None and description.text is not None
    return {
        "description": description.text,
        "bond_paths": sorted(node.get("class", "") for node in root.iter()
                             if node.tag.endswith("}path") and "bond-" in node.get("class", "")),
        "highlight_atoms": sorted(node.get("class", "") for node in root.iter()
                                  if node.tag.endswith("}ellipse")),
    }


def _seed_side_work(app):
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
    app.number_input(key="be_simulation_runs").set_value(61)
    app.number_input(key="be_seed").set_value(271)
    app.button(key="be_calculate").click().run(timeout=45)
    assert not app.exception and app.session_state["be_result"] is not None
    be = app.session_state["be_result"]
    saved = {
        "be": be, "be_result": copy.deepcopy(be.to_dict()),
        "be_export": copy.deepcopy(app.session_state["be_export"]),
        "be_profile": app.session_state["be_profile"].copy(deep=True),
        "be_settings": copy.deepcopy(app.session_state["be_calculation_settings"]),
        "be_fingerprint": app.session_state["be_request_fingerprint"],
    }
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    app.button(key="sar_open_evidence_review").click().run(timeout=45)
    quote = '고객 원문 {preserved}: "context only" — 17.5 µg/mL'
    document = extract_document(quote.encode(), "synthetic-motion-source.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-MOTION", category="AI model", field_path="ai_model.model_name",
        label_ko="고객 모델명", proposed_value="Synthetic context model", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5,
        review_status="승인", evidence_kind="context", extracted_value="Synthetic context model",
    )
    app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
    app.run(timeout=45)
    _prefixed(app, "button", "ntr_evaluate:").click().run(timeout=45)
    assert not app.exception and app.session_state["ntr_review_export"]["result"] is not None
    saved.update(
        documents=[item.to_dict() for item in app.session_state["ntr_docs"]],
        assertions=[item.to_dict() for item in app.session_state["ntr_assertions"]],
        assertion_class=type(assertion), evaluation=copy.deepcopy(app.session_state["ntr_evaluation_state"]),
        review=copy.deepcopy(app.session_state["ntr_review_export"]),
    )
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    assert not app.exception
    return saved


def _assert_side_work(app, saved):
    assert app.session_state["be_result"] is saved["be"]
    assert app.session_state["be_result"].to_dict() == saved["be_result"]
    assert app.session_state["be_export"] == saved["be_export"]
    assert app.session_state["be_calculation_settings"] == saved["be_settings"]
    assert app.session_state["be_request_fingerprint"] == saved["be_fingerprint"]
    pd.testing.assert_frame_equal(app.session_state["be_profile"], saved["be_profile"])
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == saved["documents"]
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == saved["assertions"]
    assert type(app.session_state["ntr_assertions"][0]) is saved["assertion_class"]
    assert app.session_state["ntr_evaluation_state"] == saved["evaluation"]
    assert app.session_state["ntr_review_export"] == saved["review"]


def test_motion_and_locale_cycles_preserve_graph_selection_sources_cached_models_and_fresh_export_bytes(monkeypatch):
    downloads = _capture_downloads(monkeypatch)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("The motion workflow must stay offline")) as network:
        app = AppTest.from_file(APP).run(timeout=45)
        assert not app.exception and app.toggle(key="ui_motion_enabled").value is True
        app.text_input(key="main_project_id").set_value("SYNTHETIC-MOTION-검토")
        app.number_input(key="main_daily_dose").set_value(500.0)
        app.selectbox(key="main_dosage_form").set_value("Injectable")
        app.text_input(key="structure_search_query").set_value("acetaminophen")
        app.button(key="sar_name_lookup").click().run(timeout=45)
        app.button(key="structure_candidate_apply").click().run(timeout=45)
        assert not app.exception
        assert app.session_state["evidence_package"]["structure_origin"]["kind"] == "search_candidate"
        saved = _seed_side_work(app)
        side_files = {name: downloads[name] for name in
                      ("toxiscope-dissolution-review.json", "toxiscope-ntr-review.json")}
        app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=45)
        app.selectbox(key="functional_group_selection").set_value("phenol").run(timeout=45)
        inventory = app.session_state["impurity_inventory_export"]
        row = next(row for row in inventory["rows"]
                   if any(study["study_id"] == "4ap-nihs-bacterial" for study in row["genotoxicity"]["studies"]))
        _prefixed(app, "selectbox", "impurity_row:").set_value(row["row_id"]).run(timeout=45)
        _prefixed(app, "selectbox", "impurity_study:").set_value("4ap-sccs-mouse-micronucleus").run(timeout=45)
        app.selectbox(key="pharmacopoeia_filter").set_value("USP").run(timeout=45)
        _prefixed(app, "selectbox", "pharmacopoeia_record:").set_value("usp-apap-tablets").run(timeout=45)
        downloads.clear()
        app.run(timeout=45)
        assert not app.exception
        keys = ("results", "evidence_package", "structure_input_origin", "assessment_structure_origin",
                "structure_review_export", "evidence_export", "impurity_inventory_export", "pharmacopoeial_review_export")
        scientific = {key: copy.deepcopy(app.session_state[key]) for key in keys}
        assert scientific["structure_review_export"]["display_layer"]["selected_ids"] == ["phenol"]
        drawing = _parent_drawing(app)
        assert "Descriptive functional-group annotations" in drawing["description"]
        assert drawing["highlight_atoms"] == ["atom-8"]
        expected_files = copy.deepcopy(downloads) | side_files
        assert {"toxiguard-evidence.json", "toxiguard-review.txt"} <= expected_files.keys()
        for enabled, locale in ((False, "ko"), (True, "en"), (False, "en"), (True, "ko"), (False, "en")):
            downloads.clear()
            app.toggle(key="ui_motion_enabled").set_value(enabled)
            app.radio(key="ui_language").set_value(locale).run(timeout=45)
            for _ in range(2):
                downloads.clear()
                app.run(timeout=45)
            assert not app.exception
            assert app.toggle(key="ui_motion_enabled").value is enabled
            assert app.radio(key="ui_language").value == locale
            assert app.radio(key="workspace").value == "Strategy Dashboard"
            assert app.selectbox(key="functional_group_selection").value == "phenol"
            assert _prefixed(app, "selectbox", "impurity_row:").value == row["row_id"]
            assert _prefixed(app, "selectbox", "impurity_study:").value == "4ap-sccs-mouse-micronucleus"
            assert _prefixed(app, "selectbox", "pharmacopoeia_record:").value == "usp-apap-tablets"
            assert {key: app.session_state[key] for key in keys} == scientific
            assert _parent_drawing(app) == drawing
            _assert_side_work(app, saved)
            # Hidden BE/NTR files are not rendered in SAR. Require every current
            # SAR export to be recreated with the same bytes on each render.
            for name, data in expected_files.items():
                if name not in {"toxiscope-dissolution-review.json", "toxiscope-ntr-review.json"}:
                    assert downloads[name] == data
            markup = _markup(app)
            hero = next(node for node in markup.nodes if _class(node, "tg-brand-hero"))
            assert hero["attrs"]["data-motion-enabled"] == str(enabled).lower()
            galleries = [node for node in markup.nodes if _class(node, "tg-impurity-view") or _class(node, "tg-assay-view")]
            assert len(galleries) == 2
            assert all(node["attrs"]["data-motion-enabled"] == str(enabled).lower() for node in galleries)
            containers = [node for node in markup.nodes if _class(node, "tg-motion-card")]
            assert len(containers) == len(inventory["rows"]) + len(row["genotoxicity"]["studies"])
            assert all(node["tag"] == "li" and node["attrs"]["data-motion-role"] == "card-container" for node in containers)
        app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
        assert not app.exception
        assert app.toggle(key="ui_motion_enabled").value is False
        _assert_side_work(app, saved)
        assert downloads["toxiscope-dissolution-review.json"] == expected_files["toxiscope-dissolution-review.json"]
        app.radio(key="workspace").set_value("Toxicity Evidence Review").run(timeout=45)
        assert not app.exception and app.toggle(key="ui_motion_enabled").value is False
        for enabled in (True, False):
            downloads.clear()
            app.toggle(key="ui_motion_enabled").set_value(enabled).run(timeout=45)
            assert not app.exception
            _assert_side_work(app, saved)
            assert downloads["toxiscope-ntr-review.json"] == expected_files["toxiscope-ntr-review.json"]
            assert json.loads(downloads["toxiscope-ntr-review.json"])["assertions"][0]["review_status"] == "승인"
        assert network.call_count == 0
