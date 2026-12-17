"""Decorative PNG scenes preserve accessible opt-outs and scientific state."""
import base64
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
from unittest.mock import patch

from PIL import Image
import pytest
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from presentation import visual_assets


ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "streamlit_app.py")
SCENES = ("structure", "impurity", "excipient", "dissolution", "project", "evidence")
VIEW_SCENES = {"구조 신호": "structure", "불순물 검색": "impurity", "부형제 검토": "excipient",
               "용출 비교": "dissolution", "프로젝트 요약": "project"}
PREFIX = "excipients:" + hashlib.sha256(b"TXS-2026-001").hexdigest()[:16] + ":"


class Markup(HTMLParser):
    def __init__(self, payloads):
        super().__init__(convert_charrefs=True)
        self.nodes, self.stack = [], []
        for payload in payloads:
            self.feed(payload)
            self.stack.clear()

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "ancestors": tuple(self.stack), "text": []}
        self.nodes.append(node)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append(node)

    def handle_data(self, text):
        for node in self.stack:
            node["text"].append(text)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                del self.stack[index:]
                break


def _markup(app):
    return Markup([item.proto.body for item in app.get("html")] + [str(item.value) for item in app.markdown])


def _class(node, name):
    return name in node["attrs"].get("class", "").split()


def _scene(markup, name, *, enabled, compact=None, source="local-png"):
    scenes = [node for node in markup.nodes if _class(node, "tg-scene") and node["attrs"].get("data-scene") == name]
    assert len(scenes) == 1
    scene = scenes[0]
    assert scene["attrs"]["data-motion-enabled"] == str(enabled).lower()
    if compact is not None:
        assert scene["attrs"]["data-compact"] == str(compact).lower()
    descendants = [node for node in markup.nodes if scene in node["ancestors"]]
    art = next(node for node in descendants if _class(node, "tg-scene-art"))
    assert art["attrs"]["data-art-source"] == source
    assert art["attrs"]["aria-hidden"] == "true" and art["attrs"]["data-decorative"] == "true"
    decoration = [art] + [node for node in descendants if art in node["ancestors"]]
    assert not any(node["tag"] in {"a", "button", "input", "select", "textarea"} for node in decoration)
    assert all("tabindex" not in node["attrs"] and "autofocus" not in node["attrs"] for node in decoration)
    images = [node for node in decoration if node["tag"] == "img"]
    if source == "local-png":
        assert len(images) == 1
        image = images[0]
        assert image["attrs"]["alt"] == "" and image["attrs"]["aria-hidden"] == "true"
        assert image["attrs"]["data-decorative"] == "true" and image["attrs"]["draggable"] == "false"
        assert image["attrs"]["src"] == visual_assets.scene_asset_uri(name)
    else:
        assert not images
    copy = next(node for node in descendants if _class(node, "tg-scene-copy"))
    assert copy["attrs"].get("aria-hidden") != "true" and art not in copy["ancestors"]
    assert "".join(copy["text"]).strip()
    return scene


def _png(path, color="steelblue"):
    Image.new("RGB", (12, 8), color).save(path, format="PNG")
    return path.read_bytes()


@pytest.fixture
def local_scenes(tmp_path, monkeypatch):
    directory = tmp_path / "assets"
    directory.mkdir()
    paths = {scene: directory / (scene + ".png") for scene in SCENES}
    for path in paths.values():
        _png(path)
    monkeypatch.setattr(visual_assets, "_ASSET_DIR", directory)
    monkeypatch.setattr(visual_assets, "SCENE_ASSETS", paths)
    visual_assets._cached_asset_uri.cache_clear()
    yield paths
    visual_assets._cached_asset_uri.cache_clear()


def test_registered_scene_art_is_bundled_static_png_without_remote_requests():
    assert set(visual_assets.SCENE_ASSETS) == set(SCENES)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Scene art must stay local")) as request, \
            patch("urllib.request.urlopen", side_effect=AssertionError("Scene art must stay local")) as urlopen:
        for scene in SCENES:
            uri = visual_assets.scene_asset_uri(scene)
            assert uri and uri.startswith("data:image/png;base64,")
            raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
            assert raw == visual_assets.SCENE_ASSETS[scene].read_bytes()
            with Image.open(BytesIO(raw)) as image:
                assert image.format == "PNG" and min(image.size) > 0
                assert getattr(image, "n_frames", 1) == 1
                image.verify()
        assert visual_assets.scene_asset_uri("../../private/source.png") is None
        assert visual_assets.scene_asset_uri("https://example.invalid/scene.png") is None
        assert request.call_count == urlopen.call_count == 0


def test_scene_loader_rejects_invalid_animated_oversized_and_escaped_files(local_scenes, tmp_path):
    path = local_scenes["structure"]
    valid = path.read_bytes()
    with patch("requests.sessions.Session.request", side_effect=AssertionError("No remote fallback")) as network:
        path.unlink()
        assert visual_assets.scene_asset_uri("structure") is None
        path.mkdir()
        assert visual_assets.scene_asset_uri("structure") is None
        path.rmdir()
        for data in (b"<svg>not a PNG</svg>", valid[:-5], valid[:20] + bytes([valid[20] ^ 1]) + valid[21:]):
            path.write_bytes(data)
            assert visual_assets.scene_asset_uri("structure") is None
        Image.new("RGB", (12, 8), "blue").save(path, format="PNG", save_all=True,
            append_images=[Image.new("RGB", (12, 8), "red")], duration=100, loop=0)
        assert b"acTL" in path.read_bytes()
        assert visual_assets.scene_asset_uri("structure") is None  # APNG cannot bypass motion OFF.
        with path.open("wb") as file:
            file.write(valid)
            file.truncate(visual_assets._MAX_ASSET_BYTES + 1)
        assert visual_assets.scene_asset_uri("structure") is None
        outside = tmp_path / "outside.png"
        _png(outside)
        local_scenes["structure"] = outside
        assert visual_assets.scene_asset_uri("structure") is None
        local_scenes["structure"] = path
        path.unlink()
        path.symlink_to(outside)
        assert visual_assets.scene_asset_uri("structure") is None
        assert network.call_count == 0


def test_scene_cache_refreshes_when_a_registered_file_changes(local_scenes):
    first = visual_assets.scene_asset_uri("excipient")
    _png(local_scenes["excipient"], "red")
    second = visual_assets.scene_asset_uri("excipient")
    assert first != second
    assert base64.b64decode(second.split(",", 1)[1], validate=True) == local_scenes["excipient"].read_bytes()
    local_scenes["excipient"].write_bytes(b"not a PNG any more")
    assert visual_assets.scene_asset_uri("excipient") is None


def _scene_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.visual_assets import render_scene_banner

    render_language_selector(extra_control=render_motion_control)
    install_motion_styles(st.session_state["ui_motion_enabled"])
    render_scene_banner(st.session_state["scene"], compact=st.session_state["compact"])
    st.text_input("Customer note", key="customer_note")


@pytest.mark.parametrize("scene", SCENES)
@pytest.mark.parametrize("enabled,locale,compact", [(True, "ko", False), (False, "ko", True),
                                                  (True, "en", True), (False, "en", False)])
def test_scene_banner_is_decorative_localized_and_keeps_customer_content(local_scenes, scene, enabled, locale, compact):
    app = AppTest.from_function(_scene_shell)
    for key, value in {"scene": scene, "compact": compact, "ui_motion_enabled": enabled,
                       "ui_language": locale, "customer_note": "원문 {raw} · not a conclusion"}.items():
        app.session_state[key] = value
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    banner = _scene(markup, scene, enabled=enabled, compact=compact)
    copy = visual_assets._SCENE_COPY[scene]
    active, inactive = (0, 1) if locale == "ko" else (1, 0)
    assert copy["title"][active] in "".join(banner["text"])
    assert copy["title"][inactive] not in "".join(banner["text"])
    topics = next(node for node in markup.nodes if _class(node, "tg-scene-topics") and banner in node["ancestors"])
    labels = ["".join(node["text"]) for node in markup.nodes if node["tag"] == "li" and topics in node["ancestors"]]
    assert labels == [label[active] for label in visual_assets._SCENE_TOPICS[scene]]
    assert topics["attrs"].get("aria-hidden") != "true"
    orbit = next(node for node in markup.nodes if _class(node, "tg-scene-orbit") and banner in node["ancestors"])
    assert orbit["attrs"]["aria-hidden"] == "true"
    assert not any(node["tag"] in {"a", "button", "input"} for node in markup.nodes if orbit in node["ancestors"])
    assert app.text_input(key="customer_note").value == "원문 {raw} · not a conclusion"


def test_missing_scene_uses_noninteractive_local_fallback_and_unknown_scene_is_noop(local_scenes):
    local_scenes["evidence"].unlink()
    with patch("requests.sessions.Session.request", side_effect=AssertionError("No remote fallback")) as network:
        app = AppTest.from_function(_scene_shell)
        app.session_state["scene"], app.session_state["compact"] = "evidence", True
        app.run(timeout=30)
        assert not app.exception
        _scene(_markup(app), "evidence", enabled=True, compact=True, source="css-fallback")
        app.session_state["scene"] = '\"><script>invalidScene()</script>'
        app.run(timeout=30)
        assert not app.exception
        assert not any(_class(node, "tg-scene") or node["tag"] == "script" for node in _markup(app).nodes)
        assert network.call_count == 0


def _media_block(css):
    match = re.search(r"@media\s*\(prefers-reduced-motion\s*:\s*reduce\)\s*\{", css)
    assert match
    depth = 1
    for index in range(match.end(), len(css)):
        depth += (css[index] == "{") - (css[index] == "}")
        if depth == 0:
            return css[match.end():index]
    raise AssertionError("Incomplete reduced-motion override")


def _assert_new_decoration_stopped(css):
    rules = [(" ".join(selector.split()), re.sub(r"\s+", "", body))
             for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
             for selector in selectors.split(",")]
    for target in (".tg-scene", ".tg-scene .tg-scene-art", ".tg-scene .tg-scene-art::before", ".tg-scene .tg-scene-art::after",
                   ".tg-brand-hero .tg-hero-art::before", ".tg-brand-hero .tg-hero-art::after",
                   ".tx-exc-graphics .tx-exc-card", ".tx-exc-graphics .tx-exc-card::before",
                   ".tx-exc-graphics .tx-exc-env-tile", ".tx-exc-graphics .tx-exc-env-tile::before"):
        assert any(selector == target and all(name + ":none!important" in body
                   for name in ("animation", "transition", "transform")) for selector, body in rules), target


@pytest.mark.parametrize("enabled", [True, False])
def test_scene_and_excipient_decoration_respects_off_and_reduced_motion(local_scenes, enabled):
    app = AppTest.from_function(_scene_shell)
    app.session_state["scene"], app.session_state["compact"], app.session_state["ui_motion_enabled"] = "excipient", False, enabled
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    style = next(node for node in markup.nodes if node["tag"] == "style" and node["attrs"].get("data-motion-policy"))
    css = "".join(style["text"])
    _assert_new_decoration_stopped(_media_block(css))
    rules = [(selector.strip(), re.sub(r"\s+", "", body))
             for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
             for selector in selectors.split(",")]
    # The scene's fixed contrast veil must never become an animated overlay.
    assert not any(selector == ".tg-scene::after" and any(name + ":" in body
                   for name in ("animation", "transform", "opacity")) for selector, body in rules)
    for target in (".tx-exc-graphics .tx-exc-card", ".tx-exc-graphics .tx-exc-env-tile"):
        assert any(selector == target and all(name + ":" + value in body for name, value in
                   (("opacity", "1"), ("animation", "none"), ("transform", "none"))) for selector, body in rules)
    if not enabled:
        assert "@keyframes" not in css
        _assert_new_decoration_stopped(css)
    else:
        animations = [value.strip() for value in re.findall(r"animation\s*:\s*([^;}]+)", css)
                      if not value.strip().startswith("none")]
        assert animations
        for value in animations:
            assert "infinite" not in value and "," not in value
            duration = float(re.search(r"\b(\d+(?:\.\d+)?)s\b", value).group(1))
            count = float(re.search(r"\s(\d+(?:\.\d+)?)\s+(?:forwards|backwards|both)\b", value).group(1))
            assert 0 < duration * count <= 15


def test_all_analysis_views_and_evidence_review_render_their_local_scene_without_running_analysis():
    with patch("requests.sessions.Session.request", side_effect=AssertionError("View navigation must stay offline")) as network:
        app = AppTest.from_file(APP).run(timeout=45)
        assert not app.exception
        scientific = {key: deepcopy(app.session_state[key]) for key in
            ("results", "evidence_package", "structure_input_origin", "be_result", "ntr_evaluation_state") if key in app.session_state}
        for view, scene in VIEW_SCENES.items():
            app.segmented_control(key="analysis_view").set_value(view).run(timeout=45)
            assert not app.exception
            _scene(_markup(app), scene, enabled=True)
            assert {key: app.session_state[key] for key in scientific} == scientific
        app.radio(key="workspace").set_value("Toxicity Evidence Review").run(timeout=45)
        assert not app.exception
        _scene(_markup(app), "evidence", enabled=True)
        app.toggle(key="ui_motion_enabled").set_value(False).run(timeout=45)
        assert not app.exception
        _scene(_markup(app), "evidence", enabled=False)
        assert {key: app.session_state[key] for key in scientific} == scientific
        assert network.call_count == 0


def test_scene_motion_and_language_cycles_preserve_excipient_review_and_current_download(monkeypatch):
    downloads = {}
    module_original, bound_original = st.download_button, DeltaGenerator.download_button

    def module_capture(label, data, file_name=None, *args, **kwargs):
        if file_name:
            downloads[file_name] = data
        return module_original(label, data, file_name, *args, **kwargs)

    def capture(self, label, data, file_name=None, *args, **kwargs):
        if file_name:
            downloads[file_name] = data
        return bound_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_capture)
    monkeypatch.setattr(DeltaGenerator, "download_button", capture)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Decorative changes must stay offline")) as network:
        app = AppTest.from_file(APP).run(timeout=45)
        app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
        assert not app.exception
        app.selectbox(key=PREFIX + "selected").set_value("lactose").run(timeout=30)
        app.selectbox(key=PREFIX + "material_variant:lactose").set_value(1).run(timeout=30)
        app.multiselect(key=PREFIX + "compare").set_value(["lactose", "microcrystalline-cellulose"]).run(timeout=30)
        app.selectbox(key=PREFIX + "material_comparison_field").set_value("ph").run(timeout=30)
        rp = PREFIX + "review:lactose:"
        note = "사용자 원문 <literal> · retain source scope"
        app.text_area(key=rp + "notes").set_value(note).run(timeout=30)
        app.checkbox(key=rp + "check:identity_grade").check().run(timeout=30)
        assert not app.exception

        def review_export():
            active = app.session_state["_excipient_active_project"]
            return app.session_state["_excipient_workspaces"][active]["export"]

        initial = deepcopy(review_export())
        semantic = {key: value for key, value in initial.items() if key != "created_at"}
        for enabled, locale in ((False, "ko"), (True, "en"), (False, "en"), (True, "ko")):
            downloads.clear()
            app.toggle(key="ui_motion_enabled").set_value(enabled)
            app.radio(key="ui_language").set_value(locale).run(timeout=45)
            assert not app.exception
            _scene(_markup(app), "excipient", enabled=enabled)
            assert app.selectbox(key=PREFIX + "selected").value == "lactose"
            assert app.selectbox(key=PREFIX + "material_variant:lactose").value == 1
            assert app.multiselect(key=PREFIX + "compare").value == ["lactose", "microcrystalline-cellulose"]
            assert app.selectbox(key=PREFIX + "material_comparison_field").value == "ph"
            assert app.text_area(key=rp + "notes").value == note
            assert app.checkbox(key=rp + "check:identity_grade").value is True
            current = review_export()
            assert {key: value for key, value in current.items() if key != "created_at"} == semantic
            assert json.loads(downloads["excipient-review-lactose.json"]) == current
        assert network.call_count == 0
