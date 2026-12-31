"""Saved QSAR packets remain model reports, never original assay evidence."""
from copy import deepcopy
import json
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.nora_digest import build_nora_digest
from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from core.qsar import assess_mutagenicity, attach_statistical_result
from core import qsar_vega as vega

APAP="CC(=O)Nc1ccc(O)cc1"


def inputs(name="Acetaminophen", smiles=APAP):
    result=assess_mutagenicity(smiles,compound_name=name,daily_dose_mg=500)
    inventory=build_impurity_inventory(build_pharmacopoeial_review(name,smiles))
    return result,inventory


def saved_model(smiles=APAP,prediction="NON-Mutagenic",adi="0.95",experimental="-"):
    model=vega.default_result(smiles); canonical=model["input_binding"]["canonical_smiles"]
    packet={"model_key":"MUTA_KNN","model_version":"1.0.1","status_code":1,
        "submitted_smiles":canonical,"engine_smiles":canonical,
        "result_names":["Predicted Mutagen activity","Molecules used for prediction"],
        "results":[prediction,"4"],"experimental":experimental,"error":"","molecule_errors":[],
        "warnings":[],"adi":adi,"ad_names":["Similarity index"],"ad_indices":["0.9"],
        "assessment":"Synthetic saved engine packet for presentation verification only"}
    return vega._interpret(packet,model)


def completed(name="Acetaminophen",smiles=APAP,**model_args):
    result,inventory=inputs(name,smiles)
    result=attach_statistical_result(result,saved_model(smiles,**model_args))
    return result,inventory


def no_execution():
    return patch.multiple("core.qsar_vega",ensure_runtime=lambda **kwargs:pytest.fail("A digest must not prepare Java"),
                          run_vega=lambda *args,**kwargs:pytest.fail("A digest must not execute a model"))


def assert_originals(report,result,inventory):
    assert report["originals"]["assessment"]==result
    assert report["originals"]["inventory"]==inventory
    assert report["method"]["trained_model_used"] is False
    assert report["method"]["external_language_model_used"] is False


def test_default_not_performed_preserves_existing_display_and_study_counts_without_execution():
    result,inventory=inputs(); before=deepcopy((result,inventory)); old=deepcopy(result); old.pop("statistical_model",None)
    with no_execution(),patch("requests.sessions.Session.request",side_effect=AssertionError("No model/source requests")) as network:
        current=build_nora_digest("Acetaminophen",result,inventory)
        baseline=build_nora_digest("Acetaminophen",old,inventory)
    assert "model_reviews" not in current and not any(s["source_kind"]=="local_qsar_model" for s in current["sources"])
    assert current["counts"]==baseline["counts"]
    assert [p["text"] for p in current["summary_points"]]==[p["text"] for p in baseline["summary_points"]]
    assert [p["kind"] for p in current["review_queue"]]==[p["kind"] for p in baseline["review_queue"]]
    assert (result,inventory)==before and network.call_count==0
    assert_originals(current,result,inventory)


@pytest.mark.parametrize("prediction,normalized",[("Mutagenic","positive"),("NON-Mutagenic","negative")])
def test_current_packet_is_a_separate_model_source_without_changing_assays_or_class(prediction,normalized):
    result,inventory=completed(prediction=prediction,experimental="Mutagenic")
    before=deepcopy((result,inventory)); base,_=inputs()
    with no_execution(),patch("requests.sessions.Session.request",side_effect=AssertionError("No HTTP")) as network:
        report=build_nora_digest("Acetaminophen",result,inventory)
        baseline=build_nora_digest("Acetaminophen",base,inventory)
    assert report["counts"]==baseline["counts"] and report["counts"]["study_records"]==5
    assert [s["studies"] for s in report["substances"]]==[s["studies"] for s in baseline["substances"]]
    assert report["narrative"]==baseline["narrative"]
    model=report["model_reviews"][0]
    assert model["source_kind"]=="local_qsar_model" and model["usable_prediction"]==normalized
    assert model["is_assay_evidence"] is model["is_original_study"] is model["model_executed_by_digest"] is False
    assert model["ich_m7_class"] is model["overall_genotoxicity_conclusion"] is model["acceptable_intake"] is None
    source=next(s for s in report["sources"] if s["source_kind"]=="local_qsar_model")
    assert source["state"]=="model_reported" and source["record"]["is_assay_evidence"] is False
    assert any(g["kind"]=="local_qsar_expert_review" for g in report["review_queue"])
    assert not any(p["kind"]=="reported_study" for p in report["summary_points"])
    assert (result,inventory)==before and network.call_count==0
    assert_originals(report,result,inventory)


@pytest.mark.parametrize("adi",["0.8","0.5",None,"not-an-index"])
def test_report_outside_supported_domain_is_not_a_usable_negative_or_assay(adi):
    result,inventory=completed(adi=adi)
    report=build_nora_digest("Acetaminophen",result,inventory)
    model=report["model_reviews"][0]
    assert model["verification_status"]=="bound_report"
    assert model["reported_prediction"]=="NON-Mutagenic" and model["usable_prediction"] is None
    assert any(g["kind"]=="local_qsar_prediction_withheld" for g in report["review_queue"])
    assert report["counts"]["study_records"]==5


@pytest.mark.parametrize("damage",["foreign_graph","old_adapter","old_model","wrong_jar","missing_packet","changed_processed_graph","wrong_endpoint"])
def test_foreign_stale_or_changed_packets_are_withheld_and_preserved(damage):
    result,inventory=completed(); model=result["statistical_model"]
    if damage=="foreign_graph": result["statistical_model"]=saved_model("CCO",prediction="Mutagenic")
    if damage=="old_adapter": model["adapter_version"]="old"
    if damage=="old_model": model["model_version"]="0.1"
    if damage=="wrong_jar": model["provenance"]["jar_sha256"]="foreign"
    if damage=="missing_packet": model.pop("reported_engine_output")
    if damage=="changed_processed_graph": model["reported_engine_output"]["engine_smiles"]="CCO"
    if damage=="wrong_endpoint": model["reported_engine_output"]["result_names"][0]="Unrelated endpoint"
    before=deepcopy(result)
    with no_execution(),patch("requests.sessions.Session.request",side_effect=AssertionError("No HTTP")):
        report=build_nora_digest("Acetaminophen",result,inventory)
    reviewed=report["model_reviews"][0]
    assert reviewed["verification_status"]=="withheld"
    assert reviewed["reported_prediction"] is reviewed["usable_prediction"] is reviewed["verified_snapshot"] is None
    assert any(g["kind"]=="local_qsar_model_withheld" for g in report["review_queue"])
    assert next(s for s in report["sources"] if s["source_kind"]=="local_qsar_model")["state"]=="model_withheld"
    assert report["counts"]["study_records"]==5 and result==before
    assert_originals(report,result,inventory)


def test_outer_summary_tampering_is_replayed_without_rewriting_the_original():
    result,inventory=completed(prediction="Mutagenic")
    result["statistical_model"].update(prediction="negative",reported_prediction="NON-Mutagenic")
    before=deepcopy(result)
    report=build_nora_digest("Acetaminophen",result,inventory)
    model=report["model_reviews"][0]
    assert model["usable_prediction"]=="positive" and model["reported_prediction"]=="Mutagenic"
    assert model["stored_summary_recomputed"] is True
    assert any(g["kind"]=="local_qsar_summary_replayed" for g in report["review_queue"])
    assert result==before and report["originals"]["assessment"]==before


def test_ndma_model_positive_never_creates_an_assay_study_or_final_genotoxicity():
    result,inventory=completed("NDMA","CN(C)N=O",prediction="Mutagenic")
    report=build_nora_digest("NDMA",result,inventory)
    assert report["model_reviews"][0]["usable_prediction"]=="positive"
    assert report["counts"]["study_records"]==0 and all(row["studies"]==[] for row in report["substances"])
    assert report["model_reviews"][0]["ich_m7_class"] is None
    assert report["model_reviews"][0]["acceptable_intake"] is None
    assert result["nitrosamine_review"]["generic_ttc_withheld"] is True


def test_rule_match_and_model_negative_remain_separate_methods_for_expert_review():
    result,inventory=completed("Nitrobenzene","O=[N+]([O-])c1ccccc1")
    report=build_nora_digest("Nitrobenzene",result,inventory)
    assert result["expert_alerts"] and report["model_reviews"][0]["usable_prediction"]=="negative"
    gap=next(g for g in report["review_queue"] if g["kind"]=="local_qsar_rule_match_with_model_negative")
    assert len(gap["source_ids"])==2 and gap["is_assay_evidence"] is False
    assert report["model_reviews"][0]["overall_genotoxicity_conclusion"] is None


def test_unbound_parent_keeps_model_only_as_original_and_review_gap():
    result,inventory=completed(); result["screening_inventory"]["rules"][0]["matched_atoms"]=[[999]]
    before=deepcopy(result); report=build_nora_digest("Acetaminophen",result,inventory)
    assert report["context"]["status"]=="unavailable"
    assert not report.get("model_reviews")
    assert any(g["kind"]=="local_qsar_parent_context_unconfirmed" for g in report["review_queue"])
    assert report["originals"]["assessment"]==before


@pytest.mark.parametrize("locale",["ko","en"])
def test_bilingual_model_pane_uses_a_labeled_index_without_an_assay_outcome_badge(locale):
    result,inventory=completed(prediction="Mutagenic")
    report=build_nora_digest("Acetaminophen",result,inventory)
    app=AppTest.from_string("""
import streamlit as st
from presentation.nora_digest import _render_model_reviews, _render_ledger
_render_model_reviews(st.session_state['report'])
_render_ledger(st.session_state['report'])
""")
    app.session_state["report"]=deepcopy(report); app.session_state["ui_language"]=locale
    with no_execution(),patch("requests.sessions.Session.request",side_effect=AssertionError("No HTTP")):
        app.run(timeout=40)
    assert not app.exception and app.session_state["report"]==report
    assert any(('모델 예측상 양성' if locale=='ko' else 'Model-predicted positive')==x.value for x in app.markdown)
    assert any('ADI' in m.label and m.value=='0.950' for m in app.metric)
    assert any('Mutagenic' in x.value and ('엔진 보고값' if locale=='ko' else 'Engine-reported value') in x.value for x in app.caption)
    markup='\n'.join(x.proto.body for x in app.get('html'))
    assert 'data-outcome="positive"' not in markup and 'data-outcome="negative"' not in markup
    assert not app.success and not app.get('progress')
    assert json.loads(json.dumps(report,allow_nan=False))==report
