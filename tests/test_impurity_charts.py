"""Actual filtered records and each condition-qualified assay stay separate."""
from copy import deepcopy
import json
from unittest.mock import patch

import pandas as pd
import pyarrow as pa
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from presentation.impurity_charts import linkage_data, linkage_chart, study_data, study_charts
from presentation.impurity_list import _depiction, _linkage_facts, _list_frame, _studies


def _inventory():
    return build_impurity_inventory(build_pharmacopoeial_review("Acetaminophen", "CC(=O)Nc1ccc(O)cc1"))


def _data(chart):
    spec = chart.to_dict()
    return spec, next(iter(spec["datasets"].values()))


def test_linkage_matrix_keeps_filtered_entries_and_unknown_studies_without_fabricating_zeroes():
    report = _inventory()
    original = deepcopy(report)
    rows = report["rows"]
    facts = _linkage_facts(rows, _list_frame(rows))
    for locale in ("ko", "en"):
        data = linkage_data(facts, locale)
        assert len(data) == 3 * len(rows)
        assert data["row_id"].drop_duplicates().tolist() == [row["row_id"] for row in rows]
        for row in rows:
            cells = data.loc[data["row_id"] == row["row_id"]].set_index("factor")
            assert cells.loc["source_records", "count"] == len(row["source_assertions"])
            studies = _studies(row)
            if studies:
                assert cells.loc["study_records", "count"] == len(studies)
            else:
                assert pd.isna(cells.loc["study_records", "count"])
                assert cells.loc["study_records", "cell_label"] != "0"
            assert cells.loc["structure", "cell_label"] != "0"
        spec, records = _data(linkage_chart(facts, locale))
        assert len(records) == len(data) and "aggregate" not in json.dumps(spec)
    missing = linkage_data([{"row_id": "unknown", "name": "Unknown record"}], "en")
    assert missing["count"].isna().all() and set(missing["cell_label"]) == {"?"}
    assert report == original


def test_misbound_graph_and_malformed_source_records_remain_withheld_or_unknown_in_matrix():
    row = next(row for row in _inventory()["rows"] if _studies(row))
    row["structure"]["graph_fingerprint"] = "synthetic-corrupt-binding"
    row["source_assertions"] = ["Unparseable source slot"]
    original = deepcopy(row)
    data = linkage_data(_linkage_facts([row], _list_frame([row])), "en").set_index("factor")
    assert data.loc["structure", "state"] == "withheld"
    assert data.loc["source_records", "cell_label"] == "?"
    assert pd.isna(data.loc["study_records", "count"])
    assert data.loc["study_records", "state"] == "withheld"
    assert row == original


def test_apap_matrix_structure_cells_match_actual_five_depictions_and_three_missing_graphs():
    rows = _inventory()["rows"]
    expected = {row["row_id"]: _depiction(row, width=280, height=150) is not None for row in rows}
    assert sum(expected.values()) == 5 and len(expected) - sum(expected.values()) == 3
    frame = _list_frame(rows)
    # Pandas string columns may return float NaN for absent SVGs. None and an
    # empty string must also remain absent, without relying on their truthiness.
    images = frame["구조"].astype(object).tolist()
    missing = (float("nan"), None, "")
    for index, value in zip((index for index, row in enumerate(rows) if not expected[row["row_id"]]), missing):
        images[index] = value
    frame["구조"] = pd.Series(images, dtype=object)
    for locale in ("ko", "en"):
        cells = linkage_data(_linkage_facts(rows, frame), locale)
        structures = cells.loc[cells["factor"] == "structure"].set_index("row_id")
        shown_label = "Shown" if locale == "en" else "표시"
        assert {identifier: cell == shown_label for identifier, cell in structures["cell_label"].items()} == expected
        assert (structures["cell_label"] == shown_label).sum() == 5
        assert (structures["cell_label"] == "?").sum() == 3
    for available in (True, False):
        selected = [index for index, row in enumerate(rows) if expected[row["row_id"]] is available]
        filtered = linkage_data(_linkage_facts([rows[index] for index in selected], frame.iloc[selected]), "en")
        structures = filtered.loc[filtered["factor"] == "structure"]
        assert set(structures["row_id"]) == {rows[index]["row_id"] for index in selected}
        assert set(structures["cell_label"]) == ({"Shown"} if available else {"?"})


def _assay_facts():
    base = {"study_id": "same-summary", "source_group_id": "same-original-study",
            "assay": "Assay summary", "type_label": "In vitro", "system": "Cell system",
            "context": "Without S9 · 4–12 µg/mL · 4 h", "article": "Test article · CAS · free base",
            "qualification": "Unconfirmed · not repeated", "qualification_raw": "unconfirmed; not_repeated",
            "summary": "Original reported summary", "limitations": ["First original limit", "Second original limit"],
            "scope_limits": "Original study not independently reviewed", "source_title": "Original source title",
            "source_locator": "§3.3.6, p.19", "source_url": "https://example.org/source.pdf", "source_reference": "Original citation"}
    return [{**deepcopy(base), "endpoint": endpoint, "reported_result": result}
            for endpoint, result in (("bacterial_reverse_mutation", "positive"),
                                     ("bacterial_reverse_mutation", "negative"),
                                     ("chromosomal_aberration", "equivocal"),
                                     ("chromosomal_aberration", "not-recorded"))]


def test_assay_points_keep_every_duplicate_record_endpoint_and_full_conditions_and_sources():
    facts = _assay_facts()
    original = deepcopy(facts)
    for locale in ("ko", "en"):
        data = study_data(facts, locale)
        assert len(data) == 4 and data["record_key"].is_unique
        assert data["study_id"].nunique() == data["source_group_id"].nunique() == 1
        assert data["reported_result"].tolist() == ["positive", "negative", "equivocal", "unknown"]
        assert data.iloc[-1]["reported_result_raw"] == "not-recorded"
        assert "0" != data.iloc[-1]["result_label"]
        charts = study_charts(facts, locale)
        assert len(charts) == 2
        for endpoint, chart in charts:
            spec, records = _data(chart)
            assert len(records) == 2 and len({item["endpoint"] for item in records}) == 1
            assert spec["mark"]["type"] == "point" and spec["encoding"]["x"]["type"] == "nominal"
            assert len(spec["encoding"]["x"]["scale"]["domain"]) == 4
            assert "aggregate" not in json.dumps(spec) and "transform" not in spec
            tooltip_fields = {item["field"] for item in spec["encoding"]["tooltip"]}
            assert {"context", "article", "qualification", "qualification_raw", "limitations", "scope_limits",
                    "source_title", "source_locator", "source_url", "source_reference", "source_group_id"} <= tooltip_fields
            assert all("First original limit" in item["limitations"] and "Second original limit" in item["limitations"] for item in records)
            assert all(item["source_group_id"] == "same-original-study" for item in records)
    assert facts == original


def _shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.impurity_list import render_impurity_inventory

    render_language_selector()
    render_impurity_inventory(st.session_state["inventory"], key_prefix="chart-fixture")


def _chart_frames(app):
    frames = []
    for chart in app.get("vega_lite_chart"):
        for dataset in chart.proto.datasets:
            frames.append(pa.ipc.open_stream(dataset.data.data).read_all().to_pandas())
    return frames


def _picker(app, prefix):
    return next(item for item in app.selectbox if str(item.key).startswith(prefix))


def test_component_charts_follow_existing_filters_selection_and_locale_without_changing_export(monkeypatch):
    downloads = {}
    module_original, bound_original = st.download_button, DeltaGenerator.download_button

    def module_capture(label, data, file_name=None, *args, **kwargs):
        downloads[file_name] = data
        return module_original(label, data, file_name, *args, **kwargs)

    def bound_capture(self, label, data, file_name=None, *args, **kwargs):
        downloads[file_name] = data
        return bound_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_capture)
    monkeypatch.setattr(DeltaGenerator, "download_button", bound_capture)
    report = _inventory()
    original = deepcopy(report)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Charts must use current local records")) as network:
        app = AppTest.from_function(_shell)
        app.session_state["inventory"] = report
        app.run(timeout=45)
        assert not app.exception
        assert json.loads(downloads["impurity-evidence-inventory.json"]) == original
        frames = _chart_frames(app)
        matrix = next(frame for frame in frames if "factor" in frame)
        assert set(matrix["row_id"]) == {row["row_id"] for row in report["rows"]}
        structures = matrix.loc[matrix["factor"] == "structure"]
        assert (structures["cell_label"] == "표시").sum() == 5
        assert (structures["cell_label"] == "?").sum() == 3
        chosen = _picker(app, "impurity_row:").value
        selected_row = next(row for row in report["rows"] if row["row_id"] == chosen)
        study_frames = [frame for frame in frames if "reported_result" in frame]
        assert sum(len(frame) for frame in study_frames) == len(_studies(selected_row))
        assert all(frame["endpoint"].nunique() == 1 for frame in study_frames)
        plotted = pd.concat(study_frames, ignore_index=True)
        expected_studies = {study["study_id"]: study for study in _studies(selected_row)}
        assert set(plotted["study_id"]) == set(expected_studies)
        for record in plotted.to_dict("records"):
            raw = expected_studies[record["study_id"]]
            assert record["source_url"] == raw["source"]["url"] and record["source_title"] == raw["source"]["title"]
            assert record["source_group_id"] == raw["source_group_id"]
            assert record["qualification_raw"] == raw["reporter_qualification"]
        study_key = _picker(app, "impurity_study:").key
        study_id = _picker(app, "impurity_study:").value
        app.radio(key="ui_language").set_value("en").run(timeout=45)
        assert not app.exception
        assert _picker(app, "impurity_row:").value == chosen
        assert _picker(app, "impurity_study:").key == study_key and _picker(app, "impurity_study:").value == study_id
        assert json.loads(downloads["impurity-evidence-inventory.json"]) == original
        unknown = next(row for row in report["rows"] if row["identity_status"] == "unresolved_source_item")
        app.selectbox(key="impurity_origin_filter").set_value(unknown["origin_kind"]).run(timeout=45)
        assert not app.exception
        matrix = next(frame for frame in _chart_frames(app) if "factor" in frame)
        assert set(matrix["row_id"]) == {row["row_id"] for row in report["rows"] if row["origin_kind"] == unknown["origin_kind"]}
        app.text_input(key="impurity_name_query").set_value(unknown["raw_designations"][0]).run(timeout=45)
        assert not app.exception
        expected = [row for row in report["rows"] if row["origin_kind"] == unknown["origin_kind"] and unknown["raw_designations"][0].casefold() in
                    " ".join([row["name_ko"], row["name"]] + row["raw_designations"]).casefold()]
        matrix = next(frame for frame in _chart_frames(app) if "factor" in frame)
        assert set(matrix["row_id"]) == {row["row_id"] for row in expected}
        structure_cells = matrix.loc[matrix["factor"] == "structure"].set_index("row_id")
        assert {identifier: label == "Shown" for identifier, label in structure_cells["cell_label"].items()} == {
            row["row_id"]: _depiction(row, width=280, height=150) is not None for row in expected}
        app.text_input(key="impurity_name_query").set_value("NO-MATCH-CHART-FIXTURE").run(timeout=45)
        assert not app.exception and not app.get("vega_lite_chart")
        assert json.loads(downloads["impurity-evidence-inventory.json"]) == original
        assert app.session_state["inventory"] == original and network.call_count == 0
