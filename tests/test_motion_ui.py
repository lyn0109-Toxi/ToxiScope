"""Decorative motion must preserve scientific records and accessible opt-outs."""
import base64
import copy
import hashlib
from html.parser import HTMLParser
from io import BytesIO
import json
import math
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
# Existing 320 x 320 public web copy of the user-specified blue shield NORA,
# preserved byte for byte from the quick-motion-png JSON's `nora` asset.
NORA_WEB_COPY_SHA256 = "aa4263e768c7b4a1cf9773004080605983d4ee2fb3c7aa9b6d6338093f4a0e19"
NORA_WEB_COPY_BYTES = 17_234


class _Markup(HTMLParser):
    def __init__(self, payloads):
        super().__init__(convert_charrefs=True)
        self.nodes: list[dict[str, Any]] = []
        self.styles: list[dict[str, Any]] = []
        self.stack: list[dict[str, Any]] = []
        self.active_style: dict[str, Any] | None = None
        for payload in payloads:
            self.feed(payload)
            self.stack.clear()

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "ancestors": tuple(self.stack), "text": []}
        self.nodes.append(node)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append(node)
        if tag == "style":
            self.active_style = {"attrs": dict(attrs), "text": []}
            self.styles.append(self.active_style)

    def handle_data(self, data):
        if self.active_style is not None:
            self.active_style["text"].append(data)
        for node in self.stack:
            node["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "style":
            self.active_style = None
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                del self.stack[index:]
                break


def _markup(app):
    return _Markup([item.proto.body for item in app.get("html")])


def _class(node, name):
    return name in (node["attrs"].get("class") or "").split()


def _nora_art(markup, *, compact, locale, source="local-png"):
    scenes = [node for node in markup.nodes if _class(node, "tg-nora-scene")]
    # This helper checks the brand header, or a standalone character fixture.
    # The digest launcher/window can legitimately render their own same asset.
    header_scenes = [node for node in scenes if any(_class(parent, "tg-brand-hero") for parent in node["ancestors"])]
    if header_scenes:
        scenes = header_scenes
    assert len(scenes) == 1
    scene = scenes[0]
    nodes = [node for node in markup.nodes if node is scene or scene in node["ancestors"]]
    assert scene["tag"] == "figure" and scene["attrs"]["data-character"] == "nora"
    assert scene["attrs"]["data-compact"] == str(compact).lower()
    assert scene["attrs"]["data-art-source"] == source
    visual = next(node for node in nodes if _class(node, "tg-nora-visual"))
    assert scene in visual["ancestors"]
    assert visual["attrs"]["aria-hidden"] == "true" and visual["attrs"]["data-decorative"] == "true"
    body = next(node for node in nodes if _class(node, "tg-nora-body"))
    assert visual in body["ancestors"]
    images = [node for node in nodes if node["tag"] == "img" and body in node["ancestors"]]
    assert len(images) == 1
    image = images[0]
    assert image["attrs"]["alt"] == "" and image["attrs"]["draggable"] == "false"
    assert all("tabindex" not in node["attrs"] and "autofocus" not in node["attrs"]
               for node in nodes if node is visual or visual in node["ancestors"])
    caption = next(node for node in nodes if _class(node, "tg-nora-caption"))
    assert caption["tag"] == "figcaption" and scene in caption["ancestors"]
    assert visual not in caption["ancestors"] and caption["attrs"].get("aria-hidden") != "true"
    caption_text = " ".join(" ".join(caption["text"]).split())
    assert "NORA" in caption_text and ("탐색 안내" if locale == "ko" else "Interface guide") in caption_text
    assert all(token not in caption_text.lower() for token in ("safe", "validated", "prediction", "positive", "negative"))
    orbit = next(node for node in nodes if _class(node, "tg-nora-orbit"))
    sparks = [node for node in nodes if _class(node, "tg-nora-spark")]
    assert visual in orbit["ancestors"] and sparks
    assert all(visual in node["ancestors"] for node in sparks)
    assert image["attrs"]["src"].startswith("data:image/png;base64," if source == "local-png" else "data:image/svg+xml;base64,")
    return image["attrs"]["src"]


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


def _keyframe_blocks(css):
    blocks = []
    for match in re.finditer(r"@keyframes\s+[\w-]+\s*\{", css):
        start, depth = match.end(), 1
        for index in range(start, len(css)):
            depth += (css[index] == "{") - (css[index] == "}")
            if depth == 0:
                blocks.append(css[start:index])
                break
        else:
            raise AssertionError("An animation keyframe block is incomplete")
    return blocks


def _assert_motion_stopped(css):
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    for target in (".tg-hero-art", ".tg-motion-card", ".tg-motion-card::before", ".tg-step", ".tg-step::after", ".tg-nora-scene",
                   ".tg-nora-body", ".tg-nora-orbit", ".tg-nora-spark"):
        declarations = [re.sub(r"\s+", "", declarations).lower()
                        for selector, declarations in rules
                        if any((re.search(re.escape(target) + r"(?![\w-])", part)
                                and ("::" in target or "::" not in part)
                                and not (target == ".tg-nora-scene" and part.strip().endswith("*")))
                               or (target in {".tg-nora-body", ".tg-nora-orbit", ".tg-nora-spark"}
                                   and ".tg-nora-scene*" in re.sub(r"\s+", "", part))
                               for part in selector.split(","))]
        assert any(all(property + ":none!important" in rule
                       for property in ("animation", "transition", "transform")) for rule in declarations)


def _selector_parts(selectors):
    """Split a selector list without splitting :is()/attribute arguments."""
    start, depth, quote, escaped = 0, 0, None, False
    for index, char in enumerate(selectors):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and depth == 0:
            yield selectors[start:index].strip()
            start = index + 1
    yield selectors[start:].strip()


def _base_rules(css):
    """Read unconditional rules; media states are checked separately/browser-side."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    while match := re.search(r"@(?:media|container|keyframes)\b[^{}]*\{", css):
        start, depth = match.end(), 1
        for index in range(start, len(css)):
            depth += (css[index] == "{") - (css[index] == "}")
            if depth == 0:
                css = css[:match.start()] + css[index + 1:]
                break
        else:
            raise AssertionError("Incomplete conditional CSS")
    return [(selector.strip(), {key.strip(): value.strip().removesuffix("!important").strip()
             for declaration in body.split(";") if ":" in declaration
             for key, value in [declaration.split(":", 1)]})
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
            for selector in _selector_parts(selectors)]


def _animation_state(rules, classes, pseudo=""):
    properties = {}
    for selector, declarations in rules:
        if re.search(r'data-motion-enabled\s*=\s*[\'"]false', selector):
            continue
        subject = re.split(r"[\s>]+", selector.strip())[-1]
        pseudos = re.findall(r"::[\w-]+", subject)
        if "".join(pseudos) != pseudo or re.search(r"(?<!:):(?!:)", subject.replace(pseudo, "") if pseudo else subject):
            continue
        required = set(re.findall(r"\.([\w-]+)", subject))
        if required and required <= classes:
            properties.update(declarations)
    return properties


def _animation_end(properties, variables):
    shorthand = properties.get("animation", "none")
    assert shorthand != "none"
    tokens = re.sub(r"\([^)]*\)", "", shorthand).split()
    assert "infinite" not in tokens and "," not in " ".join(tokens)

    def seconds(value: str) -> float:
        variable = re.fullmatch(r"var\((--[\w-]+),\s*([^)]*)\)", value)
        if variable:
            candidates = variables.get(variable[1], [variable[2]])
            return max(seconds(candidate) for candidate in candidates)
        match = re.fullmatch(r"(-?(?:\d+(?:\.\d*)?|\.\d+))(ms|s)", value)
        assert match is not None, value
        return float(match[1]) / (1000 if match[2] == "ms" else 1)

    times = [token for token in tokens if re.fullmatch(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:ms|s)", token)]
    assert times
    duration = seconds(properties.get("animation-duration", times[0]))
    delay = seconds(properties.get("animation-delay", times[1] if len(times) > 1 else "0s"))
    counts = [token for token in tokens if re.fullmatch(r"\d+(?:\.\d+)?", token)]
    count = float(properties.get("animation-iteration-count", counts[-1] if counts else "1"))
    assert all(math.isfinite(value) for value in (duration, delay, count))
    assert duration > 0 and count > 0
    return max(0, duration * count + delay)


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


def test_nora_portrait_preserves_the_blue_shield_public_web_copy_and_transparency():
    from presentation.nora_character import nora_character_html

    with patch("requests.sessions.Session.request", side_effect=AssertionError("The guide must use a local asset")) as network:
        markup = _Markup([nora_character_html()])
        uri = _nora_art(markup, compact=False, locale="ko")
        data = base64.b64decode(uri.split(",", 1)[1], validate=True)
        assert data == (ROOT / "assets" / "nora-guide.png").read_bytes()
        assert len(data) == NORA_WEB_COPY_BYTES
        assert hashlib.sha256(data).hexdigest() == NORA_WEB_COPY_SHA256
        with Image.open(BytesIO(data)) as portrait:
            assert portrait.format == "PNG" and min(portrait.size) > 0
            portrait.verify()
        with Image.open(BytesIO(data)) as portrait:
            alpha_low, alpha_high = portrait.convert("RGBA").getchannel("A").getextrema()
            assert isinstance(alpha_low, int) and isinstance(alpha_high, int)
            assert alpha_low == 0 and alpha_high > 0
        assert network.call_count == 0


def _character_shell():
    import streamlit as st
    from presentation.nora_character import nora_character_html

    st.html(nora_character_html(compact=st.session_state.get("compact", False)))


@pytest.mark.parametrize("compact,locale", [(False, "ko"), (True, "en")])
def test_missing_nora_png_keeps_a_local_noninteractive_fallback_and_bilingual_guide_caption(compact, locale):
    from presentation import nora_character

    with patch.object(nora_character, "motion_asset_uri", return_value=None) as loader, \
            patch("requests.sessions.Session.request", side_effect=AssertionError("Fallbacks must not fetch an asset")) as network:
        app = AppTest.from_function(_character_shell)
        app.session_state["compact"], app.session_state["ui_language"] = compact, locale
        app.run(timeout=45)
        assert not app.exception
        assert loader.call_args.args == (ROOT / "assets" / "nora-guide.png",)
        markup = _markup(app)
        uri = _nora_art(markup, compact=compact, locale=locale, source="local-vector")
        for node in markup.nodes:
            if node["tag"] == "img":
                assert node["attrs"]["alt"] == "" and node["attrs"]["src"].startswith("data:image/svg+xml;base64,")
                vector = ET.fromstring(base64.b64decode(node["attrs"]["src"].split(",", 1)[1], validate=True))
                assert vector.tag == "{http://www.w3.org/2000/svg}svg"
                assert vector.get("aria-hidden") == "true" and vector.get("focusable") == "false"
                assert not any(element.tag.endswith("}script") or element.tag.endswith("}image") for element in vector.iter())
                assert not any(attribute.rsplit("}", 1)[-1] == "href" for element in vector.iter() for attribute in element.attrib)
        assert uri.startswith("data:image/svg+xml;base64,") and network.call_count == 0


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
    character_uri = _nora_art(markup, compact=False, locale=locale)
    assert base64.b64decode(character_uri.split(",", 1)[1], validate=True) == (ROOT / "assets" / "nora-guide.png").read_bytes()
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
    animated = [(selector, declarations) for selector, declarations in _base_rules(css)
                if declarations.get("animation", "none") != "none" or declarations.get("transition", "none") != "none"]
    assert animated
    for selector, declarations in animated:
        result_decorative_subjects = all(subject in {
            '.st-key-sar-results-graphics [role="tab"][aria-selected="true"]::before',
            '.st-key-sar-results-graphics [role="tabpanel"]:not([hidden]) .tg-result-section-art img',
            '.st-key-sar-results-graphics [role="tabpanel"]:not([hidden]) :is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"],.st-key-sar-reaction-detail,.tg-evidence-inventory .tg-record,.tg-evidence-composition)::after',
        } for subject in _selector_parts(selector))
        new_decorative_subjects = all(re.fullmatch(pattern, subject.strip())
            for subject in _selector_parts(selector)
            for pattern in [r'(?:\.st-key-analysis-navigation button\[data-variant="segmented_control"\]::before|'
                            r'\.st-key-workspace-navigation \[data-testid="stRadio"\] label:is\(\[data-testid="stRadioOption"\],\[data-baseweb="radio"\]\)::before|'
                            r'\.tg-result-guide\[data-motion-enabled="true"\] \.tg-result-guide-step\[data-stage="[123]"\]::after|'
                            r'\.tg-result-guide\[data-motion-enabled="true"\](?: \.tg-result-guide-step\[data-stage="[123]"\])? \.tg-result-guide-(?:halo|connector)::before|'
                            r'\.tg-scene\[data-motion-enabled="true"\] \.tg-scene-orbit-dot|'
                            r'\.tx-role-story\[data-motion-enabled="true"\] \.tx-role-art::before)'])
        assert result_decorative_subjects or new_decorative_subjects or any(target in selector for target in (".tg-hero-art", ".tg-scene-art", ".tg-motion-card", ".tg-step",
                   ".tg-nora-scene", ".tg-nora-body", ".tg-nora-orbit", ".tg-nora-spark",
                   ".tx-exc-graphics .tx-exc-card", ".tx-exc-graphics .tx-exc-env-tile"))
        if declarations.get("animation", "none") != "none":
            for subject in _selector_parts(selector):
                if ".tg-motion-card" in subject:
                    assert subject.strip().endswith(".tg-motion-card::before")
                if ".tg-step" in subject:
                    assert subject.strip().endswith(".tg-step.active::after")
                if ".tx-exc-card" in subject:
                    assert subject.strip().endswith(".tx-exc-card::before")
                if ".tx-exc-env-tile" in subject:
                    assert subject.strip().endswith(".tx-exc-env-tile::before")
        assert not re.search(r"(?:^|[\s,>])(?:svg|path|ellipse|canvas)\b", selector)
        assert all(token not in selector for token in ("tg-result-label", "tg-outcome-symbol", "stMetric", "vega"))
    frames = [declarations for block in _keyframe_blocks(css)
              for _, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", block)]
    assert frames
    for frame in frames:
        properties = {item.split(":", 1)[0].strip() for item in frame.split(";") if ":" in item}
        assert properties <= {"opacity", "transform"}


def _connected_guide_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.result_guide import render_result_guide

    render_language_selector(extra_control=render_motion_control)
    enabled = st.session_state["ui_motion_enabled"]
    install_motion_styles(enabled)
    render_result_guide("excipient")
    # Empty decorative wrappers are independent of the supplied value and SVG.
    # The actual role renderer is covered by its own profile/state suite.
    flag = str(enabled).lower()
    st.html('<section class="tg-scene" data-motion-enabled="' + flag + '">'
            '<span class="tg-scene-orbit" aria-hidden="true" data-decorative="true">'
            '<span class="tg-scene-orbit-dot"></span></span></section>'
            '<section class="tx-role-story" data-motion-enabled="' + flag + '">'
            '<div class="tx-role-art"><span class="supplied-value">18.02 g/mol</span></div></section>')
    st.text_area("Original customer note", key="customer_note")


@pytest.mark.parametrize("locale,enabled", [("ko", True), ("en", False)])
def test_connected_reading_guide_keeps_icons_numbers_and_copy_static_and_decorations_noninteractive(locale, enabled):
    app = AppTest.from_function(_connected_guide_shell)
    app.session_state["ui_language"], app.session_state["ui_motion_enabled"] = locale, enabled
    app.session_state["customer_note"] = "Keep this original note · 미확인"
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    guide = next(node for node in markup.nodes if _class(node, "tg-result-guide"))
    steps = [node for node in markup.nodes if _class(node, "tg-result-guide-step") and guide in node["ancestors"]]
    assert [step["attrs"]["data-stage"] for step in steps] == ["1", "2", "3"]
    assert len([node for node in markup.nodes if _class(node, "tg-result-guide-connector")]) == 2
    assert len([node for node in markup.nodes if _class(node, "tg-result-guide-halo")]) == 3
    rules = _base_rules("\n".join("".join(style["text"]) for style in markup.styles))
    for step in steps:
        assert step["attrs"].get("aria-hidden") != "true"
        descendants = [node for node in markup.nodes if step in node["ancestors"]]
        icon = next(node for node in descendants if node["tag"] == "img")
        assert icon["attrs"]["src"].startswith("data:image/svg+xml;base64,")
        assert icon["attrs"]["alt"] == "" and icon["attrs"]["aria-hidden"] == "true"
        for node in descendants:
            properties = _animation_state(rules, set(node["attrs"].get("class", "").split()))
            assert properties.get("opacity", "1") == "1"
            assert properties.get("animation", "none") == "none" and properties.get("transform", "none") == "none"
            assert "tabindex" not in node["attrs"]
            if _class(node, "tg-result-guide-halo") or _class(node, "tg-result-guide-connector"):
                assert node["attrs"]["aria-hidden"] == "true" and not "".join(node["text"]).strip()
                assert node["attrs"]["data-decorative"] == "true"
    assert app.text_area(key="customer_note").value == "Keep this original note · 미확인"
    assert any(_class(node, "supplied-value") and "".join(node["text"]) == "18.02 g/mol" for node in markup.nodes)


@pytest.mark.parametrize("enabled", [True, False])
def test_new_ornaments_stop_for_global_and_reduced_motion_and_only_guide_empty_edges_follow_reading_order(enabled):
    app = AppTest.from_function(_connected_guide_shell)
    app.session_state["ui_motion_enabled"] = enabled
    app.run(timeout=30)
    assert not app.exception
    _, css = _motion_styles(app)
    targets = (".tg-result-guide-halo::before", ".tg-result-guide-connector::before",
               ".tg-scene-orbit-dot", ".tx-role-art::before")
    for stopped_css in ([_media_block(css, r"prefers-reduced-motion\s*:\s*reduce")] + ([] if enabled else [css])):
        stopped = _base_rules(stopped_css)
        for target in targets:
            assert any(selector == target and all(properties.get(name) == "none" for name in ("animation", "transition", "transform"))
                       for selector, properties in stopped), target
    if not enabled:
        assert "@keyframes" not in css
        return
    rules = _base_rules(css)

    def effect_properties(generic, base, stage=None):
        selectors = {generic, base}
        if stage is not None:
            selectors.add(generic.replace(' .tg-result-guide-', f' .tg-result-guide-step[data-stage="{stage}"] .tg-result-guide-', 1))
        properties = {}
        for selector, values in rules:
            if selector in selectors:
                properties.update(values)
        return properties

    halo_ends = []
    for stage in (1, 2, 3):
        properties = effect_properties('.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-halo::before',
                                       '.tg-result-guide-halo::before', stage)
        assert properties["content"] == '\"\"' and properties["pointer-events"] == "none"
        halo_ends.append(_animation_end(properties, {}))
    assert 0 < halo_ends[0] < halo_ends[1] < halo_ends[2] <= 6
    for generic, base, limit in (
        ('.tg-scene[data-motion-enabled="true"] .tg-scene-orbit-dot', '.tg-scene-orbit-dot', 10),
        ('.tx-role-story[data-motion-enabled="true"] .tx-role-art::before', '.tx-role-art::before', 3),
    ):
        properties = effect_properties(generic, base)
        assert 0 < _animation_end(properties, {}) <= limit


def _readability_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.impurity_list import render_impurity_inventory
    from presentation.motion import install_motion_styles, render_motion_control
    from presentation.workbench import analysis_flow, brand_header, install_brand

    render_language_selector(extra_control=render_motion_control)
    install_brand()
    install_motion_styles(st.session_state["ui_motion_enabled"])
    brand_header()
    analysis_flow()
    render_impurity_inventory(st.session_state["inventory"], key_prefix="readability-test")


def test_source_cards_and_navigation_are_readable_immediately_and_only_finite_decoration_moves():
    from core.impurities import build_impurity_inventory
    from core.pharmacopoeia import build_pharmacopoeial_review

    inventory = build_impurity_inventory(build_pharmacopoeial_review("Acetaminophen", "CC(=O)Nc1ccc(O)cc1"))
    original_inventory = copy.deepcopy(inventory)
    app = AppTest.from_function(_readability_shell)
    app.session_state["inventory"] = inventory
    app.run(timeout=45)
    assert not app.exception
    markup = _markup(app)
    cards = [node for node in markup.nodes if _class(node, "tg-motion-card")]
    steps = [node for node in markup.nodes if _class(node, "tg-step")]
    assert cards and len(steps) == 5
    assert all("".join(node["text"]).strip() for node in cards + steps)
    assert {node["attrs"]["data-row-id"] for node in markup.nodes if _class(node, "tg-impurity-card")} == {
        row["row_id"] for row in inventory["rows"]}
    assert app.session_state["inventory"] == original_inventory
    all_rules = _base_rules("\n".join("".join(style["text"]) for style in markup.styles))
    # Inspect all supplied styles and the actual text-bearing containers, not
    # just the animation installer. A conflicting hidden/moving rule is a fail.
    for node in cards + steps:
        classes = set((node["attrs"].get("class") or "").split())
        actual = _animation_state(all_rules, classes)
        assert actual.get("opacity") == "1"
        assert actual.get("animation") == "none" and actual.get("transform") == "none"
        assert actual.get("visibility", "visible") == "visible"
        assert actual.get("display", "block") != "none"
    for selector, declarations in all_rules:
        if "::" not in selector and any(target in selector for target in (".tg-motion-card", ".tg-step")):
            assert declarations.get("opacity", "1") == "1"
            assert declarations.get("animation", "none") == "none"
            assert declarations.get("transform", "none") == "none"

    _, css = _motion_styles(app)
    motion_rules = _base_rules(css)
    variables: dict[str, list[str]] = {}
    for _, declarations in motion_rules:
        for key, value in declarations.items():
            if key.startswith("--"):
                variables.setdefault(key, []).append(value)
    owners = [(next(node for node in markup.nodes if _class(node, name)), "") for name in
              ("tg-hero-art", "tg-nora-body", "tg-nora-orbit", "tg-nora-spark-a", "tg-nora-spark-b")]
    owners += [(node, "::before") for node in cards]
    owners += [(node, "::after") for node in steps if _class(node, "active")]
    for node, pseudo in owners:
        classes = set(node["attrs"]["class"].split())
        properties = _animation_state(motion_rules, classes, pseudo)
        assert 0 < _animation_end(properties, variables) <= 15
        if pseudo:
            assert properties.get("content") == '\"\"'
            assert properties.get("pointer-events") == "none"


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
            assert _nora_art(markup, compact=True, locale=locale).startswith("data:image/png;base64,")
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
