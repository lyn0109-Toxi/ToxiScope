"""Standalone impurity searches preserve analysis and source boundaries."""
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review


SCRIPT = """
import streamlit as st
from presentation.impurity_search import render_impurity_search
st.radio('Language', ['ko', 'en'], key='ui_language')
project = st.text_input('Synthetic project', value='PROJECT-A', key='test_project')
render_impurity_search(project_id=project)
"""
APAP = "CC(=O)Nc1ccc(O)cc1"
CAFFEINE = "Cn1c(=O)c2c(ncn2C)n(C)c1=O"


@pytest.fixture
def component():
    # The real app bootstrap refreshes presentation dependencies. Patch the
    # current module used by SCRIPT, rather than a stale collection-time import.
    return import_module("presentation.impurity_search")


@pytest.fixture(scope="module")
def inventories():
    return {
        "acetaminophen": build_impurity_inventory(build_pharmacopoeial_review("acetaminophen", APAP)),
        "caffeine": build_impurity_inventory(build_pharmacopoeial_review("caffeine", CAFFEINE)),
    }


def report(inventories, *, query="4-aminophenol", basis="impurity", parents=("acetaminophen",), status="matches", query_type="text"):
    matches = []
    for parent in parents if status == "matches" else ():
        inventory = deepcopy(inventories[parent])
        matched = next((row for row in inventory["rows"] if row["name"] == "4-Aminophenol"), inventory["rows"][0])
        matches.append({"parent_id": parent, "parent_name": parent,
                        "match_basis": basis, "matched_row_ids": [matched["row_id"]] if basis == "impurity" else [],
                        "inventory": inventory})
    return {"schema": "impurity-evidence-search.v1", "query": query, "query_type": query_type,
            "status": status, "search_scope": "local_catalogue", "automatic_external_lookup": False,
            "matches": matches, "coverage": {"parent_names": list(inventories), "source_checked_on": "2026-12-07"},
            "limitations": ["Synthetic test fixture; no completeness, safety or classification claim."]}


def literature(*, status="matches"):
    return {"schema": "impurity-literature-search.v1", "query": "4-aminophenol",
            "search_expression": '"4-aminophenol" AND genotoxicity', "status": status,
            "external_performed": True, "automatic_truth_extraction": False,
            "records": [{"pmid": "12345678", "title": "Synthetic assay results require original-source review",
                         "journal": "Synthetic journal", "published": "2025 Dec", "url": "https://pubmed.ncbi.nlm.nih.gov/12345678/",
                         "doi": None, "review_status": "unreviewed", "source_kind": "automated_bibliographic_candidate"}]
                        if status == "matches" else [],
            "error": {"code": "network_error", "message": "Lookup unavailable"} if status == "error" else None,
            "partial": False, "limitations": ["Bibliographic candidates only."]}


def control(app, kind, suffix):
    return next(item for item in getattr(app, kind)
                if str(item.key).startswith("impurity_search:") and str(item.key).endswith(":" + suffix))


def consent(app):
    return next(item for item in app.checkbox if str(item.key).startswith("impurity_search_consent:"))


def workspace(app):
    return app.session_state["_impurity_search_workspaces"][app.session_state["_impurity_search_active_project"]]


def download_keys(app):
    return [item.proto.id for item in app.get("download_button")]


def text(app):
    return "\n".join(str(item.value) for group in
                     (app.markdown, app.caption, app.warning, app.info, app.error, app.text) for item in group)


def start(**state):
    app = AppTest.from_string(SCRIPT)
    for key, value in state.items():
        app.session_state[key] = deepcopy(value)
    app.run(timeout=30)
    assert not app.exception
    return app


def search(app, query="4-aminophenol", *, query_type="text"):
    control(app, "selectbox", "query_type").set_value(query_type)
    control(app, "text_input", "query").set_value(query)
    control(app, "button", "submit").click().run(timeout=30)
    assert not app.exception
    return app


def test_standalone_initial_view_needs_no_sar_and_does_not_search_automatically(component):
    with patch.object(component, "search_impurity_evidence") as local, patch.object(component, "search_impurity_literature") as external:
        app = start()
    local.assert_not_called()
    external.assert_not_called()
    assert control(app, "text_input", "query").value == ""
    assert control(app, "selectbox", "query_type").value == "text"
    assert not consent(app).value
    assert not download_keys(app)
    assert "로컬 카탈로그" in text(app)


def test_impurity_matches_are_filtered_without_mutating_source_or_other_analysis(inventories, component):
    source = report(inventories)
    original = deepcopy(source)
    preserved = {"results": {"synthetic": "SAR"}, "evidence_package": {"synthetic": "package"},
                 "be_result": {"synthetic": "BE"}, "be_export": {"synthetic": "BE export"},
                 "ntr_docs": ["synthetic document"], "ntr_assertions": ["synthetic assertion"],
                 "impurity_inventory_export": {"synthetic": "original SAR inventory"},
                 "impurity_name_query": "Preserve original SAR name filter",
                 "impurity_origin_filter": "Preserve original SAR origin filter"}
    app = start(**preserved)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("No automatic network")) as network, \
         patch.object(component, "search_impurity_evidence", return_value=source) as local, \
         patch.object(component, "search_impurity_literature") as external:
        search(app)
    assert not app.exception and network.call_count == 0
    local.assert_called_once_with("4-aminophenol", query_type="text")
    external.assert_not_called()
    assert source == original
    assert workspace(app)["export"] == source
    for key, value in preserved.items():
        assert app.session_state[key] == value
    assert control(app, "selectbox", "parent").value == "acetaminophen"
    html = "\n".join(item.proto.body for item in app.get("html"))
    wanted = source["matches"][0]["matched_row_ids"]
    assert all('data-row-id="' + identifier + '"' in html for identifier in wanted)
    assert len([item for item in app.selectbox if str(item.key).startswith("impurity_row:")]) == 1
    picker = next(item for item in app.selectbox if str(item.key).startswith("impurity_row:"))
    assert picker.value in wanted and len(picker.options) == len(wanted)


def test_parent_match_renders_full_inventory_and_parent_picker_switches_without_search(inventories, component):
    source = report(inventories, query="source", basis="parent", parents=("acetaminophen", "caffeine"))
    with patch.object(component, "search_impurity_evidence", return_value=source) as local, \
         patch.object(component, "render_impurity_inventory") as render:
        app = search(start(), "source")
        first = render.call_args.args[0]
        assert first["rows"] == source["matches"][0]["inventory"]["rows"]
        control(app, "selectbox", "parent").set_value("caffeine").run(timeout=30)
        assert not app.exception
        assert render.call_args.args[0]["rows"] == source["matches"][1]["inventory"]["rows"]
        assert render.call_args.kwargs["filter_key_prefix"].startswith("impurity_search:")
        local.assert_called_once()


@pytest.mark.parametrize("changed", ["query", "query_type"])
def test_query_or_mode_edit_clears_both_result_layers_downloads_and_consent(inventories, changed, component):
    source = report(inventories)
    with patch.object(component, "search_impurity_evidence", return_value=source), \
         patch.object(component, "search_impurity_literature", return_value=literature()) as external:
        app = start()
        control(app, "text_input", "query").set_value("4-aminophenol").run(timeout=30)
        consent(app).check().run(timeout=30)
        control(app, "button", "submit").click().run(timeout=30)
        assert workspace(app)["literature"]["records"] and download_keys(app)
        if changed == "query":
            control(app, "text_input", "query").set_value("New confidential query").run(timeout=30)
        else:
            control(app, "selectbox", "query_type").set_value("smiles").run(timeout=30)
        assert not app.exception
        assert workspace(app)["report"] is None
        assert workspace(app)["literature"] is None
        assert workspace(app)["export"] is None
        assert not consent(app).value and not download_keys(app)
        external.assert_called_once()


def test_projects_keep_separate_query_controls_and_require_fresh_search_on_return(inventories, component):
    with patch.object(component, "search_impurity_evidence", return_value=report(inventories)):
        app = search(start())
        assert workspace(app)["report"]
        app.text_input(key="test_project").set_value("PROJECT-B").run(timeout=30)
        assert not app.exception
        assert control(app, "text_input", "query").value == ""
        assert workspace(app)["report"] is None and not download_keys(app)
        control(app, "text_input", "query").set_value("caffeine").run(timeout=30)
        app.text_input(key="test_project").set_value("PROJECT-A").run(timeout=30)
        assert not app.exception
        assert control(app, "text_input", "query").value == "4-aminophenol"
        assert workspace(app)["report"] is None and not download_keys(app)
        assert not consent(app).value
        app.text_input(key="test_project").set_value("PROJECT-B").run(timeout=30)
        assert control(app, "text_input", "query").value == "caffeine"


def test_language_switch_changes_labels_without_requery_or_source_changes(inventories, component):
    source = report(inventories)
    with patch.object(component, "search_impurity_evidence", return_value=source) as local:
        app = search(start())
        snapshot = deepcopy(workspace(app)["report"])
        app.radio(key="ui_language").set_value("en").run(timeout=30)
        assert not app.exception
        assert control(app, "text_input", "query").label == "Impurity search query"
        assert control(app, "text_input", "query").value == "4-aminophenol"
        assert control(app, "selectbox", "query_type").value == "text"
        assert workspace(app)["report"] == snapshot
        assert "Local catalogue search" in text(app)
        local.assert_called_once()


@pytest.mark.parametrize("status,expected", [
    ("empty", "검색어를 입력"), ("invalid_input", "입력 길이"),
    ("not_loaded", "불순물 부재·유전독성 음성"),
])
def test_empty_invalid_or_unloaded_results_never_claim_negative_genotoxicity(inventories, status, expected, component):
    source = report(inventories, status=status)
    with patch.object(component, "search_impurity_evidence", return_value=source):
        app = search(start())
    assert not app.exception
    assert expected in text(app)
    assert not any(str(item.key).startswith("impurity_row:") for item in app.selectbox)


def test_pubmed_requires_opt_in_and_explicit_search_and_stays_separate_from_inventory(inventories, component):
    source = report(inventories)
    original = deepcopy(source)
    bibliography = literature()
    with patch.object(component, "search_impurity_evidence", return_value=source), \
         patch.object(component, "search_impurity_literature", return_value=bibliography) as external:
        app = start()
        control(app, "text_input", "query").set_value("4-aminophenol").run(timeout=30)
        consent(app).check().run(timeout=30)
        external.assert_not_called()
        control(app, "button", "submit").click().run(timeout=30)
        assert not app.exception
        external.assert_called_once_with("4-aminophenol", allow_external=True, limit=5)
        assert workspace(app)["report"] == original and workspace(app)["export"] == original
        assert workspace(app)["literature"] == bibliography
        assert "미검토 서지 후보" in text(app)
        assert bibliography["records"][0]["title"] in text(app)
        assert "링크 자체는 이 앱이 조회·검토한 결과가 아닙니다" in text(app)
    assert source == original


def test_pubmed_failure_keeps_local_download_and_withdrawn_consent_clears_candidate_layer(inventories, component):
    source = report(inventories)
    with patch.object(component, "search_impurity_evidence", return_value=source), \
         patch.object(component, "search_impurity_literature", return_value=literature(status="error")):
        app = start()
        control(app, "text_input", "query").set_value("4-aminophenol").run(timeout=30)
        consent(app).check().run(timeout=30)
        control(app, "button", "submit").click().run(timeout=30)
        assert not app.exception and workspace(app)["report"] == source
        assert workspace(app)["export"] == source and download_keys(app)
        assert "PubMed 조회를 완료하지 못했습니다" in text(app)
        consent(app).uncheck().run(timeout=30)
        assert workspace(app)["literature"] is None and workspace(app)["report"] == source
        assert not any("literature_download" in key for key in download_keys(app))


def test_smiles_search_stays_local_and_does_not_apply_a_structure_to_sar(inventories, component):
    source = report(inventories, query=APAP, basis="parent", query_type="smiles")
    with patch.object(component, "search_impurity_evidence", return_value=source) as local, \
         patch.object(component, "search_impurity_literature") as external:
        app = search(start(smiles="CCO", compound_name_input="Original SAR name"), APAP, query_type="smiles")
        assert not app.exception
        assert consent(app).disabled and not consent(app).value
        assert app.session_state["smiles"] == "CCO"
        assert app.session_state["compound_name_input"] == "Original SAR name"
        local.assert_called_once_with(APAP, query_type="smiles")
        external.assert_not_called()


def test_long_local_query_is_preserved_while_pubmed_opt_in_is_disabled(inventories, component):
    query = "Synthetic private local designation " * 20
    source = report(inventories, query=query, status="not_loaded")
    with patch.object(component, "search_impurity_evidence", return_value=source) as local, \
         patch.object(component, "search_impurity_literature") as external:
        app = search(start(), query)
        assert not app.exception
        assert control(app, "text_input", "query").value == query
        assert consent(app).disabled and not consent(app).value
        local.assert_called_once_with(query, query_type="text")
        external.assert_not_called()


def test_main_app_can_search_impurity_evidence_before_any_sar_analysis():
    app_path = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Unexpected external request")) as network:
        app = AppTest.from_file(str(app_path)).run(timeout=45)
        assert not app.exception
        assert app.session_state["results"] is None
        app.segmented_control(key="analysis_view").set_value("불순물 검색").run(timeout=45)
        assert not app.exception
        search(app, "4-aminophenol")
        assert workspace(app)["report"]["status"] == "matches"
        assert app.session_state["results"] is None
        assert app.session_state["evidence_package"] is None
        assert network.call_count == 0
