"""Native menu accents and reading guides never derive scientific outcomes."""
import base64
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import pytest
from streamlit.testing.v1 import AppTest

from presentation import navigation, result_guide
from test_motion_ui import (
    _animation_end, _animation_state, _base_rules, _class, _markup,
    _media_block, _motion_styles,
)


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
SCENES = ("structure", "impurity", "excipient", "dissolution", "project")
VIEWS = ("구조 신호", "불순물 검색", "부형제 검토", "용출 비교", "프로젝트 요약")
EN_VIEWS = ("Structural screening", "Impurity search", "Excipient review", "Dissolution comparison", "Project overview")
WORKSPACES = ("Strategy Dashboard", "Toxicity Evidence Review")
NAV_PSEUDOS = (
    '.st-key-analysis-navigation button[data-variant="segmented_control"]::before',
    '.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"])::before',
)


def test_navigation_uses_five_registered_static_local_pngs_and_an_explicit_evidence_alias():
    assert tuple(navigation.NAV_ASSETS) == SCENES
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Menu icons stay local")) as network:
        for scene in SCENES:
            uri = navigation.nav_asset_uri(scene)
            assert uri and uri.startswith("data:image/png;base64,")
            raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
            assert raw == navigation.NAV_ASSETS[scene].read_bytes()
            with Image.open(BytesIO(raw)) as icon:
                assert icon.format == "PNG" and min(icon.size) > 0
                assert getattr(icon, "n_frames", 1) == 1
                icon.verify()
        assert navigation.nav_asset_uri("evidence") == navigation.nav_asset_uri("impurity")
        assert navigation.nav_asset_uri("https://example.invalid/icon.png") is None
        assert navigation.nav_asset_uri("../../private/source.png") is None
        assert network.call_count == 0


def test_missing_menu_icons_preserve_real_native_labels_keys_and_locale_selection(tmp_path, monkeypatch):
    monkeypatch.setattr(navigation, "_ASSET_DIR", tmp_path)
    monkeypatch.setattr(navigation, "NAV_ASSETS", {scene: tmp_path / (scene + ".png") for scene in SCENES})
    with patch("requests.sessions.Session.request", side_effect=AssertionError("No remote fallback")) as network:
        assert all(navigation.nav_asset_uri(scene) is None for scene in SCENES)
        app = AppTest.from_file(APP).run(timeout=45)
        assert not app.exception
        app.segmented_control(key="analysis_view").set_value("프로젝트 요약").run(timeout=45)
        for locale in ("ko", "en", "ko"):
            app.radio(key="ui_language").set_value(locale).run(timeout=45)
            assert not app.exception
            assert app.segmented_control(key="analysis_view").value == "프로젝트 요약"
            assert app.segmented_control(key="analysis_view").options == list(VIEWS if locale == "ko" else EN_VIEWS)
            assert app.radio(key="workspace").value == WORKSPACES[0]
            assert app.radio(key="workspace").options == (["분석 워크벤치", "근거 검토"] if locale == "ko" else ["Analysis workbench", "Evidence review"])
            markup = _markup(app)
            styles = [node for node in markup.nodes if node["tag"] == "style"
                      and node["attrs"].get("data-navigation-design") == "native-png-cards"]
            assert len(styles) == 1
            css = "".join(styles[0]["text"])
            assert "data:image/" not in css
            # Missing decoration leaves a neutral CSS circle and native text.
            for target in NAV_PSEUDOS:
                declarations = next(body for selector, body in _base_rules(css) if selector == target)
                assert declarations["content"] == '\"\"'
                assert declarations["pointer-events"] == "none"
                assert declarations.get("display") != "none"
            assert app.session_state["results"] is None
        app.radio(key="workspace").set_value(WORKSPACES[1]).run(timeout=45)
        app.radio(key="ui_language").set_value("en").run(timeout=45)
        assert not app.exception and app.radio(key="workspace").value == WORKSPACES[1]
        assert app.radio(key="workspace").options == ["Analysis workbench", "Evidence review"]
        assert network.call_count == 0


def _guide_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.result_guide import render_result_guide

    render_language_selector(extra_control=render_motion_control)
    install_motion_styles(st.session_state["ui_motion_enabled"])
    render_result_guide(st.session_state["scene"])
    st.text_area("Original customer note", key="customer_note")


@pytest.mark.parametrize("scene", SCENES + ("evidence",))
@pytest.mark.parametrize("locale,enabled", [("ko", True), ("en", False)])
def test_each_context_has_three_localized_semantic_steps_with_stationary_text(scene, locale, enabled):
    app = AppTest.from_function(_guide_shell)
    for key, value in {"scene": scene, "ui_language": locale, "ui_motion_enabled": enabled,
                       "customer_note": "원문 {raw} · not a scientific conclusion"}.items():
        app.session_state[key] = value
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    guide = next(node for node in markup.nodes if _class(node, "tg-result-guide"))
    assert guide["tag"] == "section" and guide["attrs"]["data-guide-scene"] == scene
    assert guide["attrs"]["data-motion-enabled"] == str(enabled).lower()
    assert guide["attrs"]["aria-label"] == ("결과를 읽는 순서" if locale == "ko" else "How to read this view")
    lists = [node for node in markup.nodes if node["tag"] == "ol" and guide in node["ancestors"]]
    assert len(lists) == 1
    steps = [node for node in markup.nodes if node["tag"] == "li" and lists[0] in node["ancestors"]]
    assert [node["attrs"]["data-stage"] for node in steps] == ["1", "2", "3"]
    active, inactive = (0, 1) if locale == "ko" else (1, 0)
    for index, (step, (label, detail)) in enumerate(zip(steps, result_guide._STEPS[scene]), 1):
        text = "".join(step["text"])
        assert label[active] in text and detail[active] in text
        assert label[inactive] not in text
        number = next(node for node in markup.nodes if _class(node, "tg-result-guide-number") and step in node["ancestors"])
        assert number["attrs"]["aria-hidden"] == "true" and "".join(number["text"]) == str(index)
    descendants = [guide] + [node for node in markup.nodes if guide in node["ancestors"]]
    assert not any(node["tag"] in {"meter", "progress", "output", "button", "input"} for node in descendants)
    assert not any(key in node["attrs"] for node in descendants for key in ("data-risk", "data-risk-score", "aria-valuenow"))
    rules = _base_rules("\n".join("".join(style["text"]) for style in markup.styles))
    for node in descendants:
        classes = set(node["attrs"].get("class", "").split())
        state = _animation_state(rules, classes)
        assert state.get("opacity", "1") == "1"
        assert state.get("animation", "none") == "none" and state.get("transform", "none") == "none"
        assert state.get("visibility", "visible") == "visible" and state.get("display") != "none"
    assert app.text_area(key="customer_note").value == "원문 {raw} · not a scientific conclusion"


def test_guide_copy_is_context_specific_and_unknown_scenes_render_nothing():
    assert set(result_guide._STEPS) == set(SCENES + ("evidence",))
    for locale_index in (0, 1):
        visible = [tuple((label[locale_index], detail[locale_index]) for label, detail in steps)
                   for steps in result_guide._STEPS.values()]
        assert len(set(visible)) == 6
    app = AppTest.from_function(_guide_shell)
    app.session_state["scene"] = '\"><script>invalidScene()</script>'
    app.run(timeout=30)
    assert not app.exception
    assert not any(_class(node, "tg-result-guide") or node["tag"] == "script" for node in _markup(app).nodes)


def _assert_navigation_and_guide_stopped(css):
    rules = _base_rules(css)
    targets = NAV_PSEUDOS + (".tg-result-guide", ".tg-result-guide .tg-result-guide-step",
                            ".tg-result-guide .tg-result-guide-step::before", ".tg-result-guide .tg-result-guide-step::after")
    for target in targets:
        assert any(selector == target and all(declarations.get(property) == "none"
                   for property in ("animation", "transition", "transform")) for selector, declarations in rules), target


@pytest.mark.parametrize("enabled", [True, False])
def test_new_menu_and_guide_effects_stop_for_off_or_reduced_motion_and_finish_within_six_seconds(enabled):
    app = AppTest.from_function(_guide_shell)
    app.session_state["scene"], app.session_state["ui_motion_enabled"] = "excipient", enabled
    app.run(timeout=30)
    assert not app.exception
    policy, css = _motion_styles(app)
    assert policy == ("enabled" if enabled else "disabled")
    _assert_navigation_and_guide_stopped(_media_block(css, r"prefers-reduced-motion\s*:\s*reduce"))
    if not enabled:
        _assert_navigation_and_guide_stopped(css)
        assert "@keyframes" not in css
        return
    rules = _base_rules(css)
    for target in NAV_PSEUDOS:
        properties = {}
        for selector, declarations in rules:
            if selector == target:
                properties.update(declarations)
        assert 0 < _animation_end(properties, {}) <= 6
    ends = []
    for stage in (1, 2, 3):
        properties = {}
        target = f'.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="{stage}"]::after'
        for selector, declarations in rules:
            if selector in {target, ".tg-result-guide .tg-result-guide-step::after"}:
                properties.update(declarations)
        assert properties["content"] == '\"\"' and properties["pointer-events"] == "none"
        ends.append(_animation_end(properties, {}))
    assert 0 < ends[0] < ends[1] < ends[2] <= 6
