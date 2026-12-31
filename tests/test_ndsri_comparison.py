"""Software/source comparison guards, never biological model validation."""
from copy import deepcopy
import hashlib
import json
from unittest.mock import patch

import pytest

from core import ndsri_comparison as comparison
from core import qsar_vega
from core.intake_review import build_intake_classification_review, load_intake_catalogue
from core.qsar import assess_mutagenicity
from core.structure import audit_rule_atoms


@pytest.fixture(autouse=True)
def isolated_local_comparison(monkeypatch):
    comparison._cached_assessment.cache_clear()

    def forbidden(*args, **kwargs):
        pytest.fail("Comparison must not fetch identity data or run/download a QSAR engine")

    monkeypatch.setattr(qsar_vega.requests.sessions.Session, "request", forbidden)
    monkeypatch.setattr(qsar_vega, "run_vega", forbidden)
    monkeypatch.setattr(qsar_vega, "ensure_runtime", forbidden)


def diclofenac(authority="FDA"):
    return next(r for r in load_intake_catalogue()["records"]
                if r["name"] == "N-nitroso-diclofenac" and r["jurisdiction"] == authority)


def package(authority="FDA", bacterial="positive", carcinogenicity="not_available"):
    row = diclofenac(authority)
    parent = assess_mutagenicity(row["smiles"], daily_dose_mg=10)
    request = {"jurisdiction": authority, "reviewer": "Synthetic software fixture",
        "human_review_confirmed": True, "bacterial_result": bacterial,
        "bacterial_source_url": "https://example.org/synthetic-bacterial-fixture",
        "bacterial_study_adequacy_confirmed": True, "carcinogenicity_result": carcinogenicity,
        "carcinogenicity_source_url": "https://example.org/synthetic-carcinogenicity-fixture",
        "carcinogenicity_study_adequacy_confirmed": True}
    return {"assessment": parent, "intake_classification_review": build_intake_classification_review(parent, request)}


def agency_row(result, agency):
    return next(r for r in result["records"] if r["jurisdiction"] == agency)


def test_all_48_source_references_have_exact_graph_alerts_and_unreviewed_m7():
    original = load_intake_catalogue()
    source = {r["id"]: r for r in original["records"] if r.get("group") == "ndsri"}
    result = comparison.build_ndsri_comparison()
    assert result["schema"] == comparison.SCHEMA and result["status"] == "current"
    assert result["total_reference_count"] == result["matched_count"] == result["displayed_count"] == len(source) == 48
    assert result["total_compound_count"] == result["displayed_compound_count"] == 37
    assert result["truncated"] is False and len(result["rule_catalogue"]) == 20
    assert {r["id"] for r in result["records"]} == set(source)
    for row in result["records"]:
        ref = source[row["id"]]
        for key in ("canonical_smiles", "graph_fingerprint", "ai_ng_day", "potency_category", "jurisdiction", "source_url", "source_date"):
            assert row[key] == ref[key], (row["id"], key)
        alerts = row["alerts"]
        assert alerts["status"] == "completed" and alerts["executed_rule_count"] == 20
        assert alerts["matched_rule_count"] == len(alerts["matched_rule_ids"]) >= 1
        assert alerts["matched_rule_count"] == sum(r["match_count"] > 0 for r in alerts["rules"])
        assert alerts["matched_site_count"] == sum(r["match_count"] for r in alerts["rules"])
        assert len(alerts["rules"]) == 20 and alerts["highlight_atom_count"] > 0
        review = row["ich_m7"]
        assert review["review_state"] == "not_reviewed" and review["has_user_attestation"] is False
        assert review["candidate_class"] is review["final_class"] is review["adopted_ai_ng_day"] is None
        assert review["qualified_study_record_count"] == 0
        assert len(review["matrix"]) == 5
        assert all(r["status"] != "supported_review_path" for r in review["matrix"])
        assert {r["class"] for r in review["matrix"] if r["status"] == "blocked_scope"} >= {4, 5}
        assert row["generic_ttc_withheld"] is True and row["statistical_model_status"] == "not_performed"
    assert load_intake_catalogue() == original


def test_structural_engine_runs_once_per_unique_graph_and_returns_detached_values():
    with patch.object(comparison, "assess_mutagenicity", wraps=assess_mutagenicity) as engine:
        result = comparison.build_ndsri_comparison()
        assert engine.call_count == 37
        result["records"][0]["alerts"]["rules"][0]["match_count"] = 99999
        result["records"][0]["ich_m7"]["candidate_class"] = 5
        next_result = comparison.build_ndsri_comparison()
        assert engine.call_count == 37
    assert next_result["records"][0]["alerts"]["rules"][0]["match_count"] != 99999
    assert next_result["records"][0]["ich_m7"]["candidate_class"] is None


def test_agencies_remain_distinct_for_the_same_graph_with_different_ai_and_cpca():
    result = comparison.build_ndsri_comparison("diclofenac")
    assert result["displayed_count"] == 2 and result["displayed_compound_count"] == 1
    ema, fda = agency_row(result, "EMA"), agency_row(result, "FDA")
    assert ema["graph_fingerprint"] == fda["graph_fingerprint"]
    assert ema["ai_ng_day"] == 78000 and fda["ai_ng_day"] == 1500
    assert ema["potency_category"] is None and fda["potency_category"] == 5
    assert ema["ich_m7"]["candidate_class"] is fda["ich_m7"]["candidate_class"] is None
    assert ema["ich_m7"]["final_class"] is fda["ich_m7"]["final_class"] is None
    assert ema["alerts"] == fda["alerts"] and ema["alerts"] is not fda["alerts"]


@pytest.mark.parametrize("parameters", [
    {"query": None}, {"query": []}, {"query": "x" * 121},
    {"jurisdiction": "other"}, {"jurisdiction": []},
    {"limit": 0}, {"limit": True}, {"limit": 51}, {"limit": 1.5},
])
def test_invalid_filters_never_run_structural_analysis(parameters):
    with patch.object(comparison, "assess_mutagenicity", side_effect=AssertionError("invalid input")):
        result = comparison.build_ndsri_comparison(**parameters)
    assert result["status"] == "invalid_query" and result["records"] == []
    assert result["displayed_count"] == result["displayed_compound_count"] == 0


def test_bounded_and_empty_searches_are_not_absence_or_safety_results():
    result = comparison.build_ndsri_comparison(limit=3)
    assert result["matched_count"] == 48 and result["displayed_count"] == 3 and result["truncated"]
    empty = comparison.build_ndsri_comparison("Synthetic absent catalogue name")
    assert empty["status"] == "current" and empty["records"] == []
    assert empty["total_reference_count"] == 48 and empty["total_compound_count"] == 37
    assert empty["matched_count"] == empty["displayed_count"] == 0
    assert empty["current_review"]["status"] == "not_available"


@pytest.mark.parametrize("bacterial,carcinogenicity,expected", [
    ("positive", "positive", 1), ("positive", "not_available", 2),
    ("not_available", "not_available", 3), ("negative", "not_available", None),
    ("positive", "negative", None),
])
def test_synthetic_user_attestations_only_overlay_the_same_graph_and_authority(bacterial, carcinogenicity, expected):
    saved = package(bacterial=bacterial, carcinogenicity=carcinogenicity)
    original = deepcopy(saved)
    result = comparison.build_ndsri_comparison(current_package=saved)
    selected = next(r for r in result["records"] if r["id"] == diclofenac()["id"])
    review = selected["ich_m7"]
    assert review["review_state"] == "current" and review["candidate_class"] == expected
    assert review["final_class"] is review["adopted_ai_ng_day"] is None
    assert review["has_user_attestation"] and review["qualified_study_record_count"] == 2
    assert sum(r["ich_m7"]["review_state"] == "current" for r in result["records"]) == 1
    assert all(r["ich_m7"]["candidate_class"] is None for r in result["records"] if r is not selected)
    assert saved == original


def test_copied_derived_class_reference_values_and_matrix_are_recomputed():
    saved = package()
    saved["assessment"]["class"] = 5
    review = saved["intake_classification_review"]
    review["classification"].update(candidate_class=5, final_class=5, matrix=[])
    review["intake"]["reference"]["ai_ng_day"] = 999999
    review["intake"]["adopted_ai_ng_day"] = 999999
    result = comparison.build_ndsri_comparison("diclofenac", current_package=saved)
    fda = agency_row(result, "FDA")
    assert fda["ai_ng_day"] == 1500 and fda["potency_category"] == 5
    assert fda["ich_m7"]["candidate_class"] == 2
    assert fda["ich_m7"]["final_class"] is fda["ich_m7"]["adopted_ai_ng_day"] is None
    assert len(fda["ich_m7"]["matrix"]) == 5
    assert agency_row(result, "EMA")["ich_m7"]["review_state"] == "not_reviewed"


@pytest.mark.parametrize("damage", ["source_hash", "saved_status", "graph_binding", "request_binding", "genotox_policy", "parser_policy", "rules_policy", "dose"])
def test_stale_or_damaged_saved_review_is_withheld_only_for_its_target(damage):
    saved = package()
    a, r = saved["assessment"], saved["intake_classification_review"]
    if damage == "source_hash": r["catalogue_fingerprint"] = "0" * 64
    elif damage == "saved_status": r["status"] = "withheld"
    elif damage == "graph_binding": r["input_binding"]["graph_fingerprint"] = "0" * 64
    elif damage == "request_binding": r["request"]["input_binding"]["daily_dose_mg"] = 999
    elif damage == "genotox_policy": a["genotox_review_version"] = "obsolete"
    elif damage == "parser_policy": a["structure_audit"]["parser_policy_version"] = "obsolete"
    elif damage == "rules_policy": a["screening_inventory"]["ruleset_version"] = "obsolete"
    else: a["ttc_info"]["daily_dose_mg"] = -1
    result = comparison.build_ndsri_comparison("diclofenac", current_package=saved)
    assert agency_row(result, "FDA")["ich_m7"]["review_state"] == "withheld"
    assert agency_row(result, "FDA")["ich_m7"]["candidate_class"] is None
    assert agency_row(result, "FDA")["ich_m7"]["matrix"] == []
    assert agency_row(result, "EMA")["ich_m7"]["review_state"] == "not_reviewed"


def test_coherent_incomplete_rule_inventory_is_not_accepted_as_the_current_full_ruleset():
    saved = package()
    inventory = saved["assessment"]["screening_inventory"]
    unmatched = next(i for i, r in enumerate(inventory["rules"]) if r["match_count"] == 0)
    inventory["rules"].pop(unmatched)
    inventory["rule_count"] = inventory["executed_rule_count"] = len(inventory["rules"])
    identity = json.dumps([[r["rule_name"], r["smarts"]] for r in inventory["rules"]], ensure_ascii=False, separators=(",", ":"))
    inventory["ruleset_fingerprint"] = hashlib.sha256(identity.encode()).hexdigest()
    assert audit_rule_atoms(saved["assessment"])["status"] == "passed"
    result = comparison.build_ndsri_comparison("diclofenac", current_package=saved)
    row = agency_row(result, "FDA")
    assert row["ich_m7"]["review_state"] == "withheld" and row["ich_m7"]["candidate_class"] is None
    assert row["alerts"]["executed_rule_count"] == 20


def test_review_of_another_graph_cannot_move_to_the_current_graph_or_seed_other_rows():
    saved = package()
    other = next(r for r in load_intake_catalogue()["records"] if r.get("group") == "ndsri" and r["graph_fingerprint"] != diclofenac()["graph_fingerprint"])
    other_parent = assess_mutagenicity(other["canonical_smiles"], daily_dose_mg=10)
    saved["intake_classification_review"] = build_intake_classification_review(other_parent, saved["intake_classification_review"]["request"] | {"input_binding": {
        "canonical_smiles": other_parent["canonical_smiles"], "graph_fingerprint": other_parent["structure_audit"]["graph_fingerprint"], "daily_dose_mg": 10.0}})
    result = comparison.build_ndsri_comparison(current_package=saved)
    assert all(r["ich_m7"]["candidate_class"] is None for r in result["records"])
    assert next(r for r in result["records"] if r["id"] == diclofenac()["id"])["ich_m7"]["review_state"] == "withheld"
    assert all(r["ich_m7"]["review_state"] == "not_reviewed" for r in result["records"] if r["graph_fingerprint"] == other["graph_fingerprint"])


def test_unusable_structural_screen_has_unknown_counts_and_withheld_matrix_not_zero_alerts(monkeypatch):
    monkeypatch.setattr(comparison, "assess_mutagenicity", lambda *a, **k: {"status": "error"})
    result = comparison.build_ndsri_comparison("diclofenac")
    assert result["status"] == "current"
    for row in result["records"]:
        assert row["alerts"]["status"] == "withheld"
        assert row["alerts"]["matched_rule_count"] is row["alerts"]["matched_site_count"] is None
        assert row["ich_m7"]["review_state"] == "withheld" and row["ich_m7"]["matrix"] == []
        assert row["ich_m7"]["final_class"] is None and row["generic_ttc_withheld"] is None


def test_catalogue_change_during_build_invalidates_the_entire_comparison(monkeypatch):
    original = comparison.search_ndsri_catalogue
    calls = []

    def changing(*args, **kwargs):
        result = original(*args, **kwargs)
        calls.append(True)
        if len(calls) > 1: result["catalogue_fingerprint"] = "f" * 64
        return result

    monkeypatch.setattr(comparison, "search_ndsri_catalogue", changing)
    result = comparison.build_ndsri_comparison("diclofenac")
    assert result["status"] == "unavailable" and result["records"] == result["rule_catalogue"] == []
    assert result["displayed_count"] == result["displayed_compound_count"] == 0
    assert result["current_review"]["status"] == "withheld"
