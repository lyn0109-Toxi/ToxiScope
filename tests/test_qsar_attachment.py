"""Independent attachment QA with simulated packets, not model validation.

The fixtures below do not execute VEGA or represent experimental/model
performance data. They challenge graph/version binding, replay semantics and
the separation of model output from assays, TTC and ICH M7 conclusions.
"""
from copy import deepcopy
import json

import pytest

from core import qsar
from core import qsar_vega as vega


MODEL_EVIDENCE = "local QSAR model prediction"
ETHANOL = "CCO"
NDMA_MOTIF = "CN(C)N=O"


@pytest.mark.parametrize("smiles", ["CCO.Cl", "C[N+](C)(C)C", "[13CH4]"])
def test_valid_unsupported_input_record_retains_its_reason_without_model_evidence(smiles):
    parent=qsar.assess_mutagenicity(smiles)
    packet=vega.default_result(smiles)
    packet.update(run_status="unsupported_input",error_code="outside_input_policy",message="Unsupported graph; no model was run.")
    result=qsar.attach_statistical_result(parent,packet)
    assert result["statistical_model"]["run_status"]=="unsupported_input"
    assert result["statistical_model"]["error_code"]=="outside_input_policy"
    assert result["statistical_model"]["prediction"]=="undetermined"
    assert not model_evidence(result)


@pytest.fixture(autouse=True)
def no_java_preparation_or_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Attachment logic tests must not prepare or execute Java or make a network request")

    monkeypatch.setattr(vega, "ensure_runtime", forbidden)
    monkeypatch.setattr(vega, "_execute_model", forbidden)
    monkeypatch.setattr(vega.subprocess, "run", forbidden)
    monkeypatch.setattr(vega.subprocess, "Popen", forbidden)
    monkeypatch.setattr(vega.requests.sessions.Session, "request", forbidden)


def simulated_packet(smiles=ETHANOL, *, prediction="NON-Mutagenic", adi="0.95"):
    """Build a typed *logical simulation* through the production interpreter."""
    model = vega.default_result(smiles)
    canonical = model["input_binding"]["canonical_smiles"]
    assert canonical
    raw = {
        "model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION,
        "status_code": 1, "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": [prediction, "4"], "experimental": "Simulated bundled reference label",
        "error": "", "molecule_errors": [], "warnings": [], "adi": adi,
        "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Simulated engine response for attachment QA; not predictive-performance data",
    }
    typed = vega._interpret(raw, model)
    assert typed["run_status"] == "completed"
    return typed


def model_evidence(assessment):
    return [row for row in assessment["evidence_objects"] if row.get("evidence_type") == MODEL_EVIDENCE]


def assert_no_final_assay_or_class(assessment):
    model = assessment["statistical_model"]
    assert assessment["class"] == qsar.UNASSIGNED_CLASS
    assert model["final_ich_m7_class"] is None
    assert model["acceptable_intake"] is None
    assert model["overall_genotoxicity_conclusion"] == "undetermined"
    assert model["independent_complementarity_established"] is False
    assert assessment["statistical_alerts"] == []
    assert "Not established" in assessment["qsar_summary"]["concordance"]
    assert all(row["source_tier"] != "experimental" for row in model_evidence(assessment))


def test_default_assessment_keeps_the_model_not_run_without_java_or_network():
    assessment = qsar.assess_mutagenicity(ETHANOL)
    snapshot = assessment["statistical_model"]
    assert snapshot["run_status"] == "not_performed"
    assert snapshot["prediction"] == "undetermined" and snapshot["reported_prediction"] is None
    assert not model_evidence(assessment)
    attached = qsar.attach_statistical_result(assessment, snapshot)
    assert attached["statistical_model"]["run_status"] == "not_performed"
    assert not model_evidence(attached)
    assert_no_final_assay_or_class(attached)


@pytest.mark.parametrize("reported,prediction", [("Mutagenic", "positive"), ("NON-Mutagenic", "negative")])
def test_bound_simulated_model_output_is_distinct_from_an_assay_or_training_observation(reported, prediction):
    assessment = qsar.assess_mutagenicity(ETHANOL)
    attached = qsar.attach_statistical_result(assessment, simulated_packet(prediction=reported))
    model = attached["statistical_model"]
    assert model["run_status"] == "completed" and model["prediction"] == prediction
    assert model["model_id"] == vega.MODEL_ID and model["model_version"] == vega.MODEL_VERSION
    assert model["provenance"]["jar_sha256"] == vega.ENGINE_JAR_SHA256
    assert model["graph_processing_verification"] is True
    observation = model["reported_training_observation"]
    assert observation["reported_value"] == "Simulated bundled reference label"
    assert observation["original_study_reviewed"] is False
    assert observation["is_customer_sample_observation"] is False
    rows = model_evidence(attached)
    assert len(rows) == 1 and rows[0]["source_tier"] == "qsar"
    assert rows[0]["source_url"] == vega.QMRF_URL
    assert rows[0]["details"] == model
    assert "not an experimental assay" in rows[0]["result"]
    assert attached["status"] == assessment["status"]
    assert attached["expert_alerts"] == assessment["expert_alerts"]
    assert attached["ttc_info"] == assessment["ttc_info"]
    assert_no_final_assay_or_class(attached)


def test_negative_ndma_simulation_cannot_restore_generic_ttc_or_erase_the_nitroso_alert():
    assessment = qsar.assess_mutagenicity(NDMA_MOTIF)
    attached = qsar.attach_statistical_result(assessment, simulated_packet(NDMA_MOTIF))
    assert attached["statistical_model"]["prediction"] == "negative"
    assert attached["status"] == assessment["status"] == "alert"
    assert any(row["alert"] == "N-Nitroso Compound" for row in attached["expert_alerts"])
    assert attached["nitrosamine_review"]["generic_ttc_withheld"] is True
    ttc = attached["ttc_info"]
    assert ttc["calculation_status"] == "withheld_cohort_of_concern"
    assert ttc["limit_ug_day"] is ttc["limit_ppm_unrounded"] is None
    assert ttc["limit_ppm"] == "N/A" and ttc["substance_specific_ai_established"] is False
    assert_no_final_assay_or_class(attached)


def test_aniline_quarantine_remains_excluded_after_a_simulated_model_run():
    assessment = qsar.assess_mutagenicity("Nc1ccccc1")
    attached = qsar.attach_statistical_result(assessment, simulated_packet("Nc1ccccc1", prediction="Mutagenic"))
    assert attached["source_quality_issues"] == assessment["source_quality_issues"]
    assert len(attached["source_quality_issues"]) == 2
    assert attached["historical_evidence"] == []
    assert all(row["evidence_type"] != "unverified local assay assertion" for row in attached["evidence_objects"])
    assert all(not row["used_as_assay_evidence"] and not row["used_for_ich_m7_class"] for row in attached["source_quality_issues"])
    assert_no_final_assay_or_class(attached)


def test_attachment_does_not_mutate_either_input_and_returns_detached_nested_data():
    assessment, packet = qsar.assess_mutagenicity(ETHANOL), simulated_packet()
    original_assessment, original_packet = deepcopy(assessment), deepcopy(packet)
    attached = qsar.attach_statistical_result(assessment, packet)
    assert assessment == original_assessment and packet == original_packet
    attached["statistical_model"]["provenance"]["source_urls"].clear()
    attached["statistical_model"]["reported_engine_output"]["results"].clear()
    attached["screening_inventory"]["rules"].clear()
    assert assessment == original_assessment and packet == original_packet


def test_repeated_attachment_replaces_model_evidence_and_keeps_withholding_reason_idempotent():
    assessment = qsar.assess_mutagenicity(NDMA_MOTIF)
    first = qsar.attach_statistical_result(assessment, simulated_packet(NDMA_MOTIF, prediction="Mutagenic"))
    first_before = deepcopy(first)
    second = qsar.attach_statistical_result(first, simulated_packet(NDMA_MOTIF, prediction="NON-Mutagenic"))
    assert first == first_before
    assert len(model_evidence(first)) == len(model_evidence(second)) == 1
    assert model_evidence(second)[0]["details"]["reported_prediction"] == "NON-Mutagenic"
    assert [row for row in second["evidence_objects"] if row["evidence_type"] != MODEL_EVIDENCE] == assessment["evidence_objects"]
    reason = second["ttc_info"]["withholding_reason"]
    assert second["ttc_info"]["limitations"].count(reason) == 1
    assert_no_final_assay_or_class(second)


def test_failed_timeout_replaces_previous_model_signal_with_unknown_and_keeps_rule_evidence():
    original = qsar.assess_mutagenicity(ETHANOL)
    first = qsar.attach_statistical_result(original, simulated_packet(prediction="Mutagenic"))
    timeout = vega.default_result(ETHANOL)
    timeout.update(run_status="failed", error_code="engine_timeout", message="Simulated timeout; not a negative finding",
                   prediction="negative", reported_prediction="NON-Mutagenic")
    attached = qsar.attach_statistical_result(first, timeout)
    model = attached["statistical_model"]
    assert model["run_status"] == "failed" and model["error_code"] == "engine_timeout"
    assert model["prediction"] == "undetermined" and model["reported_prediction"] is None
    assert not model_evidence(attached)
    assert attached["evidence_objects"] == original["evidence_objects"]
    assert_no_final_assay_or_class(attached)


def test_raw_packet_is_reinterpreted_instead_of_trusting_derived_prediction_or_class_fields():
    packet = simulated_packet(prediction="Mutagenic")
    packet.update(prediction="negative", reported_prediction="NON-Mutagenic", reported_prediction_category="negative",
                  final_ich_m7_class=5, acceptable_intake=1500, overall_genotoxicity_conclusion="safe")
    packet["applicability"].update(adi=0.0, status="outside", reliability="low")
    packet["engine_processed_structure"]["canonical_smiles"] = "CCN"
    attached = qsar.attach_statistical_result(qsar.assess_mutagenicity(ETHANOL), packet)
    model = attached["statistical_model"]
    assert model["run_status"] == "completed" and model["prediction"] == "positive"
    assert model["reported_prediction"] == "Mutagenic"
    assert model["applicability"]["adi"] == 0.95 and model["applicability"]["status"] == "in_domain"
    assert model["engine_processed_structure"]["canonical_smiles"] == "CCO"
    assert_no_final_assay_or_class(attached)


def test_an_older_assessment_review_policy_cannot_accept_a_new_model_packet():
    assessment = qsar.assess_mutagenicity(ETHANOL)
    assessment["genotox_review_version"] = "previous-policy"
    attached = qsar.attach_statistical_result(assessment, simulated_packet())
    assert attached["statistical_model"]["run_status"] == "failed"
    assert attached["statistical_model"]["prediction"] == "undetermined"
    assert not model_evidence(attached)


@pytest.mark.parametrize("path,value", [
    (("input_binding", "canonical_smiles"), "CCN"),
    (("input_binding", "graph_fingerprint"), "0" * 64),
    (("adapter_version",), "unreviewed-adapter"),
    (("provenance", "jar_sha256"), "f" * 64),
    (("model_version",), "0.9.0"),
    (("model_id",), "FOREIGN_MODEL"),
    (("engine_version",), "0.0.1"),
], ids=["foreign-input", "foreign-fingerprint", "old-adapter", "wrong-jar", "old-wrapper-model-version", "foreign-wrapper-model-id", "old-wrapper-engine-version"])
def test_inconsistent_input_or_model_wrapper_metadata_is_not_silently_promoted(path, value):
    packet = simulated_packet()
    target = packet
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    attached = qsar.attach_statistical_result(qsar.assess_mutagenicity(ETHANOL), packet)
    assert attached["statistical_model"]["run_status"] in {"failed", "unsupported_input"}
    assert attached["statistical_model"]["prediction"] == "undetermined"
    assert not model_evidence(attached)
    assert_no_final_assay_or_class(attached)


@pytest.mark.parametrize("field,value", [
    ("model_version", "0.9.0"), ("model_key", "FOREIGN_MODEL"),
    ("submitted_smiles", "CCN"), ("engine_smiles", "CCN"),
    ("result_names", ["Unrelated endpoint"]), ("status_code", True),
    ("error", "Simulated engine processing failure"),
], ids=["old-raw-model-version", "foreign-raw-model", "foreign-raw-input", "changed-processed-graph", "wrong-raw-endpoint", "boolean-status", "engine-error"])
def test_malformed_or_foreign_raw_engine_fields_override_no_optimistic_wrapper(field, value):
    packet = simulated_packet()
    packet["reported_engine_output"][field] = value
    attached = qsar.attach_statistical_result(qsar.assess_mutagenicity(ETHANOL), packet)
    assert attached["statistical_model"]["run_status"] in {"failed", "unsupported_input"}
    assert attached["statistical_model"]["prediction"] == "undetermined"
    assert not model_evidence(attached)
    assert_no_final_assay_or_class(attached)


@pytest.mark.parametrize("adi,status", [("0.89", "potentially_outside"), ("0.64", "outside"), ("NaN", "not_available")])
def test_insufficient_applicability_withholds_the_usable_negative_signal(adi, status):
    attached = qsar.attach_statistical_result(qsar.assess_mutagenicity(ETHANOL), simulated_packet(adi=adi))
    model = attached["statistical_model"]
    assert model["run_status"] == "completed" and model["reported_prediction"] == "NON-Mutagenic"
    assert model["prediction"] == "undetermined" and model["applicability"]["status"] == status
    assert "Not a probability" in model["applicability"]["definition"]
    assert_no_final_assay_or_class(attached)
    json.dumps(attached, allow_nan=False)


@pytest.mark.parametrize("smiles", ["CCO.Cl", "C[N+](C)(C)C", "[13CH4]"])
def test_attachment_cannot_bypass_the_adapters_single_neutral_unlabelled_graph_policy(smiles):
    # Such a completed packet cannot be produced by the current run_vega input
    # policy. A stale/imported packet must not bypass that policy at attachment.
    assessment = qsar.assess_mutagenicity(smiles)
    attached = qsar.attach_statistical_result(assessment, simulated_packet(smiles))
    assert attached["statistical_model"]["run_status"] in {"failed", "unsupported_input"}
    assert attached["statistical_model"]["prediction"] == "undetermined"
    assert not model_evidence(attached)
    assert_no_final_assay_or_class(attached)

