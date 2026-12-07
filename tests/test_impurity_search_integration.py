"""Search is reachable before SAR and does not rebind other analysis outputs."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def enter_search(app):
    app.segmented_control(key="analysis_view").set_value("불순물 검색").run(timeout=45)
    assert not app.exception


def query_widget(app):
    return next(widget for widget in app.text_input if str(widget.key).startswith("impurity_search:") and str(widget.key).endswith(":query"))


def search(app, query):
    query_widget(app).set_value(query).run(timeout=45)
    next(button for button in app.button if str(button.key).startswith("impurity_search:") and str(button.key).endswith(":submit")).click().run(timeout=45)
    assert not app.exception
    key = app.session_state["_impurity_search_active_project"]
    return app.session_state["_impurity_search_workspaces"][key]["report"]


def test_app_exposes_impurity_search_before_any_structural_assessment_without_external_requests():
    with patch("requests.get", side_effect=AssertionError("Unconsented network request")) as network:
        app = AppTest.from_file(APP).run(timeout=45)
        enter_search(app)
        assert app.session_state["results"] is None
        report = search(app, "카페인")
    assert network.call_count == 0
    assert report["schema"] == "impurity-evidence-search.v1"
    assert report["status"] == "matches"
    assert report["automatic_external_lookup"] is False
    caffeine = next(match for match in report["matches"] if match["parent_id"] == "caffeine")
    assert any(row["name"] == "Theophylline" and row["genotoxicity"]["studies"] for row in caffeine["inventory"]["rows"])
    assert app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
    assert any("불순물" in str(element.value) for element in app.markdown)


def test_search_navigation_preserves_sar_be_and_ntr_records_and_inputs():
    app = AppTest.from_file(APP).run(timeout=45)
    app.text_input(key="compound_name_input").set_value("acetaminophen")
    app.text_area(key="smiles").set_value("CC(=O)Nc1ccc(O)cc1")
    app.button(key="sar_run_assessment").click().run(timeout=45)
    assert not app.exception
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
    app.button(key="be_calculate").click().run(timeout=45)
    assert not app.exception
    app.session_state["ntr_docs"] = ["Synthetic retained source state"]
    before = {key: deepcopy(app.session_state[key]) for key in ("results", "evidence_package", "be_export", "ntr_docs")}
    be = app.session_state["be_result"].to_dict()
    enter_search(app)
    report = search(app, "69-72-7")
    assert report["status"] == "matches"
    for key, value in before.items():
        assert app.session_state[key] == value
    assert app.session_state["be_result"].to_dict() == be
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    assert not app.exception
    assert app.text_input(key="compound_name_input").value == "acetaminophen"
    assert app.text_area(key="smiles").value == "CC(=O)Nc1ccc(O)cc1"
    assert app.session_state["results"] == before["results"]


def test_search_navigation_is_translated_without_altering_query_or_search_report():
    app = AppTest.from_file(APP).run(timeout=45)
    enter_search(app)
    report = deepcopy(search(app, "4-aminophenol"))
    app.radio(key="ui_language").set_value("en").run(timeout=45)
    assert not app.exception
    assert "Impurity search" in app.segmented_control(key="analysis_view").options
    assert query_widget(app).value == "4-aminophenol"
    active = app.session_state["_impurity_search_active_project"]
    assert app.session_state["_impurity_search_workspaces"][active]["report"] == report


def test_literature_metadata_is_plain_text_and_truncated_candidate_count_is_explicit():
    app = AppTest.from_string('''
from presentation.impurity_search import _literature_section
_literature_section({"status": "matches", "provider_total": 12, "truncated": True,
    "records": [{"pmid": "123456", "title": "Synthetic title", "journal": "[journal](https://example.invalid)",
                 "published": "![date](https://example.invalid/image)", "review_status": "unreviewed"}]},
    key_prefix="synthetic-metadata:")
''').run(timeout=45)
    assert not app.exception
    assert any("[journal](https://example.invalid)" in item.value for item in app.text)
    assert not any("https://example.invalid" in str(item.value) for group in (app.markdown, app.caption) for item in group)
    assert any("1 / 12" in item.value for item in app.caption)
