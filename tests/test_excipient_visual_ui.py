"""Visual excipient facts retain locale, uncertainty and review provenance."""
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path

import pytest
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from core.excipient_materials import FACTORS, load_material_profiles
from core.excipients import load_catalogue, search_excipients
from presentation import excipient_graphics as graphics


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PREFIX = "excipients:" + hashlib.sha256(b"TXS-2026-001").hexdigest()[:16] + ":"
PROFILES = load_material_profiles()
RECORDS = {record["id"]: record for record in load_catalogue()["records"]}


class Element:
    def __init__(self, tag, attrs):
        self.tag, self.attrs = tag, dict(attrs)
        self.children, self.parts = [], []

    @property
    def text(self):
        return "".join(self.parts)

    def descendants(self):
        for child in self.children:
            yield child
            yield from child.descendants()


class Markup(HTMLParser):
    """Inspect semantic markup without coupling tests to CSS geometry."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.nodes, self.stack, self.parts = [], [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        element = Element(tag, attrs)
        self.nodes.append(element)
        if self.stack:
            self.stack[-1].children.append(element)
        if tag not in self.VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.parts.append(data)
        for element in self.stack:
            element.parts.append(data)

    @property
    def text(self):
        return "".join(self.parts)

    @property
    def links(self):
        return {node.attrs["href"] for node in self.nodes if node.tag == "a" and "href" in node.attrs}


def normalize(value):
    return " ".join(str(value).split())


def ui_markup(app):
    # Both native st.html and legacy markup injection produce real DOM markup.
    return Markup("\n".join([item.proto.body for item in app.get("html")] +
                            [str(item.value) for item in app.markdown]))


def workspace(app):
    return app.session_state["_excipient_workspaces"][app.session_state["_excipient_active_project"]]


def open_review():
    app = AppTest.from_file(APP).run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
    assert not app.exception
    return app


def capture_downloads(monkeypatch):
    latest = {}
    module_original, bound_original = st.download_button, DeltaGenerator.download_button

    def module_button(label, data, file_name=None, *args, **kwargs):
        latest[file_name] = data
        return module_original(label, data, file_name, *args, **kwargs)

    def bound_button(self, label, data, file_name=None, *args, **kwargs):
        latest[file_name] = data
        return bound_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_button)
    monkeypatch.setattr(DeltaGenerator, "download_button", bound_button)
    return latest


def assert_environment_map(markup, profile, locale):
    cells = [node for node in markup.nodes if "data-factor" in node.attrs]
    assert len(cells) == len(FACTORS)
    assert {node.attrs["data-factor"] for node in cells} == set(FACTORS)
    expected = {item["factor"]: item["status"] for item in profile["vulnerabilities"]}
    factor_labels = {
        "moisture": ("수분·습도", "Water and humidity"), "heat": ("온도·열", "Temperature and heat"),
        "light": ("빛", "Light"), "oxidation": ("산소·산화", "Oxygen and oxidation"),
        "ph": ("pH·전해질", "pH and electrolytes"), "mechanical": ("혼합·전단·압축", "Mixing, shear and compaction"),
    }
    for node in cells:
        factor = node.attrs["data-factor"]
        assert node.attrs["data-status"] == expected[factor]
        active, inactive = factor_labels[factor] if locale == "ko" else reversed(factor_labels[factor])
        assert active in node.text and inactive not in node.text
        # Status is evidence-qualified categorical information. It must not
        # silently become a numeric risk score, progress bar or safe verdict.
        assert not ({"data-risk", "data-risk-score", "data-score", "aria-valuenow"} & node.attrs.keys())
        assert not any(child.tag in {"meter", "progress"} for child in node.descendants())
        if expected[factor] == "not_established":
            classes = node.attrs.get("class", "").split()
            assert "tx-exc-status--not_established" in classes
            assert not any(value in classes for value in ("tx-exc-status--safe", "tx-exc-status--stable", "tx-exc-status--green"))
            assert "?" in node.text
            assert ("자료 미확인" if locale == "ko" else "Not established") in node.text
            assert "0%" not in node.text and "0 risk" not in node.text.lower()


@pytest.mark.parametrize("identifier", tuple(PROFILES))
def test_visual_builders_cover_each_material_with_conditions_sources_and_qualitative_status(identifier):
    profile = PROFILES[identifier]
    for locale in ("ko", "en"):
        assert_environment_map(Markup(graphics.environment_map_html(profile, locale)), profile, locale)
        properties = Markup(graphics.property_cards_html(profile, locale))
        cards = [node for node in properties.nodes if "data-property-index" in node.attrs]
        assert {int(card.attrs["data-property-index"]) for card in cards} == set(range(len(profile["physicochemical"])))
        assert len(cards) == len(profile["physicochemical"])
        registry = {source["id"]: source for source in profile["sources"]}
        for card, item in zip(sorted(cards, key=lambda node: int(node.attrs["data-property-index"])), profile["physicochemical"]):
            assert normalize(item["conditions"][locale]) in normalize(card.text)
            assert any(child.tag == "details" for child in card.descendants())
            for source_id in item["source_ids"]:
                assert registry[source_id]["url"] in properties.links
        forms = Markup(graphics.form_cards_html(profile, locale))
        for variant in profile["identity_variants"]:
            assert normalize(variant["name"][locale]) in normalize(forms.text)
            assert normalize(variant["molecular_weight"]["basis"][locale]) in normalize(forms.text)
        detail = Markup(graphics.environmental_detail_html(profile, locale))
        for item in profile["vulnerabilities"]:
            assert normalize(item["conditions"][locale]) in normalize(detail.text)
            assert normalize(item["handling"][locale]) in normalize(detail.text)
            for source_id in item["source_ids"]:
                assert registry[source_id]["url"] in detail.links
        compatibility = Markup(graphics.compatibility_html(profile, locale))
        assert normalize(profile["storage"][locale]) in normalize(compatibility.text)


def test_comparison_map_retains_source_status_for_all_catalogue_records_without_ranking():
    assert len(PROFILES) >= 100
    records = list(RECORDS.values())
    for start in range(0, len(records), 4):
        group = records[start:start + 4]
        for locale in ("ko", "en"):
            markup = Markup(graphics.comparison_matrix_html(group, locale))
            cells = [node for node in markup.nodes if "data-factor" in node.attrs]
            assert len(cells) == len(group) * len(FACTORS)
            assert all(node.attrs.get("data-status") in {"sensitive", "conditional", "not_established"} for node in cells)
            assert not any(node.tag in {"meter", "progress"} for node in markup.nodes)
            for record in group:
                assert record["name_" + locale] in markup.text


def test_visual_html_escapes_untrusted_text_and_rejects_non_https_source_links():
    profile = deepcopy(PROFILES["lactose"])
    attack = '<script>window.excipientAttack=1</script><img data-malicious="yes" src=x onerror="alert(1)">'
    source_title = '\"><iframe data-malicious="yes" src="https://example.invalid"></iframe>'
    for locale in ("ko", "en"):
        profile["material_type"][locale] = attack
        profile["identity_variants"][0]["name"][locale] = attack
        profile["identity_variants"][0]["molecular_weight"]["basis"][locale] = attack
        profile["physicochemical"][0]["value"][locale] = attack
        profile["physicochemical"][0]["conditions"][locale] = attack
        profile["vulnerabilities"][0]["effect"][locale] = attack
        profile["vulnerabilities"][0]["conditions"][locale] = attack
        profile["storage"][locale] = attack
    invalid = ["javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "file:///private/source.pdf", "http://example.invalid/source"]
    ids = []
    for index, url in enumerate(invalid):
        source_id = "malicious-source-" + str(index)
        ids.append(source_id)
        profile["sources"].append({"id": source_id, "title": source_title, "url": url, "accessed": "2026-12-12", "source_type": "database"})
    safe_id = "quoted-https-source"
    safe_url = 'https://example.org/source?x=\"><img data-malicious="yes" onerror="alert(1)">'
    profile["sources"].append({"id": safe_id, "title": source_title, "url": safe_url, "accessed": "2026-12-12", "source_type": "database"})
    profile["physicochemical"][0]["source_ids"] = ids + [safe_id]
    record = {"name_ko": attack, "name_en": attack, "material_profile": profile}
    for locale in ("ko", "en"):
        html = "".join((graphics.chips_html([attack]), graphics.environment_map_html(profile, locale),
                        graphics.property_cards_html(profile, locale), graphics.form_cards_html(profile, locale),
                        graphics.environmental_detail_html(profile, locale), graphics.compatibility_html(profile, locale),
                        graphics.comparison_matrix_html([record], locale)))
        markup = Markup(html)
        assert attack in markup.text  # Preserve content as text, without executing it.
        assert source_title in markup.text or any(source_title in node.attrs.values() for node in markup.nodes)
        assert not any(node.tag in {"script", "iframe"} for node in markup.nodes)
        assert not any("data-malicious" in node.attrs for node in markup.nodes)
        assert not any(key.lower().startswith("on") for node in markup.nodes for key in node.attrs)
        assert all(url.startswith("https://") for url in markup.links)
        assert not set(invalid) & markup.links


def test_visual_locale_cycles_preserve_canonical_choices_user_review_and_exact_download(monkeypatch):
    downloads = capture_downloads(monkeypatch)
    app = open_review()
    record = RECORDS["lactose"]
    rp = PREFIX + "review:lactose:"
    app.text_input(key=PREFIX + "query").set_value("lactose").run(timeout=30)
    function = record["functions"][0]["en"]
    app.selectbox(key=PREFIX + "function").set_value(function).run(timeout=30)
    app.multiselect(key=PREFIX + "compare").set_value(["lactose", "microcrystalline-cellulose"]).run(timeout=30)
    app.selectbox(key=PREFIX + "material_comparison_field").set_value("ph").run(timeout=30)
    app.selectbox(key=PREFIX + "material_variant:lactose").set_value(1).run(timeout=30)
    app.text_input(key=rp + "api_name").set_value("Customer API 원문 {raw}").run(timeout=30)
    note = "사용자 원문 · preserve this note <literal> · 17.5 µg/mL"
    app.text_area(key=rp + "notes").set_value(note).run(timeout=30)
    app.checkbox(key=rp + "check:identity_grade").check().run(timeout=30)
    assert not app.exception
    initial_export = deepcopy(workspace(app)["export"])
    expected = {key: value for key, value in initial_export.items() if key != "created_at"}
    file_name = "excipient-review-lactose.json"
    assert json.loads(downloads[file_name]) == initial_export
    assert expected["source_scope"]["book_reference_record_ids"] == ["lactose"]
    assert expected["reference_view"]["identity_variant_index"] == 1
    assert expected["reference_view"]["material_identity_verified"] is False
    for locale in ("en", "ko", "en", "ko"):
        downloads.clear()
        app.radio(key="ui_language").set_value(locale).run(timeout=45)
        assert not app.exception
        app.run(timeout=30)
        assert not app.exception
        assert app.selectbox(key=PREFIX + "selected").value == "lactose"
        assert app.selectbox(key=PREFIX + "selected").options == [item["name_" + locale] for item in search_excipients("lactose", function)]
        assert app.selectbox(key=PREFIX + "function").value == function
        assert app.multiselect(key=PREFIX + "compare").value == ["lactose", "microcrystalline-cellulose"]
        assert app.selectbox(key=PREFIX + "material_comparison_field").value == "ph"
        assert app.selectbox(key=PREFIX + "material_variant:lactose").value == 1
        assert app.selectbox(key=PREFIX + "material_variant:lactose").options == [variant["name"][locale] for variant in PROFILES["lactose"]["identity_variants"]]
        assert app.text_input(key=rp + "api_name").value == "Customer API 원문 {raw}"
        assert app.text_area(key=rp + "notes").value == note
        assert app.checkbox(key=rp + "check:identity_grade").value is True
        current = workspace(app)["export"]
        assert {key: value for key, value in current.items() if key != "created_at"} == expected
        assert json.loads(downloads[file_name]) == current
        # The visual map is inspected separately from original-language source
        # titles and user input, which must not be translated or rejected.
        assert any("data-factor" in node.attrs for node in ui_markup(app).nodes)


def test_external_source_scope_and_project_notes_stay_distinct_through_visual_locale_switches():
    app = open_review()
    source = load_catalogue()["source"]
    ws = workspace(app)
    ws["source_pdf"] = {"sha256": source["sha256"], "page_count": source["pages"],
                        "matches_reference": True, "pages": ["Synthetic private book text"] * source["pages"]}
    app.selectbox(key=PREFIX + "selected").set_value("polyethylene-glycol-400").run(timeout=30)
    rp = PREFIX + "review:polyethylene-glycol-400:"
    app.text_area(key=rp + "notes").set_value("Only this external-source material").run(timeout=30)
    app.checkbox(key=rp + "check:quality").check().run(timeout=30)
    for locale in ("en", "ko"):
        app.radio(key="ui_language").set_value(locale).run(timeout=45)
        assert not app.exception
        export = workspace(app)["export"]
        assert export["source_scope"]["book_reference_record_ids"] == []
        assert export["reference_records"][0]["reference_basis"] == "external_material_sources"
        assert export["uploaded_source"]["matches_reference"] is True
        assert "Synthetic private book text" not in json.dumps(export)
        assert not any(item.key == PREFIX + "source_page" for item in app.selectbox)
        assert app.text_area(key=rp + "notes").value == "Only this external-source material"
        assert app.checkbox(key=rp + "check:quality").value is True
        assert set(app.selectbox(key=PREFIX + "selected").options) == {item["name_" + locale] for item in RECORDS.values()}
    app.text_input(key="main_project_id").set_value("VISUAL-PROJECT-B").run(timeout=30)
    assert not app.exception
    assert workspace(app)["export"]["review"]["notes"] == ""
    app.text_input(key="main_project_id").set_value("TXS-2026-001").run(timeout=30)
    assert not app.exception
    assert app.selectbox(key=PREFIX + "selected").value == "polyethylene-glycol-400"
    assert app.text_area(key=rp + "notes").value == "Only this external-source material"
    assert app.checkbox(key=rp + "check:quality").value is True
