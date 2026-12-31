"""Independent package/replay QA, not study or toxicological validation.

Reviewer assertions and VEGA packets are logical fixtures. No fixture fetches
a source, runs a model, or establishes the adequacy of a biological study.
"""
from copy import deepcopy
import json
import math

import pytest

from core import intake_review as intake
from core import qsar, qsar_vega as vega
from core.harness import build_worker_report, validate_package
from core.regulatory import (
    attach_package_intake_review,
    attach_package_model_result,
    build_harnessed_evidence_package,
)


NDMA = "CN(C)N=O"
NDEA = "CCN(CC)N=O"
REVIEW_KEY = "intake_classification_review"


@pytest.fixture(autouse=True)
def no_network_java_or_model_execution(monkeypatch):
    def prohibited(*args, **kwargs):
        pytest.fail("Package intake QA must not download, execute Java or contact a service")

    monkeypatch.setattr(vega, "ensure_runtime", prohibited)
    monkeypatch.setattr(vega, "run_vega", prohibited)
    monkeypatch.setattr(vega, "_execute_model", prohibited)
    monkeypatch.setattr(vega.subprocess, "run", prohibited)
    monkeypatch.setattr(vega.subprocess, "Popen", prohibited)
    monkeypatch.setattr(vega.requests.sessions.Session, "request", prohibited)


@pytest.fixture
def package():
    result = build_harnessed_evidence_package(
        "Independent NDMA software fixture", NDMA, daily_dose_mg=10,
        project_id="INTAKE-QA", analyst="Synthetic integration reviewer",
    )
    # Independent caller-owned project exports carried alongside this package.
    result["ntr_review_export"] = {"documents": [{"id": "independent-ntr-document"}],
                                   "result": {"manual_review": "unchanged"}}
    result["be_review_export"] = {"scenario": "independent BE work", "values": [1, 2]}
    return result


def reviewer_request(**changes):
    request = {
        "jurisdiction": "FDA", "concentration_ppm": 4.8,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True,
        "reviewer": "Synthetic endpoint reviewer", "human_review_confirmed": True,
        "bacterial_result": "positive", "bacterial_study_adequacy_confirmed": True,
        "bacterial_source_url": "https://example.org/reviewer-asserted-bacterial-report",
        "carcinogenicity_result": "not_available", "carcinogenicity_study_adequacy_confirmed": True,
        "carcinogenicity_source_url": "https://example.org/reviewer-asserted-search-record",
        "notes": "Synthetic user attestation; no original toxicology study was reviewed.",
    }
    request.update(changes)
    return request


def simulated_packet(smiles=NDMA, reported="NON-Mutagenic"):
    """Typed software packet only; not an actual engine prediction."""
    model = vega.default_result(smiles)
    canonical = model["input_binding"]["canonical_smiles"]
    return vega._interpret({
        "model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION,
        "status_code": 1, "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": [reported, "4"], "experimental": "-", "error": "",
        "molecule_errors": [], "warnings": [], "adi": "0.95",
        "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Simulated packet for package workflow QA only",
    }, model)


def assert_parent_intake_not_adopted(package):
    assessment = package["assessment"]
    assert assessment["class"] == qsar.UNASSIGNED_CLASS
    assert assessment["ttc_info"]["limit_ug_day"] is None
    assert assessment["ttc_info"]["limit_ppm_unrounded"] is None
    assert assessment["ttc_info"]["limit_ppm"] == "N/A"
    assert assessment["ttc_info"]["substance_specific_ai_established"] is False
    assert package[REVIEW_KEY]["classification"]["final_class"] is None
    assert package[REVIEW_KEY]["intake"]["adopted_ai_ng_day"] is None
    assert package["worker_report"]["summary"]["classification"] == qsar.UNASSIGNED_CLASS


def test_default_ndma_package_has_96ng_reference_and_9_point_6ppm_without_generic_ttc(package):
    review = package[REVIEW_KEY]
    assert review["status"] == "current"
    assert review["intake"]["reference"]["ai_ng_day"] == 96
    assert review["intake"]["reference_limit_ppm"] == pytest.approx(9.6)
    assert review["intake"]["ratio"] is review["intake"]["exposure_ng_day"] is None
    assert review["classification"]["candidate_class"] is None
    assert package["worker_report"][REVIEW_KEY] == review
    assert "96 ng/day" in package["narrative"] and "9.6 ppm" in package["narrative"]
    assert "not an adopted specification" in package["narrative"]
    assert_parent_intake_not_adopted(package)


@pytest.mark.parametrize("authority", ["FDA", "EMA"])
def test_attached_scenario_and_candidate_stay_in_review_without_rewriting_parent_sources(package, authority):
    request = reviewer_request(jurisdiction=authority)
    before, original_request = deepcopy(package), deepcopy(request)
    result = attach_package_intake_review(package, request)
    assert package == before and request == original_request
    assert result["assessment"] == before["assessment"]
    for key in ("pharmacopoeial_review", "impurity_inventory", "regulatory_profile",
                "degradation_products", "source_quality_issues", "ntr_review_export", "be_review_export"):
        assert result[key] == before[key]
    review = result[REVIEW_KEY]
    assert review["intake"]["reference"]["jurisdiction"] == authority
    assert review["intake"]["exposure_ng_day"] == pytest.approx(48)
    assert review["intake"]["ratio"] == pytest.approx(0.5)
    assert review["intake"]["comparison_status"] == "below_reference"
    assert review["classification"]["candidate_class"] == 2
    assert review["classification"]["status"] == "conditional_candidate"
    assert all(e["provenance"] == "user_attested_not_independently_verified"
               for e in review["classification"]["evidence"])
    assert result["worker_report"][REVIEW_KEY] == review
    assert "Class 2" in result["narrative"] and "reference ratio=0.5" in result["narrative"]
    assert "not a safety or compliance verdict" in result["narrative"]
    assert result["worker_report"]["harness"]["project_id"] == "INTAKE-QA"
    assert result["worker_report"]["summary"]["evidence_count"] == len(before["assessment"]["evidence_objects"])
    assert_parent_intake_not_adopted(result)


def test_returned_nested_sources_and_reviewer_data_are_detached(package):
    request = reviewer_request()
    before, original_request = deepcopy(package), deepcopy(request)
    result = attach_package_intake_review(package, request)
    result[REVIEW_KEY]["request"]["notes"] = "Changed detached review"
    result[REVIEW_KEY]["intake"]["reference"]["limitations"].clear()
    result["ntr_review_export"]["documents"].clear()
    result["assessment"]["screening_inventory"]["rules"].clear()
    assert package == before and request == original_request


@pytest.mark.parametrize("reported", ["Mutagenic", "NON-Mutagenic"])
def test_model_update_preserves_scenario_and_human_candidate_but_refreshes_worker_and_narrative(package, reported):
    reviewed = attach_package_intake_review(package, reviewer_request())
    before = deepcopy(reviewed)
    result = attach_package_model_result(reviewed, simulated_packet(reported=reported))
    assert reviewed == before
    old_review, new_review = before[REVIEW_KEY], result[REVIEW_KEY]
    assert new_review["request"] == old_review["request"]
    assert new_review["intake"] == old_review["intake"]
    assert new_review["classification"]["candidate_class"] == 2
    assert new_review["classification"]["evidence"] == old_review["classification"]["evidence"]
    assert "local_qsar_not_experimental_or_complementarity_evidence" in new_review["classification"]["gaps"]
    assert result["worker_report"][REVIEW_KEY] == new_review
    model = result["assessment"]["statistical_model"]
    assert result["worker_report"]["summary"]["statistical_model"]["reported_prediction"] == reported
    assert model["reported_training_observation"] is None
    assert reported in result["narrative"] and "Class 2" in result["narrative"]
    for key in ("pharmacopoeial_review", "impurity_inventory", "ntr_review_export", "be_review_export"):
        assert result[key] == before[key]
    assert_parent_intake_not_adopted(result)


def test_failed_model_update_retains_intake_scenario_without_a_model_negative(package):
    reviewed = attach_package_intake_review(package, reviewer_request())
    failure = vega.default_result(NDMA)
    failure.update(run_status="failed", error_code="engine_timeout", message="Simulated timeout")
    result = attach_package_model_result(reviewed, failure)
    assert result[REVIEW_KEY]["intake"] == reviewed[REVIEW_KEY]["intake"]
    assert result["assessment"]["statistical_model"]["prediction"] == "undetermined"
    assert result["worker_report"][REVIEW_KEY] == result[REVIEW_KEY]
    assert "Execution state: failed" in result["narrative"]
    assert_parent_intake_not_adopted(result)


@pytest.mark.parametrize("mutation", ["ai_and_limit", "exposure_and_ratio", "candidate_and_matrix", "source_and_provenance"])
def test_worker_text_and_model_update_recompute_corrupted_derived_review_fields(package, mutation):
    reviewed = attach_package_intake_review(package, reviewer_request())
    expected = deepcopy(reviewed[REVIEW_KEY])
    tampered = deepcopy(reviewed)
    r = tampered[REVIEW_KEY]
    if mutation == "ai_and_limit":
        r["intake"]["reference"]["ai_ng_day"] = 999999
        r["intake"].update(reference_limit_ppm=999999, adopted_ai_ng_day=999999)
    elif mutation == "exposure_and_ratio":
        r["intake"].update(exposure_ng_day=0, ratio=0, comparison_status="safe")
    elif mutation == "candidate_and_matrix":
        r["classification"].update(candidate_class=5, final_class=5, matrix=[], evidence=[])
    else:
        r["intake"]["reference"]["source_url"] = "https://example.org/forged-source"
        r["intake"]["reference"]["original_toxicology_studies_independently_reviewed"] = True
    before = deepcopy(tampered)
    worker = build_worker_report(tampered)
    assert worker[REVIEW_KEY] == expected
    text = intake.intake_review_text(tampered["assessment"], r)
    assert text == intake.intake_review_text(reviewed["assessment"], expected)
    result = attach_package_model_result(tampered, vega.default_result(NDMA))
    assert result[REVIEW_KEY] == expected
    assert result["worker_report"][REVIEW_KEY] == expected
    assert "999999" not in result["narrative"] and "forged-source" not in result["narrative"]
    assert tampered == before
    assert_parent_intake_not_adopted(result)


@pytest.mark.parametrize("field,value", [
    ("schema", "old-schema"), ("version", "old-review"),
    ("catalogue_fingerprint", "0" * 64),
    ("input_binding", {"canonical_smiles": NDEA, "graph_fingerprint": "f" * 64, "daily_dose_mg": 10.0}),
])
def test_stale_or_foreign_saved_review_withholds_reference_without_ai_leak(package, field, value):
    package[REVIEW_KEY][field] = value
    worker = build_worker_report(package)
    review = worker[REVIEW_KEY]
    assert review["status"] == "withheld"
    assert review["intake"]["reference"] is None
    assert review["intake"]["reference_limit_ppm"] is None
    assert review["classification"]["candidate_class"] is None
    assert "96 ng/day" not in intake.intake_review_text(package["assessment"], package[REVIEW_KEY])
    gate = next(g for g in validate_package(package) if g["gate"] == "Intake / ICH M7 Evidence Review")
    assert gate["status"] == "review"
    result = attach_package_model_result(package, vega.default_result(NDMA))
    assert result[REVIEW_KEY]["intake"]["reference"] is None
    assert "96 ng/day" not in result["narrative"]
    assert_parent_intake_not_adopted(result)


@pytest.mark.parametrize("smiles", ["not-a-smiles", "CCO", "CN(C)N=O.[Na+]", "[13CH3]N(C)N=O"])
def test_invalid_or_unlisted_parent_never_borrows_reference_or_substitutes_fake_zero(package, smiles):
    package["assessment"] = qsar.assess_mutagenicity(smiles, daily_dose_mg=10)
    result = attach_package_intake_review(package, reviewer_request(concentration_ppm=0))
    review = result[REVIEW_KEY]
    assert review["intake"]["reference"] is None
    assert review["intake"]["matched_references"] == []
    assert review["intake"]["reference_limit_ppm"] is None
    assert review["intake"]["exposure_ng_day"] is review["intake"]["ratio"] is None
    worker_review = result["worker_report"][REVIEW_KEY]
    assert worker_review["intake"]["reference"] is None
    assert worker_review["intake"]["exposure_ng_day"] is worker_review["intake"]["ratio"] is None
    assert worker_review["classification"]["candidate_class"] == review["classification"]["candidate_class"]
    # A withheld invalid-input record may be quarantined again during replay,
    # with a new reason and no carried reviewer attestations.
    if review["status"] == "current":
        assert worker_review == review
    else:
        assert worker_review["status"] == "withheld"
    assert "- Official-table reference:" not in result["narrative"]
    assert "- Reference conversion only:" not in result["narrative"]
    assert "- Entered concentration scenario: 0 ng/day" not in result["narrative"]


@pytest.mark.parametrize("mutation", ["old_parent_policy", "foreign_parent_graph"])
def test_untrusted_parent_snapshot_withholds_intake_from_worker_and_regenerated_text(package, mutation):
    if mutation == "old_parent_policy":
        package["assessment"]["genotox_review_version"] = "old-genotox-policy"
    else:
        package["assessment"]["canonical_smiles"] = NDEA
    result = attach_package_intake_review(package, reviewer_request())
    for review in (result[REVIEW_KEY], result["worker_report"][REVIEW_KEY]):
        assert review["status"] == "withheld"
        assert review["intake"]["reference"] is None
        assert review["intake"]["reference_limit_ppm"] is None
        assert review["classification"]["candidate_class"] is None
    assert "- Official-table reference:" not in result["narrative"]
    assert "- Reference conversion only:" not in result["narrative"]


@pytest.mark.parametrize("dose", [0, -1, True, math.nan, math.inf])
def test_invalid_dose_withholds_conversion_and_exposure_without_faking_zero(package, dose):
    package["assessment"]["ttc_info"]["daily_dose_mg"] = dose
    result = attach_package_intake_review(package, reviewer_request())
    review = result[REVIEW_KEY]
    assert review["intake"]["reference"]["ai_ng_day"] == 96
    assert review["input_binding"]["daily_dose_mg"] is None
    assert review["intake"]["reference_limit_ppm"] is None
    assert review["intake"]["exposure_ng_day"] is review["intake"]["ratio"] is None
    assert result["worker_report"][REVIEW_KEY] == review


@pytest.mark.parametrize("defect", ["missing", "zero", "boolean", "nan"])
def test_missing_or_invalid_official_source_snapshot_withholds_all_package_reference_outputs(package, tmp_path, monkeypatch, defect):
    path = tmp_path / "source-fixture.json"
    if defect != "missing":
        payload = json.loads(intake.CATALOGUE_PATH.read_text())
        payload["records"][0]["ai_ng_day"] = {"zero": 0, "boolean": True, "nan": math.nan}[defect]
        path.write_text(json.dumps(payload))
    monkeypatch.setattr(intake, "CATALOGUE_PATH", path)
    result = attach_package_intake_review(package, reviewer_request())
    assert result[REVIEW_KEY]["status"] == "withheld"
    assert result[REVIEW_KEY]["intake"]["reference"] is None
    assert result[REVIEW_KEY]["intake"]["reference_limit_ppm"] is None
    assert result[REVIEW_KEY]["intake"]["ratio"] is None
    assert result["worker_report"][REVIEW_KEY]["intake"]["reference"] is None
    assert "96 ng/day" not in result["narrative"]
    assert_parent_intake_not_adopted(result)


def test_aniline_quarantine_survives_review_and_model_without_promoting_user_assertions_to_assays():
    package = build_harnessed_evidence_package("Aniline", "Nc1ccccc1")
    before = deepcopy(package)
    reviewed = attach_package_intake_review(package, reviewer_request())
    result = attach_package_model_result(reviewed, simulated_packet("Nc1ccccc1"))
    assessment = result["assessment"]
    assert package == before
    assert len(assessment["source_quality_issues"]) == 2
    assert assessment["source_quality_issues"] == before["assessment"]["source_quality_issues"]
    assert assessment["historical_evidence"] == []
    assert not any(e["source_tier"] == "experimental" for e in assessment["evidence_objects"])
    assert result[REVIEW_KEY]["intake"]["reference"] is None
    assert result[REVIEW_KEY]["classification"]["candidate_class"] == 2
    assert assessment["class"] == qsar.UNASSIGNED_CLASS
    assert all(e["provenance"] == "user_attested_not_independently_verified"
               for e in result[REVIEW_KEY]["classification"]["evidence"])
    assert result["worker_report"]["summary"]["classification"] == qsar.UNASSIGNED_CLASS
    json.dumps(result["worker_report"], allow_nan=False)
