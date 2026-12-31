"""Simulated engine plumbing, not biological predictive-performance data."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest
from core import qsar_vega as vega

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def _assess(smiles="CN(C)N=O"):
    app = AppTest.from_file(APP).run(timeout=45)
    app.text_input(key="compound_name_input").set_value("NDMA technical fixture")
    app.text_area(key="smiles").set_value(smiles)
    app.button(key="sar_run_assessment").click().run(timeout=45)
    assert not app.exception
    return app


def _simulated_result(smiles, prediction="Non-Mutagenic"):
    result = vega.default_result(smiles)
    packet = {"model_key":vega.MODEL_ID,"model_version":vega.MODEL_VERSION,
              "submitted_smiles":result["input_binding"]["canonical_smiles"],
              "engine_smiles":result["input_binding"]["canonical_smiles"],
              "status_code":1,"error":None,"molecule_errors":[],
              "result_names":["Predicted Mutagen activity","Molecules used for prediction"],
              "results":[prediction,"4"],"adi":0.95,"experimental":"-"}
    return vega._interpret(packet,result)


def test_structural_screen_does_not_automatically_run_or_download_the_model():
    with patch("core.qsar_vega.run_vega",side_effect=AssertionError("Explicit action required")), patch("requests.sessions.Session.request",side_effect=AssertionError("No automatic network")):
        app = _assess()
    result=app.session_state["results"]
    assert result["statistical_model"]["run_status"]=="not_performed"
    assert result["nitrosamine_review"]["generic_ttc_withheld"]
    assert app.button(key="sar_run_qsar_model").disabled is False


def test_unsupported_input_keeps_the_specific_state_without_preparing_java():
    app=_assess("CCO.Cl")
    with patch("core.qsar_vega.ensure_runtime",side_effect=AssertionError("Unsupported input must not prepare Java")):
        app.button(key="sar_run_qsar_model").click().run(timeout=45)
    assert not app.exception
    model=app.session_state["evidence_export"]["assessment"]["statistical_model"]
    assert model["run_status"]=="unsupported_input"
    assert model["prediction"]=="undetermined" and model["error_code"]=="outside_input_policy"


def test_model_action_updates_exports_without_restoring_ndma_ttc_or_assigning_class():
    app=_assess(); original=deepcopy(app.session_state["evidence_package"])
    app.session_state["ntr_docs"]=["Independent workspace sentinel"]
    with patch("core.qsar_vega.run_vega",side_effect=lambda smiles,**kw:_simulated_result(smiles)) as runner, patch("streamlit.download_button",wraps=st.download_button) as downloads:
        app.button(key="sar_run_qsar_model").click().run(timeout=45)
    assert not app.exception
    assert runner.call_count==1 and runner.call_args.kwargs=={"allow_download":True}
    result=app.session_state["results"]
    assert result["statistical_model"]["run_status"]=="completed"
    assert result["statistical_model"]["prediction"]=="negative"
    assert result["class"]=="Not assigned (expert review required)"
    assert result["ttc_info"]["limit_ug_day"] is None
    assert result["screening_inventory"]==original["assessment"]["screening_inventory"]
    assert app.session_state["evidence_package"]["pharmacopoeial_review"]==original["pharmacopoeial_review"]
    assert app.session_state["ntr_docs"]==["Independent workspace sentinel"]
    payloads={c.args[2]:c.args[1] for c in downloads.call_args_list if len(c.args)>2}
    exported=json.loads(payloads["toxiguard-evidence.json"])
    assert exported["assessment"]["statistical_model"]==result["statistical_model"]
    assert payloads["toxiguard-review.txt"]==exported["narrative"]
    assert "Withheld for high-potency cohort review" in exported["narrative"]
    assert not result["statistical_model"]["independent_complementarity_established"]


def test_changed_inputs_disable_the_model_without_relabelling_the_analysis():
    app=_assess(); original=deepcopy(app.session_state["results"])
    app.text_input(key="compound_name_input").set_value("Different display label").run(timeout=45)
    assert not app.exception and app.button(key="sar_run_qsar_model").disabled
    assert app.session_state["results"]==original


def test_foreign_model_packet_is_withheld_and_never_exported_as_an_assay():
    app=_assess()
    with patch("core.qsar_vega.run_vega",return_value=_simulated_result("CCO","Mutagenic")):
        app.button(key="sar_run_qsar_model").click().run(timeout=45)
    assert not app.exception
    result=app.session_state["results"]
    assert result["statistical_model"]["run_status"]=="failed"
    assert result["statistical_model"]["prediction"]=="undetermined"
    assert all(e["evidence_type"]!="local QSAR model prediction" for e in result["evidence_objects"])


@pytest.mark.parametrize("field,value,expected", [("adi",0.2,"completed"),("model_key","FOREIGN","failed")])
def test_saved_packet_changes_are_rechecked_before_graphics_and_exports(field,value,expected):
    app=_assess()
    with patch("core.qsar_vega.run_vega",side_effect=lambda smiles,**kw:_simulated_result(smiles)):
        app.button(key="sar_run_qsar_model").click().run(timeout=45)
    result=deepcopy(app.session_state["results"])
    result["statistical_model"]["reported_engine_output"][field]=value
    package=deepcopy(app.session_state["evidence_package"]);package["assessment"]=deepcopy(result)
    app.session_state["results"],app.session_state["evidence_package"]=result,package
    with patch("core.qsar_vega.run_vega",side_effect=AssertionError("Replay must not execute Java")):
        app.run(timeout=45)
    assert not app.exception
    export=app.session_state["evidence_export"]
    model=export["assessment"]["statistical_model"]
    assert model["run_status"]==expected and model["prediction"]=="undetermined"
    assert model==app.session_state["results"]["statistical_model"]
    assert export["assessment"]["class"]=="Not assigned (expert review required)"
    assert export["assessment"]["ttc_info"]["limit_ug_day"] is None
    assert "0.950" not in [m.value for m in app.metric if m.label=="ADI"]
    history=deepcopy(export.get("previous_statistical_model_snapshots",[]))
    app.run(timeout=45)
    assert not app.exception
    assert app.session_state["evidence_export"].get("previous_statistical_model_snapshots",[])==history
