"""Full-app workflow fixtures; user attestations are not biological evidence."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def assessed():
    app=AppTest.from_file(APP).run(timeout=45)
    app.text_input(key="compound_name_input").set_value("NDMA")
    app.text_area(key="smiles").set_value("CN(C)N=O")
    app.button(key="sar_run_assessment").click().run(timeout=45)
    assert not app.exception
    return app


def key_for(elements, suffix):
    return next(x.key for x in elements if str(x.key).startswith("intake-form:") and str(x.key).endswith(suffix))


def test_default_app_identifies_reference_without_class_adoption_or_generic_ttc():
    with patch("requests.sessions.Session.request",side_effect=AssertionError("No automatic external lookup")):
        app=assessed()
    package=app.session_state["evidence_export"];r=package["intake_classification_review"]
    assert r["intake"]["reference"]["ai_ng_day"]==96
    assert r["classification"]["candidate_class"] is None and r["classification"]["final_class"] is None
    assert package["assessment"]["ttc_info"]["limit_ug_day"] is None
    assert package["assessment"]["statistical_model"]["run_status"]=="not_performed"
    assert any(t.label=="허용섭취량·ICH M7" for t in app.tabs)


def test_apply_scenario_updates_graphics_worker_json_and_txt_consistently():
    app=assessed();parent=deepcopy(app.session_state["results"])
    app.number_input(key=key_for(app.number_input,":ppm")).set_value(9.6)
    for suffix in (":scope",":single"): app.checkbox(key=key_for(app.checkbox,suffix)).set_value(True)
    with patch("streamlit.download_button",wraps=st.download_button) as downloads:
        app.button(key="intake_review_apply").click().run(timeout=45)
    assert not app.exception
    payloads={c.args[2]:c.args[1] for c in downloads.call_args_list if len(c.args)>2}
    p=json.loads(payloads["toxiguard-evidence.json"]);r=p["intake_classification_review"]
    assert r["intake"]["exposure_ng_day"]==96 and r["intake"]["ratio"]==1
    assert r==p["worker_report"]["intake_classification_review"]
    assert p["narrative"]==payloads["toxiguard-review.txt"]
    assert "reference ratio=1" in p["narrative"]
    assert p["assessment"]==parent


def test_synthetic_reviewed_positive_records_create_a_conditional_candidate_only():
    app=assessed()
    for endpoint in ("bacterial","carcinogenicity"):
        app.selectbox(key=key_for(app.selectbox,":"+endpoint+":result")).set_value("positive")
        app.text_input(key=key_for(app.text_input,":"+endpoint+":url")).set_value("https://example.org/synthetic-"+endpoint)
        app.checkbox(key=key_for(app.checkbox,":"+endpoint+":adequacy")).set_value(True)
    app.text_input(key=key_for(app.text_input,":reviewer")).set_value("Synthetic test reviewer")
    app.checkbox(key=key_for(app.checkbox,":confirmed")).set_value(True)
    app.button(key="intake_review_apply").click().run(timeout=45)
    assert not app.exception
    p=app.session_state["evidence_export"];r=p["intake_classification_review"]
    assert r["classification"]["candidate_class"]==1 and r["classification"]["final_class"] is None
    assert r["intake"]["adopted_ai_ng_day"] is None
    assert p["assessment"]["class"]=="Not assigned (expert review required)"
    assert not any(e.get("source_tier")=="experimental" for e in p["assessment"]["evidence_objects"])


@pytest.mark.parametrize("stale",[False,True])
def test_saved_review_is_replayed_before_display_worker_and_export(stale):
    app=assessed();p=deepcopy(app.session_state["evidence_package"])
    original=deepcopy(p["intake_classification_review"])
    p["intake_classification_review"]["intake"]["reference"]["ai_ng_day"]=999999
    p["intake_classification_review"]["classification"]["candidate_class"]=5
    if stale:p["intake_classification_review"]["version"]="old"
    app.session_state["evidence_package"]=p;app.run(timeout=45)
    assert not app.exception
    export=app.session_state["evidence_export"];r=export["intake_classification_review"]
    assert r["classification"]["candidate_class"] is None
    assert r["intake"]["reference"] is None if stale else r["intake"]["reference"]["ai_ng_day"]==96
    assert r==export["worker_report"]["intake_classification_review"]
    assert export["stored_intake_classification_review"]["intake"]["reference"]["ai_ng_day"]==999999
    app.run(timeout=45)
    assert not app.exception
    assert app.session_state["evidence_export"]["intake_classification_review"]["status"]==("withheld" if stale else "current")


def test_changed_inputs_disable_review_application_and_keep_existing_snapshot():
    app=assessed();before=deepcopy(app.session_state["evidence_package"]["intake_classification_review"])
    app.text_input(key="compound_name_input").set_value("Other label").run(timeout=45)
    assert not app.exception and app.button(key="intake_review_apply").disabled
    assert app.session_state["evidence_package"]["intake_classification_review"]==before


@pytest.mark.parametrize("switch_back",[False,True])
def test_english_form_options_survive_reruns_and_language_switch(switch_back):
    app=assessed();original=deepcopy(app.session_state["evidence_package"]["intake_classification_review"])
    app.radio(key="ui_language").set_value("en").run(timeout=45)
    assert not app.exception
    app.selectbox(key=key_for(app.selectbox,":bacterial:result")).set_value("not_reviewed").run(timeout=45)
    assert not app.exception and app.session_state["evidence_package"]["intake_classification_review"]==original
    if switch_back:
        app.radio(key="ui_language").set_value("ko").run(timeout=45);app.run(timeout=45)
        assert not app.exception and app.session_state["evidence_package"]["intake_classification_review"]==original
