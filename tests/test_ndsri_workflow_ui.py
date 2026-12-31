"""Official-reference selection workflow; not biological model validation."""
from copy import deepcopy
from pathlib import Path
import re
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from core.ndsri_catalogue import search_ndsri_catalogue

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def reference():
    rows=search_ndsri_catalogue(limit=50)["items"]
    return next(r for r in rows if r["selection_allowed"] and re.fullmatch(r"\d{2,7}-\d{2}-\d",r["cas"]))


def browse():
    row=reference();app=AppTest.from_file(APP).run(timeout=45)
    assert not app.exception
    app.text_input(key="ndsri_catalogue_query").set_value(row["cas"])
    app.selectbox(key="ndsri_catalogue_jurisdiction").set_value(row["jurisdiction"]).run(timeout=45)
    assert not app.exception
    return app,row


def test_browsing_official_ndsris_does_not_run_analysis_or_transmit_a_structure():
    with patch("requests.sessions.Session.request",side_effect=AssertionError("Local catalogue browsing")):
        app,row=browse()
    assert app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
    assert app.button(key="ndsri_catalogue_apply").disabled is False
    assert any(row["name"] in frame.value.to_numpy().flatten().tolist() for frame in app.dataframe)


def test_explicit_ndsri_selection_retains_source_graph_and_selected_authority():
    app,row=browse()
    app.button(key="ndsri_catalogue_apply").click().run(timeout=60)
    assert not app.exception
    p=app.session_state["evidence_export"];a=p["assessment"];review=p["intake_classification_review"]
    assert a["canonical_smiles"]==row["canonical_smiles"]
    assert p["structure_origin"]["candidate"]["source_kind"]=="regulatory_catalogue"
    assert p["structure_origin"]["candidate"]["provenance"]["record_id"]==row["id"]
    assert p["structure_origin"]["identity_verified"] is False
    assert review["intake"]["jurisdiction"]==row["jurisdiction"]
    assert review["intake"]["reference"]["ai_ng_day"]==row["ai_ng_day"]
    assert review["intake"]["reference"]["id"]==row["id"]
    assert a["ttc_info"]["limit_ug_day"] is None
    assert a["class"]=="Not assigned (expert review required)"
    assert a["statistical_model"]["run_status"]=="not_performed"


def test_language_switch_and_more_browsing_preserve_the_selected_ndsri_review():
    app,row=browse();app.button(key="ndsri_catalogue_apply").click().run(timeout=60)
    before=deepcopy(app.session_state["evidence_package"])
    app.radio(key="ui_language").set_value("en").run(timeout=45)
    app.run(timeout=45)
    assert not app.exception
    assert app.session_state["evidence_package"]==before
    app.radio(key="ui_language").set_value("ko").run(timeout=45)
    assert not app.exception
    assert app.session_state["evidence_package"]==before


def test_failed_source_recheck_cannot_apply_a_different_or_stale_reference():
    app,row=browse()
    with patch("core.ndsri_catalogue.candidate_from_catalogue_record",return_value=None):
        app.button(key="ndsri_catalogue_apply").click().run(timeout=45)
    assert not app.exception and app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
