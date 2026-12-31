"""Calculated property comparisons retain graph binding, units and snapshots."""
from copy import deepcopy
import json

import pandas as pd
import pyarrow as pa
import pytest
from rdkit.Chem import Descriptors, Lipinski
from streamlit.testing.v1 import AppTest

from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from core.structure import canonical_molecule_from_smiles
from presentation.impurity_list import _bound_molecule
from presentation.property_charts import (
    MAX_REFERENCES, METRICS, build_property_chart, build_property_comparison,
)


APAP = "CC(=O)Nc1ccc(O)cc1"


@pytest.fixture
def inventory():
    return build_impurity_inventory(build_pharmacopoeial_review("Acetaminophen", APAP))


def reference(smiles="CCO", **overrides):
    _, audit = canonical_molecule_from_smiles(smiles)
    row = {"row_id": "synthetic-reference", "name": "Synthetic reference", "name_ko": "시험용 참고 구조",
           "identity_status": "reference_name_linked", "origin_kind": "official_reference",
           "structure": {"status": "available_reference", "canonical_smiles": audit["canonical_smiles"],
                         "graph_fingerprint": audit["graph_fingerprint"], "audit": audit,
                         "source_url": "https://example.org/graph"},
           "source_assertions": [{"record_id": "SOURCE-1", "title": "Original reference title", "url": "https://example.org/source"}]}
    row.update(overrides)
    return row


def chart_rows(chart):
    return [row for data in chart.to_dict().get("datasets", {}).values() for row in data]


def test_actual_inventory_matches_depiction_gating_and_unrounded_rdkit_values(inventory):
    original = deepcopy(inventory)
    frame = build_property_comparison(APAP, "Acetaminophen", inventory["rows"])
    assert frame.iloc[0]["series"] == "parent"
    assert frame["source_row_id"].tolist()[1:] == [row["row_id"] for row in inventory["rows"]]
    mol, _ = canonical_molecule_from_smiles(APAP)
    assert frame.iloc[0]["molecular_weight"] == Descriptors.MolWt(mol)
    assert frame.iloc[0]["logp"] == Descriptors.MolLogP(mol)
    assert frame.iloc[0]["tpsa"] == Descriptors.TPSA(mol)
    assert frame.iloc[0]["hbd"] == Lipinski.NumHDonors(mol)
    for position, row in enumerate(inventory["rows"], 1):
        available = _bound_molecule(row) is not None
        assert (frame.iloc[position]["status"] == "available") == available
        if not available:
            assert all(pd.isna(frame.iloc[position][metric]) for metric in METRICS)
    assert inventory == original


@pytest.mark.parametrize("mutation", ["identity", "status", "fingerprint", "audit", "audit_fingerprint", "missing", "invalid", "conflict"])
def test_bad_or_withheld_bindings_never_acquire_zero_descriptors(mutation):
    row = reference()
    if mutation == "identity": row["identity_status"] = ["reference_name_linked"]
    elif mutation == "status": row["structure"]["status"] = {"available_reference": True}
    elif mutation == "fingerprint": row["structure"]["graph_fingerprint"] = "stale"
    elif mutation == "audit": row["structure"]["audit"] = None
    elif mutation == "audit_fingerprint": row["structure"]["audit"]["graph_fingerprint"] = "wrong"
    elif mutation == "missing": row["structure"]["canonical_smiles"] = None
    elif mutation == "invalid":
        row["structure"]["canonical_smiles"] = "not a SMILES"
        row["structure"]["audit"]["canonical_smiles"] = "not a SMILES"
    elif mutation == "conflict": row["identity_status"] = "identity_conflict"
    before = deepcopy(row)
    frame = build_property_comparison(APAP, "Parent", [row])
    assert frame.iloc[1]["status"] != "available"
    assert all(pd.isna(frame.iloc[1][metric]) for metric in METRICS)
    assert row == before


def test_candidate_and_hypothesis_scope_and_original_sources_are_preserved():
    candidate = reference(identity_status="source_linked_candidate")
    candidate["structure"]["status"] = "candidate_reference"
    hypothesis = reference(identity_status="predicted_graph")
    hypothesis["structure"]["status"] = "predicted_graph"
    frame = build_property_comparison(APAP, "Parent", [candidate, hypothesis], locale="en")
    assert "candidate" in frame.iloc[1]["structure_scope"].lower()
    assert "unverified" in frame.iloc[1]["structure_scope"].lower()
    assert "hypothesis" in frame.iloc[2]["structure_scope"].lower()
    assert frame.iloc[1]["source_titles"] == "Original reference title"
    assert frame.iloc[1]["source_urls"] == "https://example.org/graph\nhttps://example.org/source"


@pytest.mark.parametrize("metric,unit", [("molecular_weight", "g/mol"), ("logp", "dimensionless"), ("tpsa", "Å²")])
def test_each_chart_has_one_unscaled_metric_axis_and_original_values(metric, unit):
    frame = build_property_comparison(APAP, "Parent", [reference()], locale="en")
    original = frame.copy(deep=True)
    chart = build_property_chart(frame, metric, locale="en")
    spec = chart.to_dict()
    rows = chart_rows(chart)
    assert [row["plot_value"] for row in rows] == frame[metric].tolist()
    assert unit in spec["layer"][0]["encoding"]["x"]["title"]
    assert spec["layer"][0]["encoding"]["x"]["scale"]["zero"] is True
    assert spec["layer"][0]["mark"]["type"] == "bar"
    assert spec["layer"][0]["encoding"]["color"]["scale"]["range"] == ["#168C94", "#849BAA"]
    text = json.dumps(spec)
    assert "normalize" not in text and "domainMin" not in text and "domainMax" not in text
    assert not any("calculate" in transform for layer in spec["layer"] for transform in layer.get("transform", []))
    pd.testing.assert_frame_equal(frame, original)


def test_mobile_layout_budget_keeps_plot_room_and_full_names_in_tooltips():
    long_name = "A long original reference designation with unchanged source wording " * 3
    frame = build_property_comparison(APAP, "Current parent with a long original label", [reference(name=long_name)], locale="en")
    for metric in ("logp", "hbd"):
        chart = build_property_chart(frame, metric, locale="en")
        spec = chart.to_dict()
        encoding = spec["layer"][0]["encoding"]
        assert 120 <= encoding["y"]["axis"]["labelLimit"] <= 130
        assert encoding["y"]["axis"]["labelPadding"] == 6
        assert spec["padding"]["left"] <= 4 and spec["padding"]["right"] <= 52
        assert encoding["x"]["axis"]["tickCount"] == 4
        assert encoding["x"]["axis"]["labelOverlap"] is True
        assert spec["config"]["legend"]["columns"] == 1
        assert spec["config"]["legend"]["labelLimit"] == 240
        assert "name" in {item["field"] for item in encoding["tooltip"]}
        assert chart_rows(chart)[1]["name"] == long_name
        assert [row["plot_value"] for row in chart_rows(chart)] == frame[metric].tolist()


def test_negative_clogp_and_zero_count_are_real_values_not_missing_replacements():
    frame = build_property_comparison("O", "Water graph", [reference("C")])
    chart = build_property_chart(frame, "logp")
    assert frame.iloc[0]["logp"] < 0
    assert chart_rows(chart)[0]["plot_value"] == Descriptors.MolLogP(canonical_molecule_from_smiles("O")[0])
    counts = build_property_chart(frame, "hbd").to_dict()
    assert counts["layer"][0]["encoding"]["x"]["axis"]["tickMinStep"] == 1
    assert str(frame["hbd"].dtype) == "Int64"
    assert frame.iloc[1]["hbd"] == 0


@pytest.mark.parametrize("metric", ["hbd", "hba", "rotatable_bonds", "ring_count"])
def test_count_descriptors_keep_independent_integer_axes(metric):
    frame = build_property_comparison(APAP, "Parent", [reference()])
    chart = build_property_chart(frame, metric, locale="en")
    spec = chart.to_dict()
    assert [row["plot_value"] for row in chart_rows(chart)] == frame[metric].tolist()
    assert spec["layer"][0]["encoding"]["x"]["axis"]["format"] == "d"
    assert "count" in spec["layer"][0]["encoding"]["x"]["title"]


@pytest.mark.parametrize("smiles", ["CC(=O)[O-].[Na+]", "[13CH3]CO"])
def test_salts_fragments_and_isotopes_are_not_silently_removed(smiles):
    mol, audit = canonical_molecule_from_smiles(smiles)
    frame = build_property_comparison(smiles, "Supplied graph", [])
    assert frame.iloc[0]["molecular_weight"] == Descriptors.MolWt(mol)
    assert frame.iloc[0]["canonical_smiles"] == audit["canonical_smiles"]
    assert frame.iloc[0]["fragment_count"] == audit["summary"]["fragment_count"]


@pytest.mark.parametrize("smiles", ["[Na+].[Cl-]", "CCO.CN", "CC(=O)[O-].[Na+]"])
def test_disconnected_graph_clogp_is_withheld_without_removing_other_graph_descriptors(smiles, monkeypatch):
    mol, audit = canonical_molecule_from_smiles(smiles)
    monkeypatch.setattr(Descriptors, "MolLogP", lambda _mol: pytest.fail("Disconnected cLogP must not be calculated"))
    frame = build_property_comparison(smiles, "Whole disconnected graph", [], locale="en")
    parent = frame.iloc[0]
    assert parent["status"] == "available"
    assert pd.isna(parent["logp"])
    assert parent["logp_status"] == "disconnected_graph"
    assert "withheld" in parent["logp_reason"]
    assert "Whole preserved disconnected graph" in parent["structure_scope"]
    assert parent["fragment_count"] == 2
    assert parent["canonical_smiles"] == audit["canonical_smiles"]
    assert parent["molecular_weight"] == Descriptors.MolWt(mol)
    assert parent["tpsa"] == Descriptors.TPSA(mol)
    assert build_property_chart(frame, "logp", locale="en") is None
    assert chart_rows(build_property_chart(frame, "molecular_weight"))[0]["plot_value"] == Descriptors.MolWt(mol)
    assert chart_rows(build_property_chart(frame, "tpsa"))[0]["plot_value"] == Descriptors.TPSA(mol)


def test_disconnected_reference_has_no_clogp_bar_or_zero_but_keeps_other_metrics():
    frame = build_property_comparison(APAP, "Connected parent", [reference("CCO"), reference("[Na+].[Cl-]", row_id="SALT")], locale="en")
    rows = chart_rows(build_property_chart(frame, "logp", locale="en"))
    assert [row["source_row_id"] for row in rows] == ["", "synthetic-reference"]
    assert pd.isna(frame.iloc[2]["logp"])
    assert frame.iloc[2]["molecular_weight"] == pytest.approx(58.443)
    assert frame.iloc[2]["tpsa"] == 0  # A real whole-graph TPSA zero is retained.
    assert [row["source_row_id"] for row in chart_rows(build_property_chart(frame, "molecular_weight"))] == ["", "synthetic-reference", "SALT"]


def test_reference_limit_and_selection_keep_parent_and_original_record_order():
    records = [reference(row_id=f"R-{i}", name=f"Reference {i}") for i in range(12)]
    frame = build_property_comparison(APAP, "Parent", records)
    assert len(frame) == 13
    assert len(chart_rows(build_property_chart(frame, "molecular_weight"))) == 1 + MAX_REFERENCES
    ids = [frame.iloc[12]["comparison_id"], frame.iloc[1]["comparison_id"]]
    rows = chart_rows(build_property_chart(frame, "molecular_weight", ids))
    assert [row["source_row_id"] for row in rows] == ["", "R-0", "R-11"]
    assert len(chart_rows(build_property_chart(frame, "molecular_weight", []))) == 1


@pytest.mark.parametrize("parent", [None, "", "bad input"])
def test_missing_or_invalid_parent_is_explicit_and_no_comparison_is_drawn(parent):
    frame = build_property_comparison(parent, "Parent", [reference()])
    assert all(pd.isna(frame.iloc[0][metric]) for metric in METRICS)
    assert build_property_chart(frame, "molecular_weight") is None


def _component():
    import streamlit as st
    from presentation.property_charts import render_property_comparison
    st.radio("Language", ["ko", "en"], key="ui_language")
    render_property_comparison(st.session_state["parent_smiles"], "Assessment snapshot", st.session_state["references"], key_prefix="property-test")


def charts(app):
    return [*app.get("vega_lite_chart"), *app.get("arrow_vega_lite_chart")]


def chart_frame(app):
    chart = charts(app)[0]
    return next(pa.ipc.open_stream(dataset.data.data).read_all().to_pandas() for dataset in chart.proto.datasets if "plot_value" in pa.ipc.open_stream(dataset.data.data).read_all().column_names)


def test_widget_metric_reference_and_locale_changes_preserve_records_and_export_bytes(inventory):
    app = AppTest.from_function(_component)
    app.session_state["parent_smiles"] = APAP
    app.session_state["references"] = deepcopy(inventory["rows"])
    snapshot = {"results": {"canonical_smiles": APAP, "scope": "stored"}, "export": b'original export bytes', "dose": 250}
    app.session_state["scientific_snapshot"] = deepcopy(snapshot)
    app.run(timeout=30)
    assert not app.exception
    assert charts(app)[0].proto.alt.startswith("구조 기반 계산 물성 비교")
    choices = list(app.multiselect(key="property-test:compounds").value)
    before_mw = chart_frame(app)
    assert before_mw.iloc[0]["plot_value"] == Descriptors.MolWt(canonical_molecule_from_smiles(APAP)[0])
    app.selectbox(key="property-test:metric").set_value("logp").run(timeout=30)
    assert not app.exception
    assert chart_frame(app).iloc[0]["plot_value"] == Descriptors.MolLogP(canonical_molecule_from_smiles(APAP)[0])
    app.multiselect(key="property-test:compounds").set_value(choices[:1]).run(timeout=30)
    app.radio(key="ui_language").set_value("en").run(timeout=30)
    assert not app.exception
    assert charts(app)[0].proto.alt.startswith("Graph-derived property comparison")
    assert app.selectbox(key="property-test:metric").value == "logp"
    assert app.multiselect(key="property-test:compounds").value == choices[:1]
    assert len(chart_frame(app)) == 1 + len(choices[:1])
    assert app.session_state["references"] == inventory["rows"]
    assert app.session_state["scientific_snapshot"] == snapshot
    assert len(app.selectbox(key="property-test:metric").options) == 7
    app.selectbox(key="property-test:metric").set_value("hbd").run(timeout=30)
    assert not app.exception
    assert chart_frame(app).iloc[0]["plot_value"] == Lipinski.NumHDonors(canonical_molecule_from_smiles(APAP)[0])
    assert app.session_state["references"] == inventory["rows"]
    assert app.session_state["scientific_snapshot"] == snapshot


def test_ui_unavailable_parent_and_reference_show_reasons_without_chart_or_zero():
    app = AppTest.from_function(_component)
    app.session_state["parent_smiles"] = "invalid input"
    app.session_state["references"] = [{"row_id": "UNRESOLVED", "name": "Unknown letter", "structure": {"status": "unavailable"}}]
    app.run(timeout=30)
    assert not app.exception
    assert not charts(app)
    text = "\n".join(item.value for item in [*app.caption, *app.info])
    assert "0으로 대체하지 않습니다" in text
    assert any("Unknown letter" in str(table.value) for table in app.dataframe)


def test_ui_disconnected_parent_explains_clogp_withholding_and_other_metrics_remain_available():
    app = AppTest.from_function(_component)
    app.session_state["parent_smiles"] = "CCO.CN"
    app.session_state["references"] = [reference("CCO")]
    app.session_state["scientific_snapshot"] = {"export": b'unchanged original export', "smiles": "CCO.CN"}
    app.run(timeout=30)
    assert not app.exception and charts(app)
    mw = chart_frame(app).iloc[0]["plot_value"]
    app.radio(key="ui_language").set_value("en")
    app.selectbox(key="property-test:metric").set_value("logp").run(timeout=30)
    assert not app.exception and not charts(app)
    text = "\n".join(item.value for item in app.info)
    assert "disconnected" in text and "not replaced with zero" in text
    assert "Individual components, composition and an active parent are not selected automatically" in text
    assert any("cLogP withheld" in str(value) for table in app.dataframe for value in table.value.to_numpy().ravel())
    app.selectbox(key="property-test:metric").set_value("molecular_weight").run(timeout=30)
    assert not app.exception and chart_frame(app).iloc[0]["plot_value"] == mw
    assert app.session_state["scientific_snapshot"] == {"export": b'unchanged original export', "smiles": "CCO.CN"}
