"""Role graphics describe authored roles and form contexts without new uses."""
from collections import Counter
from copy import deepcopy
import json

import pytest
from streamlit.testing.v1 import AppTest

from core.excipients import load_catalogue, search_excipients
from presentation.excipient_roles import role_overview_html
from test_excipient_visual_ui import (
    Markup, PREFIX, capture_downloads, normalize, open_review, ui_markup, workspace,
)


RECORDS = {record["id"]: record for record in load_catalogue()["records"]}


def _class(node, name):
    return name in node.attrs.get("class", "").split()


def _story(markup, record, locale):
    stories = [node for node in markup.nodes if node.tag == "section" and _class(node, "tx-role-story")]
    assert len(stories) == 1
    story = stories[0]
    assert story.attrs["data-record-id"] == record["id"]
    nodes = list(story.descendants())
    roles = [node for node in nodes if node.tag == "article" and _class(node, "tx-role-card")]
    forms = [node for node in nodes if _class(node, "tx-role-form")]
    assert len(roles) == len(record["functions"])
    assert Counter(node.attrs["data-function"] for node in roles) == Counter(item["en"] for item in record["functions"])
    assert len(forms) == len(record["dosage_forms"])
    assert Counter(node.attrs["data-form"] for node in forms) == Counter(item["en"] for item in record["dosage_forms"])
    for item in record["functions"]:
        card = next(node for node in roles if node.attrs["data-function"] == item["en"])
        assert normalize(item[locale]) in normalize(card.text)
    for item in record["dosage_forms"]:
        form = next(node for node in forms if node.attrs["data-form"] == item["en"])
        assert normalize(item[locale]) in normalize(form.text)
    for family, field in (("tx-role-purpose", "summary"), ("tx-role-grade", "grade_note")):
        block = next(node for node in nodes if _class(node, family))
        paragraphs = [node for node in block.descendants() if node.tag == "p"]
        assert len(paragraphs) == 1 and normalize(paragraphs[0].text) == normalize(record[field][locale])
    # The catalogue provides independent lists, not role × dosage-form pairs.
    assert not any("data-function" in node.attrs and "data-form" in node.attrs for node in nodes)
    assert not any(form in list(role.descendants()) for role in roles for form in forms)
    assert not any(role in list(form.descendants()) for role in roles for form in forms)
    for svg in (node for node in nodes if node.tag == "svg"):
        assert svg.attrs["aria-hidden"] == "true" and svg.attrs["data-decorative"] == "true"
    return story, roles, forms


@pytest.mark.parametrize("identifier", tuple(RECORDS))
def test_each_material_graphic_preserves_actual_bilingual_roles_forms_summary_grade_and_source_data(identifier):
    record = deepcopy(RECORDS[identifier])
    original = deepcopy(record)
    for locale in ("ko", "en"):
        markup = Markup(role_overview_html(record, locale))
        _story(markup, record, locale)
        assert record == original


def test_related_polymers_and_multifunctional_materials_do_not_gain_inferred_roles_or_role_form_pairs():
    expected = {
        "microcrystalline-cellulose": {"Diluent / filler", "Disintegrant"},
        "starch": {"Diluent / filler", "Binder", "Disintegrant"},
        "pregelatinized-starch": {"Binder"},
        "polyvinylpyrrolidone": {"Binder"},
        "crospovidone": {"Disintegrant"},
    }
    for identifier, labels in expected.items():
        record = RECORDS[identifier]
        assert {item["en"] for item in record["functions"]} == labels
        _, roles, _ = _story(Markup(role_overview_html(record, "en")), record, "en")
        assert {node.attrs["data-function"] for node in roles} == labels
    alginate = RECORDS["sodium-alginate"]
    _, roles, forms = _story(Markup(role_overview_html(alginate, "en")), alginate, "en")
    assert len(roles) == len(forms) == 3  # Six authored labels, not nine validated combinations.


def test_candidate_language_and_selected_grade_route_restrictions_remain_in_original_labels():
    for identifier, form in (
        ("poloxamer-188", "Parenteral formulations/bioprocessing with selected grades"),
        ("hydroxypropyl-beta-cyclodextrin", "Injectables with selected low-endotoxin grades"),
    ):
        record = RECORDS[identifier]
        story, _, forms = _story(Markup(role_overview_html(record, "en")), record, "en")
        assert any(node.attrs["data-form"] == form and form in node.text for node in forms)
        assert normalize(record["grade_note"]["en"]) in normalize(story.text)
    candidates = [record for record in RECORDS.values() if any("candidate" in item["en"].lower() for item in record["functions"])]
    assert candidates
    for record in candidates:
        _, roles, _ = _story(Markup(role_overview_html(record, "en")), record, "en")
        for item in record["functions"]:
            if "candidate" in item["en"].lower():
                card = next(node for node in roles if node.attrs["data-function"] == item["en"])
                assert item["en"] in card.text


def test_unmapped_role_fallback_preserves_labels_and_escapes_text_and_attributes():
    record = deepcopy(RECORDS["lactose"])
    attack = '<script>attack()</script><img data-hostile="yes" src=x onerror="attack()"> & source'
    record["id"] = '\" data-hostile="yes" <script>record()</script>'
    record["functions"] = [{"ko": "미분류 원문 기능 " + attack, "en": "Unmapped exact role " + attack}]
    record["dosage_forms"] = [{"ko": "한정된 원문 제형 " + attack, "en": "Qualified original form " + attack}]
    record["summary"] = {"ko": attack, "en": attack}
    record["grade_note"] = {"ko": attack, "en": attack}
    original = deepcopy(record)
    for locale in ("ko", "en"):
        markup = Markup(role_overview_html(record, locale))
        story, _, _ = _story(markup, record, locale)
        assert attack in story.text
        assert not any(node.tag in {"script", "iframe"} or "data-hostile" in node.attrs for node in markup.nodes)
        assert not any(key.lower().startswith("on") for node in markup.nodes for key in node.attrs)
        assert record == original


def test_role_comparison_matches_all_one_hundred_materials_without_inferring_role_form_pairs_or_sources():
    from presentation.excipient_role_comparison import role_comparison_data

    records = deepcopy(list(RECORDS.values()))
    original = deepcopy(records)
    assert len(records) == 100
    role_order = list(dict.fromkeys(item["en"] for record in records for item in record["functions"]))
    for locale in ("ko", "en"):
        frame = role_comparison_data(records, locale)
        assert len(frame) == len(records) * len(role_order)
        assert frame["role_en"].drop_duplicates().tolist() == role_order
        assert frame["material_id"].drop_duplicates().tolist() == [record["id"] for record in records]
        assert set(frame["state"]) <= {"listed", "not_listed"}
        for record in records:
            material = frame.loc[frame["material_id"] == record["id"]]
            assert set(material.loc[material["state"] == "listed", "role_en"]) == {item["en"] for item in record["functions"]}
            for cell in material.to_dict("records"):
                items = [item for item in record["functions"] if item["en"] == cell["role_en"]]
                assert cell["function_items"] == items
                assert cell["item_role_en"] == "\n".join(item["en"] for item in items)
                assert cell["item_role_ko"] == "\n".join(item["ko"] for item in items)
                assert cell["form_context"] == "\n".join(item[locale] for item in record["dosage_forms"])
                assert cell["grade_note"] == record["grade_note"][locale]
                # Only IDs explicitly attached to this exact function may bind.
                identifiers = list(dict.fromkeys(identifier for item in items for identifier in item.get("source_ids", [])))
                registry = {source["id"]: source for source in record["material_profile"]["sources"]}
                for reference in record["references"]:
                    if reference.get("source_id"):
                        registry.setdefault(reference["source_id"], reference)
                assert cell["role_source_ids"] == identifiers
                assert cell["role_sources"] == [registry[identifier] for identifier in identifiers if identifier in registry]
                if not identifiers:
                    assert cell["source_binding"] == ("not_recorded" if items else "not_applicable")
                elif all(identifier in registry for identifier in identifiers):
                    assert cell["source_binding"] == "linked"
        assert records == original


def test_comparison_distinguishes_missing_functions_from_known_empty_and_binds_only_explicit_role_sources():
    from presentation.excipient_role_comparison import role_comparison_data

    known = deepcopy(RECORDS["lactose"])
    source = {"id": "synthetic-function-source", "title": "Synthetic explicit role reference",
              "url": "https://example.invalid/explicit-role-reference"}
    known["material_profile"]["sources"].append(source)
    known["functions"][0]["source_ids"] = [source["id"]]
    missing, empty, malformed = (deepcopy(known) for _ in range(3))
    missing["id"], empty["id"], malformed["id"] = "missing-function-fixture", "empty-function-fixture", "malformed-function-fixture"
    missing.pop("functions")
    empty["functions"] = []
    malformed["functions"] = [{"ko": "미확인 원문", "en": ""}]
    records = [known, missing, empty, malformed]
    original = deepcopy(records)
    frame = role_comparison_data(records, "en").set_index("material_id")
    assert frame.loc[known["id"], "state"] == "listed"
    assert frame.loc[missing["id"], "state"] == frame.loc[malformed["id"], "state"] == "unknown"
    assert frame.loc[missing["id"], "glyph"] == "?" and frame.loc[empty["id"], "glyph"] == "—"
    assert frame.loc[empty["id"], "state"] == "not_listed"
    assert frame.loc[known["id"], "role_source_ids"] == [source["id"]]
    assert frame.loc[known["id"], "role_sources"] == [source]
    assert frame.loc[known["id"], "source_binding"] == "linked"
    assert source["title"] in frame.loc[known["id"], "role_source_text"]
    assert all(frame.loc[identifier, "role_sources"] == [] for identifier in (missing["id"], empty["id"], malformed["id"]))
    assert records == original


def _comparison_shell():
    import streamlit as st
    from presentation.excipient_role_comparison import render_role_comparison

    render_role_comparison(st.session_state["records"], key_prefix="role-comparison-fixture")


def test_distinct_english_roles_with_the_same_korean_label_keep_separate_chart_rows():
    records = deepcopy([RECORDS["sodium-alginate"], RECORDS["gelatin"]])
    original = deepcopy(records)
    app = AppTest.from_function(_comparison_shell)
    app.session_state["records"] = records
    app.session_state["ui_language"] = "ko"
    app.run(timeout=30)
    assert not app.exception
    charts = app.get("vega_lite_chart")
    assert len(charts) == 1
    spec = json.loads(charts[0].proto.spec)
    expected = list(dict.fromkeys(item["en"] for record in records for item in record["functions"]))
    for layer in spec["layer"]:
        axis = layer["encoding"]["y"]
        assert axis["field"] == "role_en" and axis["sort"] == expected
        expression = axis["axis"]["labelExpr"]
        labels = json.loads(expression[1:-len(")[datum.label]")])
        assert labels["Thickener"] == labels["Viscosity modifier"] == "점증제"
    assert app.session_state["records"] == original


def test_two_role_matrix_reserves_a_step_per_row_instead_of_a_fixed_total_height():
    records = deepcopy([RECORDS["polyvinylpyrrolidone"], RECORDS["crospovidone"]])
    app = AppTest.from_function(_comparison_shell)
    app.session_state["records"] = records
    app.run(timeout=30)
    assert not app.exception
    spec = json.loads(app.get("vega_lite_chart")[0].proto.spec)
    assert isinstance(spec["height"], dict) and spec["height"]["step"] >= 30
    for layer in spec["layer"]:
        assert layer["encoding"]["y"]["field"] == "role_en"
        assert layer["encoding"]["y"]["sort"] == ["Binder", "Disintegrant"]


def test_role_overview_in_real_app_preserves_filters_variants_notes_checks_and_current_export(monkeypatch):
    downloads = capture_downloads(monkeypatch)
    app = open_review()
    rp = PREFIX + "review:lactose:"
    app.text_input(key=PREFIX + "query").set_value("lactose").run(timeout=30)
    function = RECORDS["lactose"]["functions"][0]["en"]
    app.selectbox(key=PREFIX + "function").set_value(function).run(timeout=30)
    app.multiselect(key=PREFIX + "compare").set_value(["lactose", "microcrystalline-cellulose"]).run(timeout=30)
    app.selectbox(key=PREFIX + "material_variant:lactose").set_value(1).run(timeout=30)
    app.text_input(key=rp + "api_name").set_value("Customer API 원문 {raw}").run(timeout=30)
    note = "검토 원문 <literal> · retain the user's source qualification"
    app.text_area(key=rp + "notes").set_value(note).run(timeout=30)
    app.checkbox(key=rp + "check:identity_grade").check().run(timeout=30)
    assert not app.exception
    initial = deepcopy(workspace(app)["export"])
    semantic = {key: value for key, value in initial.items() if key != "created_at"}
    assert initial["source_scope"]["book_reference_record_ids"] == ["lactose"]
    assert initial["reference_view"]["identity_variant_index"] == 1
    assert initial["reference_view"]["material_identity_verified"] is False
    for locale in ("en", "ko"):
        downloads.clear()
        app.radio(key="ui_language").set_value(locale).run(timeout=45)
        assert not app.exception
        _story(ui_markup(app), RECORDS["lactose"], locale)
        assert app.selectbox(key=PREFIX + "selected").value == "lactose"
        assert app.selectbox(key=PREFIX + "selected").options == [record["name_" + locale] for record in search_excipients("lactose", function)]
        assert app.selectbox(key=PREFIX + "function").value == function
        assert app.multiselect(key=PREFIX + "compare").value == ["lactose", "microcrystalline-cellulose"]
        assert app.selectbox(key=PREFIX + "material_variant:lactose").value == 1
        assert app.text_input(key=rp + "api_name").value == "Customer API 원문 {raw}"
        assert app.text_area(key=rp + "notes").value == note
        assert app.checkbox(key=rp + "check:identity_grade").value is True
        current = workspace(app)["export"]
        assert {key: value for key, value in current.items() if key != "created_at"} == semantic
        assert json.loads(downloads["excipient-review-lactose.json"]) == current
