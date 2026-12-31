"""Source-bound intake/conditional-class workflow checks, not biological validation.

Reviewer entries below are synthetic attestations for exercising software gates.
Their URLs are locators only; these fixtures are not reviewed toxicology studies.
"""
from copy import deepcopy
import json
import math

import pytest

from core import intake_review as intake
from core import qsar_vega
from core.qsar import assess_mutagenicity


NDMA = "CN(C)N=O"
NDEA = "CCN(CC)N=O"
GENERAL = "CCO"
ALERT = "C1OC1"
ANILINE = "Nc1ccccc1"
LOCATOR = "https://www.fda.gov/media/170461/download"


@pytest.mark.parametrize("smiles", ["CCO.Cl", "[13CH4]"])
def test_multi_fragment_and_labelled_graphs_do_not_gain_individual_class_candidates(smiles):
    r=build(assessment(smiles),attestation(bacterial_result="positive",carcinogenicity_result="positive"))
    assert r["classification"]["candidate_class"] is None
    assert all(row["status"]=="blocked_scope" for row in r["classification"]["matrix"])
    assert "individual_impurity_graph_unconfirmed" in r["classification"]["gaps"]


@pytest.fixture(autouse=True)
def no_network_or_model_execution(monkeypatch):
    def prohibited(*args, **kwargs):
        pytest.fail("Intake/classification review must remain local and must not execute QSAR")
    monkeypatch.setattr(qsar_vega.requests.sessions.Session, "request", prohibited)
    monkeypatch.setattr(qsar_vega, "ensure_runtime", prohibited)
    monkeypatch.setattr(qsar_vega, "run_vega", prohibited)


def assessment(smiles=NDMA, dose=500):
    return assess_mutagenicity(smiles, daily_dose_mg=dose)


def attestation(**updates):
    request = {
        "reviewer": "Synthetic workflow reviewer",
        "human_review_confirmed": True,
        "bacterial_study_adequacy_confirmed": True,
        "carcinogenicity_study_adequacy_confirmed": True,
        "bacterial_source_url": LOCATOR,
        "carcinogenicity_source_url": LOCATOR,
        "bacterial_result": "not_available",
        "carcinogenicity_result": "not_available",
        "notes": "Synthetic gate fixture; not an original or reviewed study.",
    }
    request.update(updates)
    return request


def build(parent, request=None):
    result = intake.build_intake_classification_review(parent, request)
    assert result["classification"]["final_class"] is None
    assert result["intake"]["adopted_ai_ng_day"] is None
    assert result["intake"]["decision"] == "expert_review_required"
    json.dumps(result, allow_nan=False)
    return result


def test_catalogue_is_detached_authority_scoped_and_retains_provenance():
    catalogue = intake.load_intake_catalogue()
    assert catalogue["status"] == "current" and len(catalogue["records"]) >= 12
    expected_count = len(catalogue["records"])
    assert len({row["canonical_smiles"] for row in catalogue["records"]}) >= 6
    assert len(catalogue["fingerprint"]) == 64
    assert {row["jurisdiction"] for row in catalogue["records"]} == {"FDA", "EMA"}
    for row in catalogue["records"]:
        assert row["source_date"] and row["retrieved_on"] and row["source_section"]
        assert row["source_url"].startswith("https://")
        assert len(row["graph_fingerprint"]) == 64
        assert row["automatic_product_applicability_established"] is False
        assert row["original_toxicology_studies_independently_reviewed"] is False
    catalogue["records"].clear()
    assert len(intake.load_intake_catalogue()["records"]) == expected_count


@pytest.mark.parametrize("authority", ["FDA", "EMA"])
def test_ndma_reference_requires_exact_graph_and_keeps_each_authority_separate(authority):
    result = build(assessment(), {"jurisdiction": authority})
    reference = result["intake"]["reference"]
    assert reference["jurisdiction"] == authority and reference["ai_ng_day"] == 96
    assert reference["cas"] == "62-75-9"
    assert len(result["intake"]["matched_references"]) == 2
    assert result["intake"]["reference_limit_ppm"] == pytest.approx(0.192)
    assert result["intake"]["ratio"] is None
    assert result["classification"]["candidate_class"] is None
    assert result["classification"]["nitrosamine_scope"] is True


@pytest.mark.parametrize("concentration,exposure,ratio,status", [
    (0, 0, 0, "below_reference"),
    (0.096, 48, 0.5, "below_reference"),
    (0.192, 96, 1, "at_reference"),
    (0.384, 192, 2, "above_reference"),
])
def test_concentration_conversion_uses_ng_per_day_and_has_no_1000_fold_error(concentration, exposure, ratio, status):
    result = build(assessment(), {"concentration_ppm": concentration,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert result["intake"]["exposure_ng_day"] == pytest.approx(exposure)
    assert result["intake"]["ratio"] == pytest.approx(ratio)
    assert result["intake"]["comparison_status"] == status
    assert result["classification"]["final_class"] is None


@pytest.mark.parametrize("flags", [
    {}, {"source_applicability_confirmed": True}, {"single_impurity_scope_confirmed": True},
])
def test_ratio_is_withheld_without_both_scope_and_source_applicability_attestations(flags):
    result = build(assessment(), {"concentration_ppm": 0.192, **flags})
    assert result["intake"]["comparison_status"] == "withheld"
    assert result["intake"]["ratio"] is result["intake"]["exposure_ng_day"] is None
    assert result["intake"]["reference"]["ai_ng_day"] == 96


@pytest.mark.parametrize("value", [True, False, -1, math.nan, math.inf, -math.inf, "0.192", 10 ** 400])
def test_invalid_concentrations_never_become_zero_or_low_exposure(value):
    result = build(assessment(), {"concentration_ppm": value,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert result["request"]["concentration_ppm"] is None
    assert result["intake"]["ratio"] is result["intake"]["exposure_ng_day"] is None
    assert result["intake"]["comparison_status"] == "not_entered"


@pytest.mark.parametrize("dose", [0, -1, True, math.nan, 10 ** 400])
def test_invalid_or_unrepresentable_doses_withhold_conversion_and_comparison(dose):
    parent = assessment()
    parent["ttc_info"]["daily_dose_mg"] = dose
    result = build(parent, {"concentration_ppm": 1,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert result["input_binding"]["daily_dose_mg"] is None
    assert result["intake"]["reference_limit_ppm"] is None
    assert result["intake"]["exposure_ng_day"] is result["intake"]["ratio"] is None


@pytest.mark.parametrize("smiles", ["not-a-smiles", "[13CH3]N(C)N=O", "CN(C)N=O.[Na+]", "C[NH+](C)N=O"])
def test_invalid_mixture_isotope_or_charge_variants_cannot_borrow_ndma_ai(smiles):
    result = build(assessment(smiles), {"concentration_ppm": 0,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert result["intake"]["reference"] is None
    assert result["intake"]["matched_references"] == []
    assert result["intake"]["ratio"] is None


def test_review_does_not_mutate_parent_or_request_and_preserves_known_quarantines():
    parent = assessment(ANILINE)
    request = attestation()
    old_parent, old_request = deepcopy(parent), deepcopy(request)
    result = build(parent, request)
    assert parent == old_parent and request == old_request
    assert len(parent["source_quality_issues"]) == 2
    assert parent["historical_evidence"] == []
    assert result["classification"]["evidence"]
    assert all(row["provenance"] == "user_attested_not_independently_verified"
               for row in result["classification"]["evidence"])
    result["request"]["notes"] = "Changed detached export"
    assert request == old_request


@pytest.mark.parametrize("candidate,smiles,review_request", [
    (1, GENERAL, attestation(bacterial_result="positive", carcinogenicity_result="positive")),
    (2, GENERAL, attestation(bacterial_result="positive")),
    (3, ALERT, attestation()),
    (4, ANILINE, attestation(analogue_smiles="Cc1ccc(N)cc1", analogue_source_url=LOCATOR,
        analogue_negative_adequacy_confirmed=True, same_alert_environment_confirmed=True)),
    (5, GENERAL, attestation(bacterial_result="negative")),
])
def test_five_fully_attested_paths_are_conditional_candidates_and_never_final_classes(candidate, smiles, review_request):
    result = build(assessment(smiles), review_request)
    classification = result["classification"]
    assert classification["candidate_class"] == candidate
    assert classification["status"] == "conditional_candidate"
    path = next(row for row in classification["matrix"] if row["class"] == candidate)
    assert path["status"] == "supported_review_path" and not path["missing"]


@pytest.mark.parametrize("field,value", [
    ("reviewer", ""), ("human_review_confirmed", False),
    ("bacterial_study_adequacy_confirmed", False),
    ("carcinogenicity_study_adequacy_confirmed", False),
    ("bacterial_source_url", "http://example.org/study"),
    ("carcinogenicity_source_url", "https://user:password@example.org/study"),
])
def test_class_one_cannot_use_incomplete_or_invalid_endpoint_qualification(field, value):
    request = attestation(bacterial_result="positive", carcinogenicity_result="positive")
    request[field] = value
    result = build(assessment(GENERAL), request)
    assert result["classification"]["candidate_class"] is None
    assert next(row for row in result["classification"]["matrix"] if row["class"] == 1)["missing"]


@pytest.mark.parametrize("smiles,updates", [
    (GENERAL, {"bacterial_result": "positive", "carcinogenicity_result": "not_reviewed"}),
    (ALERT, {"bacterial_result": "not_reviewed"}),
    (ALERT, {"carcinogenicity_result": "not_reviewed"}),
])
def test_unreviewed_data_is_not_silently_treated_as_reviewed_data_absence(smiles, updates):
    result = build(assessment(smiles), attestation(**updates))
    assert result["classification"]["candidate_class"] is None
    assert result["classification"]["status"] == "evidence_review_required"


@pytest.mark.parametrize("bacterial,carcinogenicity", [
    ("conflicting", "not_available"), ("equivocal", "not_available"),
    ("positive", "negative"), ("negative", "positive"),
])
def test_unresolved_or_discordant_endpoints_are_not_resolved_by_voting(bacterial, carcinogenicity):
    result = build(assessment(ALERT), attestation(
        bacterial_result=bacterial, carcinogenicity_result=carcinogenicity))
    assert result["classification"]["candidate_class"] is None
    if bacterial in {"conflicting", "equivocal"}:
        assert result["classification"]["status"] == "conflicting_evidence"
        assert all(row["status"] == "conflicting" for row in result["classification"]["matrix"])
    # Opposite endpoints can represent a scientifically justified special path;
    # this initial workflow must preserve them and refer for expert assessment.
    assert result["classification"]["status"] != "conditional_candidate"
    recorded = {row["endpoint"]: row["result"] for row in result["classification"]["evidence"]}
    assert recorded == {"bacterial": bacterial, "carcinogenicity": carcinogenicity}


@pytest.mark.parametrize("smiles", [NDMA, "CC(C)N(C(C)C)N=O"])
def test_nitrosamine_negative_attestation_does_not_create_class_five_or_restore_generic_ttc(smiles):
    parent = assessment(smiles)
    result = build(parent, attestation(bacterial_result="negative"))
    assert result["classification"]["candidate_class"] is None
    assert next(row for row in result["classification"]["matrix"] if row["class"] == 5)["status"] == "blocked_scope"
    assert result["classification"]["high_potency_scope"] is True
    assert parent["ttc_info"]["limit_ug_day"] is None
    if smiles != NDMA:
        assert result["intake"]["reference"]["potency_category"] == 5
        assert result["intake"]["reference"]["ai_ng_day"] == 1500
        assert result["classification"]["candidate_class"] != 5


@pytest.mark.parametrize("changes", [
    {"same_alert_environment_confirmed": False},
    {"analogue_smiles": GENERAL},
    {"analogue_smiles": ANILINE},
])
def test_class_four_needs_distinct_reference_matching_queries_and_environment_attestation(changes):
    request = attestation(analogue_smiles="Cc1ccc(N)cc1", analogue_source_url=LOCATOR,
        analogue_negative_adequacy_confirmed=True, same_alert_environment_confirmed=True)
    request.update(changes)
    result = build(assessment(ANILINE), request)
    path = next(row for row in result["classification"]["matrix"] if row["class"] == 4)
    assert path["status"] == "evidence_missing"
    assert result["classification"]["candidate_class"] != 4


def test_local_qsar_negative_never_substitutes_for_a_qualified_experimental_endpoint():
    parent = assessment(GENERAL)
    parent["statistical_model"].update(run_status="completed", prediction="negative")
    result = build(parent, {"reviewer": "Synthetic reviewer", "human_review_confirmed": True})
    assert result["classification"]["candidate_class"] is None
    assert result["classification"]["automated_complementary_qsar_class5"] is False
    assert "local_qsar_not_experimental_or_complementarity_evidence" in result["classification"]["gaps"]


def test_replay_recomputes_tampered_derived_ai_ratio_candidate_and_matrix():
    parent = assessment()
    snapshot = build(parent, {"concentration_ppm": 0.384,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    expected = deepcopy(snapshot)
    snapshot["intake"].update(ratio=0, adopted_ai_ng_day=1500, comparison_status="safe")
    snapshot["intake"]["reference"]["ai_ng_day"] = 1500
    snapshot["classification"].update(candidate_class=5, final_class=5, matrix=[])
    original = deepcopy(snapshot)
    replayed = intake.replay_intake_review(parent, snapshot)
    assert replayed == expected
    assert snapshot == original


@pytest.mark.parametrize("field", ["schema", "version", "graph_fingerprint", "catalogue_fingerprint", "request_binding"])
def test_stale_schema_policy_graph_catalogue_or_request_binding_withholds_saved_review(field):
    parent = assessment()
    snapshot = build(parent)
    if field == "graph_fingerprint":
        snapshot["input_binding"][field] = "0" * 64
    elif field == "request_binding":
        snapshot["request"]["input_binding"]["canonical_smiles"] = GENERAL
    else:
        snapshot[field] = "foreign"
    replayed = intake.replay_intake_review(parent, snapshot)
    assert replayed["status"] == "withheld"
    assert replayed["intake"]["reference"] is None
    assert replayed["intake"]["ratio"] is None
    assert replayed["classification"]["candidate_class"] is None


@pytest.mark.parametrize("changed", ["graph", "dose"])
def test_graph_or_daily_dose_change_invalidates_intake_and_classification_attestations(changed):
    parent = assessment()
    snapshot = build(parent, {"concentration_ppm": 0.192,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    current = assessment(NDEA) if changed == "graph" else assessment(dose=100)
    replayed = intake.replay_intake_review(current, snapshot)
    assert replayed["status"] == "withheld"
    assert replayed["intake"]["reference"] is None and replayed["intake"]["ratio"] is None
    assert snapshot["input_binding"]["daily_dose_mg"] == 500


@pytest.mark.parametrize("damage", ["invalid_json", "duplicate_id", "foreign_authority_url"])
def test_corrupt_or_ambiguous_catalogue_is_not_partially_used(tmp_path, monkeypatch, damage):
    source = json.loads(intake.CATALOGUE_PATH.read_text())
    if damage == "duplicate_id":
        source["records"].append(deepcopy(source["records"][0]))
    elif damage == "foreign_authority_url":
        source["records"][0]["source_url"] = "https://www.fda.gov.example.org/not-an-authority"
    path = tmp_path / "catalogue.json"
    path.write_text("not-json" if damage == "invalid_json" else json.dumps(source))
    monkeypatch.setattr(intake, "CATALOGUE_PATH", path)
    result = build(assessment())
    assert result["status"] == "withheld" and result["intake"]["reference"] is None
    assert result["classification"]["candidate_class"] is None
    assert "intake_catalogue_unavailable" in result["classification"]["gaps"]


def test_text_replays_reference_units_and_keeps_manual_evidence_separate_from_final_decisions():
    parent = assessment()
    snapshot = build(parent, {"concentration_ppm": 0.192,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    text = intake.intake_review_text(parent, snapshot)
    assert "96 ng/day" in text and "0.192 ppm" in text and "96 ng/day; reference ratio=1" in text
    assert "not a safety or compliance verdict" in text
    assert "Final ICH M7 class / adopted project AI / compliance: Not assigned" in text
    assert "negative Ames alone does not set AI=1500 ng/day" in text
    assert "No automated CPCA" in text


@pytest.mark.parametrize("authority", [[], {}, ["FDA"]])
def test_malformed_saved_jurisdiction_does_not_crash_report_replay(authority):
    parent = assessment()
    snapshot = build(parent)
    snapshot["request"]["jurisdiction"] = authority
    replayed = intake.replay_intake_review(parent, snapshot)
    assert replayed["intake"]["jurisdiction"] in {"FDA", "EMA"}
    assert replayed["intake"]["adopted_ai_ng_day"] is None
    assert replayed["classification"]["final_class"] is None
    assert isinstance(intake.intake_review_text(parent, snapshot), str)


def test_multiple_current_references_in_one_authority_are_ambiguous_not_selected(tmp_path, monkeypatch):
    source = json.loads(intake.CATALOGUE_PATH.read_text())
    duplicate = deepcopy(source["records"][0])
    duplicate["id"] = "synthetic-second-official-table-reference"
    source["records"].append(duplicate)
    path = tmp_path / "ambiguous.json"
    path.write_text(json.dumps(source))
    monkeypatch.setattr(intake, "CATALOGUE_PATH", path)
    result = build(assessment(), {"concentration_ppm": 0.192,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert result["intake"]["status"] == "withheld"
    assert result["intake"]["reference"] is result["intake"]["ratio"] is None
    assert "ambiguous_authority_reference" in result["limitations"]


def test_finite_inputs_whose_exposure_overflows_never_produce_a_comparison():
    result = build(assessment(), {"concentration_ppm": 1e308,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert result["request"]["concentration_ppm"] == 1e308
    assert result["intake"]["exposure_ng_day"] is result["intake"]["ratio"] is None
    assert result["intake"]["comparison_status"] == "withheld"


def test_withheld_replay_snapshot_cannot_become_current_on_its_next_replay():
    parent = assessment()
    snapshot = build(parent, {"concentration_ppm": 0.192,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    snapshot["catalogue_fingerprint"] = "foreign-source-version"
    withheld = intake.replay_intake_review(parent, snapshot)
    again = intake.replay_intake_review(parent, withheld)
    assert withheld["status"] == again["status"] == "withheld"
    assert again["intake"]["reference"] is again["intake"]["ratio"] is None
    assert again["classification"]["candidate_class"] is None
