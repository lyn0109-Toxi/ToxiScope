"""Actual graph locations and method boundaries stay distinct in graphics."""
from copy import deepcopy
import base64
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.qsar import assess_mutagenicity, attach_statistical_result
from core import qsar_vega as vega
from presentation.genotox_dashboard import (
    ASSET_PATH, build_genotox_dashboard, category_chart,
    dashboard_asset_uri, dashboard_overview_html,
)


def _result(smiles="Nc1ccccc1"):
    return assess_mutagenicity(smiles)


NITROBENZENE = "O=[N+]([O-])c1ccccc1"


def _model(result, **overrides):
    """Replay a saved actual VEGA nitrobenzene packet, not a scientific validation."""
    assert result["canonical_smiles"] == NITROBENZENE
    # Recorded by the local engine in vega-actual-model-probes.json. Bundled
    # EXPERIMENTAL text remains model metadata, never original assay evidence.
    packet={"model_key":"MUTA_KNN","model_name":"Mutagenicity (Ames test) model (KNN-Read-Across)",
        "model_version":"1.0.1","status_code":1,"assessment":"NON-Mutagenic (EXPERIMENTAL value)",
        "submitted_smiles":NITROBENZENE,"engine_smiles":NITROBENZENE,
        "result_names":["Predicted Mutagen activity","Molecules used for prediction"],
        "results":["NON-Mutagenic","1"],"experimental":"NON-Mutagenic","error":"","adi":"1",
        "ad_names":["Similarity index","Accuracy index","Concordance index","ACF index"],
        "ad_indices":["1","1","1","1"],"warnings":[],"molecule_errors":[],"elapsed_seconds":3.501200875}
    data=vega._interpret(packet,vega.default_result(NITROBENZENE))
    data.update(overrides)
    return data


def _nitroso(result):
    structure=result["structure_audit"]
    # NDMA's canonical graph has methyl carbons 0/2, amine N1, nitroso N3/O4.
    assert structure["canonical_smiles"]=="CN(C)N=O"
    return {"schema":"synthetic-nitroso-view.v1","version":"test.v1",
            "input_binding":{key:structure[key] for key in ("canonical_smiles","graph_fingerprint")},
            "status":"n_nitroso_identified","n_nitroso_sites":[{
                "nitroso_n_index":3,"amine_n_index":1,"oxygen_index":4,"context":"nitrosamine_like",
                "alpha_carbons":[{"atom_index":0,"hydrogen_count":3,"is_aromatic":False,"is_sp3":True},
                                 {"atom_index":2,"hydrogen_count":3,"is_aromatic":False,"is_sp3":True}],
                "alpha_hydrogen_counts":[3,3]}],"precursor_sites":[],"generic_ttc_withheld":True,
            "automated_cpca_performed":False,"acceptable_intake":None,"source_urls":[],"limitations":[]}


def _app(result, *, locale="ko", motion=True):
    app=AppTest.from_string("""
import streamlit as st
from presentation.genotox_dashboard import render_genotox_dashboard
st.session_state['display_view']=render_genotox_dashboard(st.session_state['fixture'])
""")
    app.session_state["fixture"]=deepcopy(result)
    app.session_state["ui_language"]=locale
    app.session_state["ui_motion_enabled"]=motion
    app.run(timeout=40)
    assert not app.exception
    return app


def _html(app):
    return "\n".join(item.proto.body for item in app.get("html"))


def test_actual_rule_counts_and_graph_locations_are_not_scientific_outcomes():
    result=_result()
    before=deepcopy(result)
    view=build_genotox_dashboard(result)
    completed=[r for r in result["screening_inventory"]["rules"] if r["execution_status"]=="completed"]
    matched=[r for r in completed if r["match_count"]>0]
    assert view["total_rules"]==len(result["screening_inventory"]["rules"])
    assert view["completed_rules"]==len(completed)
    assert view["matched_rules"]==len(matched)
    assert view["recorded_matches"]==sum(r["match_count"] for r in matched)
    assert {r["rule_id"]:r["matched_atoms"] for r in view["matched_rows"]}=={r["rule_id"]:r["matched_atoms"] for r in matched}
    assert view["overall_genotoxicity_conclusion"] is None and view["ich_m7_class_assigned"] is False
    assert result==before
    view["matched_rows"][0]["matched_atoms"][0][0]=999
    assert result==before


@pytest.mark.parametrize("value",[None,{},[],"missing",{"status":"error"}])
def test_missing_execution_is_unknown_not_zero_or_a_chart(value):
    view=build_genotox_dashboard(value)
    assert view["availability"]=="unavailable"
    assert view["matched_rules"] is view["total_rules"] is None
    assert view["rows"]==[] and category_chart(view) is None
    assert view["statistical_model"]["prediction_displayed"] is False


def test_tampered_atom_mapping_withholds_counts_and_all_location_overlays():
    result=_result()
    row=next(r for r in result["screening_inventory"]["rules"] if r["match_count"])
    row["matched_atoms"][0][0]=999
    view=build_genotox_dashboard(result)
    assert view["availability"]=="unavailable" and view["matched_rows"]==[]
    assert category_chart(view) is None


def test_partial_rule_remains_withheld_not_no_match():
    result=_result()
    row=next(r for r in result["screening_inventory"]["rules"] if r["match_count"]==0)
    row.update(execution_status="failed",match_count=None,matched_atoms=None,error="Synthetic execution failure")
    result["screening_inventory"]["executed_rule_count"]-=1
    result["screening_inventory"]["execution_status"]="partial"
    view=build_genotox_dashboard(result)
    displayed=next(r for r in view["rows"] if r["rule_id"]==row["rule_id"])
    assert displayed["match_count"] is None and displayed["matched_atoms"] is None
    assert sum(g["withheld_rules"] for g in view["categories"])==1
    assert sum(g["total_rules"] for g in view["categories"])==view["total_rules"]


def test_categories_use_only_recorded_metadata_not_a_live_catalogue():
    result=_result()
    for row in result["screening_inventory"]["rules"]:
        row.pop("category_id",None); row.pop("category_label",None)
    view=build_genotox_dashboard(result,"en")
    assert {row["category_id"] for row in view["categories"]}=={"not_recorded"}
    assert view["categories"][0]["category_label"]=="Category not recorded"
    result["screening_inventory"]["rules"][0].update(category_id="snapshot",category_label={"ko":"저장된 범주","en":"Stored category"})
    assert any(r["category_label"]=="Stored category" for r in build_genotox_dashboard(result,"en")["categories"])


def test_chart_encodes_actual_integer_rule_counts_without_probability():
    view=build_genotox_dashboard(_result(),"en")
    spec=category_chart(view).to_dict()
    records=next(iter(spec["datasets"].values()))
    assert sum(row["count"] for row in records)==view["total_rules"]
    assert all(type(row["count"]) is int and row["count"]>0 for row in records)
    assert spec["encoding"]["x"]["title"]=="Number of rules"
    assert "probability" not in json.dumps(spec).lower()


def test_model_result_needs_endpoint_version_provenance_and_exact_graph_binding():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    view=build_genotox_dashboard(result,"en")["statistical_model"]
    assert view["prediction_displayed"] is True and view["prediction_raw"]=="negative"
    assert view["method_kind"]=="knn_read_across_statistical"
    assert not {"probability","confidence"}.intersection(view)
    for key in ("model_version","endpoint","provenance","input_binding"):
        damaged=deepcopy(result); damaged["statistical_model"].pop(key)
        displayed=build_genotox_dashboard(damaged,"en")["statistical_model"]
        assert displayed["prediction_displayed"] is False and displayed["prediction_raw"] is None
    result["statistical_model"]["input_binding"]["graph_fingerprint"]="foreign"
    assert build_genotox_dashboard(result)["statistical_model"]["prediction_displayed"] is False


def test_out_of_domain_prediction_is_withheld_from_the_primary_result_badge():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    result["statistical_model"]["reported_engine_output"]["adi"]="0.5"
    view=build_genotox_dashboard(result,"en")["statistical_model"]
    assert view["prediction_displayed"] is False
    assert view["prediction_raw"]=="undetermined" and view["reported_prediction"]=="NON-Mutagenic"
    assert view["display_status"]=="Domain support unconfirmed · prediction interpretation withheld"


def test_rule_match_and_model_negative_are_a_review_difference_not_an_average_verdict():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    view=build_genotox_dashboard(result,"en")
    assert view["method_relation"]=="rule_match_with_model_negative"
    assert view["overall_genotoxicity_conclusion"] is None
    result["statistical_model"]["reported_engine_output"]["adi"]="0.5"
    assert build_genotox_dashboard(result)["method_relation"]=="no_overall_conclusion"


def test_vega_returned_graph_failure_is_withheld_even_when_outer_verification_claims_true():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    result["statistical_model"]["reported_engine_output"]["engine_smiles"]="CCO"
    assert build_genotox_dashboard(result)["statistical_model"]["prediction_displayed"] is False


def test_vega_in_domain_claim_with_a_low_index_is_not_promoted():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    result["statistical_model"]["reported_engine_output"]["adi"]="0.5"
    assert build_genotox_dashboard(result)["statistical_model"]["prediction_displayed"] is False


@pytest.mark.parametrize("status,adi",[("outside","0.5"),("potentially_outside","0.8"),("not_available",None)])
def test_vega_applicability_states_do_not_promote_a_raw_call_to_a_usable_prediction(status,adi):
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    result["statistical_model"]["reported_engine_output"]["adi"]=adi
    view=build_genotox_dashboard(result,"en")["statistical_model"]
    assert view["prediction_displayed"] is False and view["reported_prediction"]=="NON-Mutagenic"
    assert view["applicability_status"]==status
    assert view["applicability_adi"]==(float(adi) if adi is not None else None)


@pytest.mark.parametrize("value",[-.1,1.1,float('nan'),float('inf'),True,"not-an-index"])
def test_malformed_adi_does_not_become_a_valid_index_or_probability(value):
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    result["statistical_model"]["reported_engine_output"]["adi"]=value
    assert build_genotox_dashboard(result)["statistical_model"]["applicability_adi"] is None


@pytest.mark.parametrize("value",[1,0,0.9,True,{"score":0.99},"Uninterpreted provider prose"])
def test_numeric_scores_and_unmapped_labels_are_not_positive_or_negative(value):
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    result["statistical_model"]["reported_engine_output"]["results"][0]=value
    assert build_genotox_dashboard(result)["statistical_model"]["prediction_displayed"] is False


def test_compound_specific_intake_flag_requires_a_real_matching_rule():
    result=_result()
    for row in result["screening_inventory"]["rules"]:
        row["requires_compound_specific_intake_review"]=row["match_count"]==0
    assert build_genotox_dashboard(result)["intake_review_required"] is False
    next(row for row in result["screening_inventory"]["rules"] if row["match_count"])["requires_compound_specific_intake_review"]=True
    assert build_genotox_dashboard(result)["intake_review_required"] is True


def test_nitroso_alpha_hydrogens_are_rechecked_on_the_same_canonical_graph():
    result=_result("CN(C)N=O"); result["nitrosamine_review"]=_nitroso(result)
    before=deepcopy(result)
    view=build_genotox_dashboard(result)
    assert view["nitrosamine_review"]["n_nitroso_sites"][0]["alpha_hydrogen_counts"]==[3,3]
    assert result==before
    wrong=deepcopy(result); wrong["nitrosamine_review"]["n_nitroso_sites"][0]["alpha_carbons"][0]["hydrogen_count"]=2
    wrong["nitrosamine_review"]["n_nitroso_sites"][0]["alpha_hydrogen_counts"]=[2,3]
    assert build_genotox_dashboard(wrong)["nitrosamine_review"] is None
    missing=deepcopy(result); missing["nitrosamine_review"]["n_nitroso_sites"][0]["alpha_carbons"].pop()
    missing["nitrosamine_review"]["n_nitroso_sites"][0]["alpha_hydrogen_counts"]=[3]
    assert build_genotox_dashboard(missing)["nitrosamine_review"] is None


@pytest.mark.parametrize("damage",["foreign_graph","cpca_claim","intake_claim","invalid_status","wrong_nitrogen"])
def test_stale_or_unsupported_nitroso_records_are_not_displayed(damage):
    result=_result("CN(C)N=O"); record=_nitroso(result); result["nitrosamine_review"]=record
    if damage=="foreign_graph": record["input_binding"]["graph_fingerprint"]="foreign"
    if damage=="cpca_claim": record["automated_cpca_performed"]=True
    if damage=="intake_claim": record["acceptable_intake"]=100
    if damage=="invalid_status": record["status"]="safe"
    if damage=="wrong_nitrogen": record["n_nitroso_sites"][0]["amine_n_index"]=0
    assert build_genotox_dashboard(result)["nitrosamine_review"] is None


def test_precursor_context_never_becomes_a_structural_alert_or_positive_verdict():
    result=_result("CNC")
    structure=result["structure_audit"]
    result["nitrosamine_review"]={"schema":"synthetic-nitroso-view.v1","version":"test.v1",
        "input_binding":{k:structure[k] for k in ("canonical_smiles","graph_fingerprint")},
        "status":"precursor_context_only","n_nitroso_sites":[],"precursor_sites":[{"context_kind":"secondary_amine","matched_atoms":[1]}],
        "generic_ttc_withheld":False,"automated_cpca_performed":False,"acceptable_intake":None}
    view=build_genotox_dashboard(result)
    assert view["nitrosamine_review"]["status"]=="precursor_context_only"
    assert view["overall_genotoxicity_conclusion"] is None
    assert view["intake_review_required"] is False


def test_png_is_the_unmodified_generated_transparent_static_asset():
    manifest=json.loads(ASSET_PATH.with_suffix('.json').read_text())
    data=ASSET_PATH.read_bytes()
    assert hashlib.sha256(data).hexdigest()==manifest["sha256"]
    assert manifest["sha256"]==manifest["original_sha256"]
    assert data==base64.b64decode(dashboard_asset_uri().split(',',1)[1])
    from PIL import Image
    with Image.open(ASSET_PATH) as im:
        assert im.mode=="RGBA" and im.getextrema()[-1][0]==0 and not getattr(im,"is_animated",False)


def test_decorative_motion_never_animates_data_or_uses_result_as_an_image():
    view=build_genotox_dashboard(_result())
    enabled=dashboard_overview_html(view,enabled=True,asset_uri=dashboard_asset_uri())
    disabled=dashboard_overview_html(view,enabled=False,asset_uri=dashboard_asset_uri())
    assert 'data-motion-enabled="true"' in enabled and 'data-motion-enabled="false"' in disabled
    assert 'prefers-reduced-motion:reduce' in enabled and 'animation:none!important' in disabled
    assert 'data-decorative="true"' in enabled and 'alt="" aria-hidden="true"' in enabled
    assert 'infinite' not in enabled
    assert 'probability' not in enabled or 'do not indicate risk, toxicity severity or probability' in enabled


@pytest.mark.parametrize("locale",["ko","en"])
def test_bilingual_view_renders_checked_atoms_and_separate_model_without_editing_analysis(locale):
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result,confidence=.98,probability=.99)
    before=deepcopy(result)
    app=_app(result,locale=locale,motion=False)
    assert app.session_state["fixture"]==before
    assert app.session_state["display_view"]["overall_genotoxicity_conclusion"] is None
    markup=_html(app)
    assert 'data-motion-enabled="false"' in markup
    assert 'Isomeric SMILES: '+result["canonical_smiles"] in markup
    assert 'Atom index labels are shown' in markup
    displayed_text='\n'.join(item.value for group in (app.markdown,app.caption) for item in group)
    assert '0.98' not in displayed_text and '0.99' not in displayed_text
    expected='모델 보고 예측 · 음성' if locale=='ko' else 'Model-reported prediction · negative'
    assert any(item.value==expected for item in app.markdown)
    assert any(('구조 경고는 일치하지만' if locale=='ko' else 'A structural rule matched while') in item.value for item in app.warning)
    assert not app.success


def test_nitroso_ui_uses_actual_alpha_h_numbers_without_an_intake_or_potency_score():
    result=_result("CN(C)N=O"); result["nitrosamine_review"]=_nitroso(result)
    app=_app(result,locale="en")
    hydrogens=[item for item in app.metric if 'alpha-carbon' in item.label]
    assert len(hydrogens)==2 and [item.value for item in hydrogens]==['3','3']
    assert any('Automated CPCA classification, potency scores and acceptable-intake calculation are not performed' in item.value for item in app.caption)


@pytest.mark.parametrize("smiles",["CN(C)N=O","C[N+](C)=N[O-]","CNC","CN=[N+]([O-])C"])
def test_real_nitrosamine_backend_snapshot_is_accepted_without_rewriting_it(smiles):
    from core.nitrosamine import review_nitrosamine_context
    result=_result(smiles); result["nitrosamine_review"]=review_nitrosamine_context(smiles)
    before=deepcopy(result)
    view=build_genotox_dashboard(result)
    if result["structure_audit"]["status"]=="passed":
        assert view["nitrosamine_review"]==before["nitrosamine_review"]
    assert result==before


def test_adi_is_a_labeled_source_index_without_a_percentage_or_probability_bar():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result)
    app=_app(result,locale="en")
    adi=[item for item in app.metric if 'ADI' in item.label]
    assert len(adi)==1 and adi[0].value=='1.000'
    assert any('not a toxicity probability or safety percentage' in item.value for item in app.caption)
    assert any('Model neighbors used: 1' in item.value for item in app.caption)
    assert not app.get('progress')


def test_dashboard_replays_changed_raw_adi_and_preserves_the_saved_typed_snapshot():
    result=_result(NITROBENZENE)
    result=attach_statistical_result(result,_model(result))
    assert result["statistical_model"]["prediction"]=="negative"
    result["statistical_model"]["reported_engine_output"]["adi"]="0.2"
    original=deepcopy(result)
    with patch('core.qsar_vega.run_vega',side_effect=AssertionError('No model execution')), \
         patch('core.qsar_vega.ensure_runtime',side_effect=AssertionError('No Java preparation')), \
         patch('requests.sessions.Session.request',side_effect=AssertionError('No network')), \
         patch('subprocess.Popen',side_effect=AssertionError('No Java process')):
        view=build_genotox_dashboard(result,"en")
    model=view["statistical_model"]
    assert model["run_status"]=="completed" and model["applicability_adi"]==0.2
    assert model["applicability_status"]=="outside" and model["prediction_raw"]=="undetermined"
    assert model["reported_prediction"]=="NON-Mutagenic" and model["prediction_displayed"] is False
    assert view["method_relation"]=="no_overall_conclusion"
    assert result==original and result["statistical_model"]["applicability"]["adi"]==1.0


@pytest.mark.parametrize("damage",["raw_foreign_model","old_adapter","old_model","missing_packet","processed_graph_changed","unsupported_schema","missing_schema"])
def test_foreign_stale_and_unsupported_model_reports_never_become_usable_predictions(damage):
    result=_result(NITROBENZENE); result=attach_statistical_result(result,_model(result))
    model=result["statistical_model"]
    if damage=="raw_foreign_model": model["reported_engine_output"]["model_key"]="FOREIGN_MODEL"
    if damage=="old_adapter": model["adapter_version"]="old-adapter"
    if damage=="old_model": model["model_version"]="old-model"
    if damage=="missing_packet": model.pop("reported_engine_output")
    if damage=="processed_graph_changed": model["reported_engine_output"]["engine_smiles"]="CCO"
    if damage=="unsupported_schema": model["schema"]="foreign-model.v1"
    if damage=="missing_schema": model.pop("schema")
    original=deepcopy(result)
    displayed=build_genotox_dashboard(result)["statistical_model"]
    assert displayed["run_status"] in {"failed","unsupported_input"}
    assert displayed["prediction_displayed"] is False and displayed["prediction_raw"] is None
    assert displayed["reported_prediction"] is None and displayed["applicability_adi"] is None
    assert result==original


def test_supported_packet_replay_does_not_trust_outer_prediction_or_applicability_fields():
    result=_result(NITROBENZENE); result["statistical_model"]=_model(result,
        prediction="positive",reported_prediction="Mutagenic",graph_processing_verification=False,
        applicability={"status":"outside","adi":0.1})
    original=deepcopy(result)
    model=build_genotox_dashboard(result,"en")["statistical_model"]
    assert model["prediction_displayed"] is True and model["prediction_raw"]=="negative"
    assert model["reported_prediction"]=="NON-Mutagenic" and model["applicability_adi"]==1.0
    assert model["engine_graph_verified"] is True and result==original
