"""Independent comparison guards; fixtures are software attestations, not studies.

No biological predictivity, product occurrence or regulatory acceptance claim.
"""
from copy import deepcopy
import hashlib
import json

import pytest

from core import ndsri_comparison as comparison
from core import qsar_vega
from core.intake_review import build_intake_classification_review, load_intake_catalogue
from core.qsar import assess_mutagenicity
from core.structure import audit_rule_atoms


@pytest.fixture(autouse=True)
def no_network_or_model_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Comparison must not perform HTTP lookup or run a QSAR model")
    monkeypatch.setattr(qsar_vega.requests.sessions.Session, "request", forbidden)
    monkeypatch.setattr(qsar_vega, "ensure_runtime", forbidden)
    monkeypatch.setattr(qsar_vega, "run_vega", forbidden)


def source_rows():
    catalogue = load_intake_catalogue()
    assert catalogue["status"] == "current"
    return [r for r in catalogue["records"] if r.get("group") == "ndsri"]


def diclofenac(authority="EMA"):
    return next(r for r in source_rows() if r["name"] == "N-nitroso-diclofenac"
                and r["jurisdiction"] == authority)


def row_for(view, reference):
    return next(r for r in view["records"] if r["id"] == reference["id"])


def synthetic_attestation(**updates):
    request = {
        "jurisdiction": "EMA", "reviewer": "Synthetic comparison software fixture",
        "human_review_confirmed": True,
        "bacterial_result": "positive", "carcinogenicity_result": "positive",
        "bacterial_study_adequacy_confirmed": True,
        "carcinogenicity_study_adequacy_confirmed": True,
        "bacterial_source_url": "https://example.org/synthetic-bacterial-fixture",
        "carcinogenicity_source_url": "https://example.org/synthetic-carcinogenicity-fixture",
        "notes": "Synthetic logic attestation only; no original study was reviewed.",
    }
    request.update(updates)
    return request


def package(**request_updates):
    parent = assess_mutagenicity(diclofenac()["smiles"], daily_dose_mg=10)
    review = build_intake_classification_review(parent, synthetic_attestation(**request_updates))
    return {"assessment": parent, "intake_classification_review": review}


def test_real_corpus_reconciles_all_references_without_invented_review_or_probability():
    rows = source_rows()
    view = comparison.build_ndsri_comparison()
    assert view["status"] == "current"
    assert len(rows) == len(view["records"]) == 48
    assert view["total_reference_count"] == 48
    assert view["total_compound_count"] == view["displayed_compound_count"] == 37
    actual = {r["id"]: r for r in view["records"]}
    assert set(actual) == {r["id"] for r in rows}
    for source in rows:
        row = actual[source["id"]]
        for key in ("graph_fingerprint", "canonical_smiles", "jurisdiction", "ai_ng_day",
                    "source_url", "source_date", "source_section", "basis", "potency_category"):
            assert row[key] == source[key], (source["id"], key)
        assert row["alerts"]["status"] == "completed", source["id"]
        assert row["alerts"]["executed_rule_count"] == 20
        assert row["alerts"]["matched_rule_count"] >= 1
        assert row["generic_ttc_withheld"] is True
        assert row["statistical_model_status"] == "not_performed"
        review = row["ich_m7"]
        assert review["review_state"] == "not_reviewed"
        assert review["candidate_class"] is review["final_class"] is None
        assert review["adopted_ai_ng_day"] is None
        assert review["source"] == "default_unreviewed"
        assert not any(m["class"] in {4, 5} and m["status"] == "supported_review_path"
                       for m in review["matrix"])
        assert not {"risk_score", "toxicity_probability", "safety_probability", "confidence_percent"}.intersection(row)
    json.dumps(view, allow_nan=False)


def test_same_graph_keeps_authorities_values_and_cpca_separate_from_ich_class():
    view = comparison.build_ndsri_comparison("diclofenac")
    assert len(view["records"]) == 2 and view["displayed_compound_count"] == 1
    ema, fda = (row_for(view, diclofenac(authority)) for authority in ("EMA", "FDA"))
    assert ema["graph_fingerprint"] == fda["graph_fingerprint"]
    assert ema["ai_ng_day"] == 78000.0 and fda["ai_ng_day"] == 1500.0
    assert ema["potency_category"] is None and fda["potency_category"] == 5
    assert ema["ich_m7"]["candidate_class"] is fda["ich_m7"]["candidate_class"] is None
    assert ema["ich_m7"]["final_class"] is fda["ich_m7"]["final_class"] is None


def test_one_current_attestation_is_bound_to_one_graph_and_one_authority():
    p = package()
    before = deepcopy(p)
    assert p["intake_classification_review"]["classification"]["candidate_class"] == 1
    view = comparison.build_ndsri_comparison(current_package=p)
    ema = row_for(view, diclofenac("EMA"))
    assert ema["ich_m7"]["review_state"] == "current"
    assert ema["ich_m7"]["source"] == "current_package_attestation"
    assert ema["ich_m7"]["candidate_class"] == 1
    assert ema["ich_m7"]["has_user_attestation"] is True
    assert ema["ich_m7"]["qualified_study_record_count"] == 2
    assert all(e["provenance"] == "user_attested_not_independently_verified"
               for e in ema["ich_m7"]["evidence"])
    assert ema["ich_m7"]["final_class"] is ema["ich_m7"]["adopted_ai_ng_day"] is None
    others = [r for r in view["records"] if r["id"] != ema["id"]]
    assert len(others) == 47
    assert all(r["ich_m7"]["review_state"] == "not_reviewed" for r in others)
    assert all(r["ich_m7"]["candidate_class"] is None for r in others)
    assert p == before


def test_copied_classes_limits_and_matrix_do_not_replace_fresh_review():
    p = package()
    saved = p["intake_classification_review"]
    saved["classification"].update(candidate_class=5, final_class=5, matrix=[], gaps=[])
    saved["intake"].update(adopted_ai_ng_day=999999, ratio=0, exposure_ng_day=0)
    saved["intake"]["reference"]["ai_ng_day"] = 999999
    view = comparison.build_ndsri_comparison(current_package=p)
    row = row_for(view, diclofenac())
    assert row["ai_ng_day"] == 78000.0
    assert row["ich_m7"]["candidate_class"] == 1
    assert row["ich_m7"]["final_class"] is row["ich_m7"]["adopted_ai_ng_day"] is None
    assert row["ich_m7"]["matrix"]
    assert all(r["statistical_model_status"] == "not_performed" for r in view["records"])


def test_unqualified_positive_entries_are_not_reviewed_study_evidence():
    p = package(human_review_confirmed=False, reviewer="", bacterial_study_adequacy_confirmed=False,
                carcinogenicity_study_adequacy_confirmed=False)
    p["intake_classification_review"]["classification"]["candidate_class"] = 1
    row = row_for(comparison.build_ndsri_comparison(current_package=p), diclofenac())
    assert row["ich_m7"]["candidate_class"] is None
    assert not any(e.get("qualified") for e in row["ich_m7"]["evidence"])


@pytest.mark.parametrize("damage", ["catalogue", "review_version", "binding", "dose", "policy"])
def test_stale_or_unbound_review_is_not_spread_to_other_source_records(damage):
    p = package()
    r = p["intake_classification_review"]
    if damage == "catalogue": r["catalogue_fingerprint"] = "0" * 64
    elif damage == "review_version": r["version"] = "superseded-test-version"
    elif damage == "binding": r["input_binding"]["graph_fingerprint"] = "f" * 64
    elif damage == "dose": p["assessment"]["ttc_info"]["daily_dose_mg"] = 20
    else: p["assessment"]["genotox_review_version"] = "superseded-test-policy"
    view = comparison.build_ndsri_comparison(current_package=p)
    assert row_for(view, diclofenac())["ich_m7"]["review_state"] == "withheld"
    assert all(r["ich_m7"]["candidate_class"] is None for r in view["records"])
    assert row_for(view, diclofenac("FDA"))["ich_m7"]["review_state"] == "not_reviewed"


def test_coherent_stored_rule_subset_does_not_claim_current_policy_overlay():
    p = package()
    inventory = p["assessment"]["screening_inventory"]
    remove = next(n for n, r in enumerate(inventory["rules"]) if r["match_count"] == 0)
    inventory["rules"] = [r for n, r in enumerate(inventory["rules"]) if n != remove]
    inventory["rule_count"] = inventory["executed_rule_count"] = len(inventory["rules"])
    identity = json.dumps([[r["rule_name"], r["smarts"]] for r in inventory["rules"]],
                          ensure_ascii=False, separators=(",", ":"))
    inventory["ruleset_fingerprint"] = hashlib.sha256(identity.encode()).hexdigest()
    assert audit_rule_atoms(p["assessment"])["status"] == "passed"
    view = comparison.build_ndsri_comparison(current_package=p)
    row = row_for(view, diclofenac())
    assert row["alerts"]["executed_rule_count"] == 20
    assert row["ich_m7"]["review_state"] == "withheld"
    assert row["ich_m7"]["candidate_class"] is None


def test_forged_model_result_is_not_executed_or_adopted_by_comparison():
    p = package(bacterial_result="negative", carcinogenicity_result="not_available")
    p["assessment"]["statistical_model"].update(run_status="completed", prediction="negative", confidence=1.0)
    p["intake_classification_review"]["classification"]["candidate_class"] = 5
    view = comparison.build_ndsri_comparison(current_package=p)
    assert all(r["statistical_model_status"] == "not_performed" for r in view["records"])
    assert all(r["ich_m7"]["candidate_class"] != 5 for r in view["records"])
    assert all(r["ich_m7"]["final_class"] is None for r in view["records"])


def test_ema_review_is_not_transferred_to_same_graph_under_fda_filter():
    view = comparison.build_ndsri_comparison("diclofenac", "FDA", current_package=package())
    assert len(view["records"]) == 1
    row = view["records"][0]
    assert row["jurisdiction"] == "FDA" and row["ai_ng_day"] == 1500.0
    assert row["ich_m7"]["review_state"] == "not_reviewed"
    assert row["ich_m7"]["candidate_class"] is None


@pytest.mark.parametrize("bad", ["not-a-package", {"assessment": None},
                                 {"intake_classification_review": True}])
def test_malformed_current_package_cannot_make_a_source_review_complete(bad):
    view = comparison.build_ndsri_comparison(current_package=bad)
    assert view["status"] == "current"
    assert all(r["ich_m7"]["candidate_class"] is r["ich_m7"]["final_class"] is None
               for r in view["records"])
    assert not any(r["ich_m7"]["source"] == "current_package_attestation"
                   and r["ich_m7"]["review_state"] == "current" for r in view["records"])


def test_output_mutation_and_truncation_do_not_change_sources_or_hidden_counts():
    before = deepcopy(source_rows())
    bounded = comparison.build_ndsri_comparison(limit=2)
    assert bounded["matched_count"] == 48 and bounded["displayed_count"] == 2
    assert bounded["truncated"] is True
    bounded["records"][0]["ai_ng_day"] = 0
    bounded["records"][0]["ich_m7"]["final_class"] = 5
    fresh = comparison.build_ndsri_comparison()
    assert all(r["ai_ng_day"] > 0 and r["ich_m7"]["final_class"] is None for r in fresh["records"])
    assert source_rows() == before


def test_failed_structural_execution_remains_unknown_instead_of_zero_matches(monkeypatch):
    def unavailable(*args, **kwargs):
        return {"status": "error", "structural_explanation": "Synthetic unavailable execution"}
    monkeypatch.setattr(comparison, "assess_mutagenicity", unavailable)
    view = comparison.build_ndsri_comparison("diclofenac")
    assert len(view["records"]) == 2
    for row in view["records"]:
        assert row["ai_ng_day"] == {"EMA": 78000.0, "FDA": 1500.0}[row["jurisdiction"]]
        assert row["alerts"]["status"] == "withheld"
        assert row["alerts"]["matched_rule_count"] is row["alerts"]["matched_site_count"] is None
        assert row["generic_ttc_withheld"] is None
        assert row["ich_m7"]["review_state"] == "withheld"
        assert row["ich_m7"]["candidate_class"] is row["ich_m7"]["final_class"] is None


def test_graphics_preserve_48_reference_points_and_unreviewed_ich_missingness():
    from presentation.ndsri_comparison import build_ndsri_comparison_visuals, comparison_ai_chart
    view = build_ndsri_comparison_visuals(locale="en")
    expected = {r["id"]: r for r in source_rows()}
    assert len(view["ai_points"]) == 48 and len(view["compounds"]) == 37
    for point in view["ai_points"]:
        source = expected[point["reference_id"]]
        assert point["authority"] == source["jurisdiction"]
        assert point["ai_ng_day"] == source["ai_ng_day"]
        assert point["source_url"] == source["source_url"]
        assert point["source_date"] == source["source_date"]
    assert len(view["ich_cells"]) == 48 * 7
    assert all(r["state"] == "not_reviewed" for r in view["ich_cells"] if r["lane"] in {"C1", "C2", "C3", "C4", "C5"})
    assert all(r["met_count"] is r["missing_count"] is None for r in view["ich_cells"])
    assert all(r["final"] == "Unassigned" for r in view["ich_cells"])
    spec = comparison_ai_chart(view).to_dict()
    assert spec["encoding"]["x"]["scale"] == {"type": "log", "zero": False}
    assert "ng/day" in spec["encoding"]["x"]["title"]


def test_graphics_do_not_turn_cpca5_or_copied_final5_into_an_ich_result():
    from presentation.ndsri_comparison import build_ndsri_comparison_visuals, comparison_dashboard_chart
    p = package()
    p["intake_classification_review"]["classification"]["final_class"] = 5
    view = build_ndsri_comparison_visuals("diclofenac", current_package=p, locale="en")
    fda = next(r for r in view["ai_points"] if r["authority"] == "FDA")
    assert fda["cpca_category"] == "5" and fda["ai_ng_day"] == 1500.0
    assert all(r["final"] == "Unassigned" for r in view["ich_cells"])
    assert all(r["state"] == "not_reviewed" for r in view["ich_cells"]
               if r["authority"] == "FDA" and r["lane"] in {"C1", "C2", "C3", "C4", "C5"})
    assert all(r["candidate"] == "Class 1" for r in view["ich_cells"] if r["authority"] == "EMA")
    spec = comparison_dashboard_chart(view).to_dict()
    assert spec["resolve"]["scale"]["y"] == "shared"
    assert spec["resolve"]["scale"]["color"] == "independent"
    json.dumps(spec, allow_nan=False)


def test_visual_missing_ai_and_failed_alerts_are_not_plotted_as_zero(monkeypatch):
    from importlib import import_module
    from presentation.ndsri_comparison import build_ndsri_comparison_visuals, comparison_ai_chart
    # AppTest's deployment bootstrap can replace modules after collection.
    # Patch the same current provider that the visual builder freshly imports.
    current_comparison = import_module("core.ndsri_comparison")
    snapshot = current_comparison.build_ndsri_comparison("diclofenac")
    ema = row_for(snapshot, diclofenac())
    ema["ai_ng_day"] = None
    ema["ai_reference_status"] = "withheld_ambiguous_reference"
    for row in snapshot["records"]:
        row["alerts"].update(status="withheld", matched_rule_count=None, matched_site_count=None, rules=[])
    monkeypatch.setattr(current_comparison, "build_ndsri_comparison", lambda *a, **k: deepcopy(snapshot))
    view = build_ndsri_comparison_visuals("diclofenac", locale="en")
    held = next(p for p in view["ai_points"] if p["authority"] == "EMA")
    assert held["ai_ng_day"] is None and held["value_status"] == "withheld"
    assert all(c["state"] == "withheld" and c["matched_rule_count"] is None for c in view["alert_cells"])
    spec = comparison_ai_chart(view).to_dict()
    assert any(layer.get("mark", {}).get("text") == "—" for layer in spec["layer"])
    datasets = [r for values in spec["datasets"].values() for r in values]
    assert all(r["ai_ng_day"] is None or r["ai_ng_day"] > 0 for r in datasets)
