"""NDSRI source/selection guards, not potency or biological validation.

Synthetic rows exercise software boundaries, not real regulator decisions.
Published values remain references, not project AI adoption or occurrence.
"""
from collections import Counter
from copy import deepcopy
import hashlib
import json

import pytest
from rdkit import Chem

from core import intake_review as intake
from core import ndsri_catalogue as browser
from core import qsar_vega
from core.identity import LOOKUP_REVIEW_VERSION
from core.nitrosamine import review_nitrosamine_context
from core.qsar import assess_mutagenicity
from core.structure import canonical_molecule_from_smiles


@pytest.fixture(autouse=True)
def no_external_lookup_or_model_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Browsing/selection must not fetch identity data or execute QSAR")
    monkeypatch.setattr(qsar_vega.requests.sessions.Session, "request", forbidden)
    monkeypatch.setattr(qsar_vega, "run_vega", forbidden)
    monkeypatch.setattr(qsar_vega, "ensure_runtime", forbidden)


def synthetic_row(identifier="synthetic-ndsri-one", smiles="CN(N=O)CCCc1ccccc1", **updates):
    _, audit = canonical_molecule_from_smiles(smiles)
    assert audit["status"] == "passed"
    row = {
        "id": identifier, "compound_id": identifier, "name": "N-nitroso SyntheticParent",
        "cas": "Not reported (synthetic fixture)", "smiles": smiles,
        "canonical_smiles": audit["canonical_smiles"], "graph_fingerprint": audit["graph_fingerprint"],
        "jurisdiction": "EMA", "group": "ndsri", "ai_ng_day": 100.0,
        "basis": "cpca", "potency_category": 2,
        "source_url": "https://www.ema.europa.eu/synthetic-test-locator",
        "source_section": "Synthetic guard-test row, not a reviewed source", "source_date": "2026-10-13",
        "retrieved_on": "2026-12-31", "limitations": ["Synthetic software fixture only"],
        "intake_context": "lifetime_reference", "automatic_product_applicability_established": False,
        "limit_is_published_not_app_derived": True, "cpca_performed_by_app": False,
        "original_toxicology_studies_independently_reviewed": False,
    }
    row.update(updates)
    return row


def use_rows(monkeypatch, rows):
    payload = json.dumps(rows, sort_keys=True).encode()
    catalogue = {"status": "current", "version": "synthetic-ndsri-test.v1", "snapshot_date": "2026-12-31",
                 "fingerprint": hashlib.sha256(payload).hexdigest(), "records": deepcopy(rows)}
    monkeypatch.setattr(browser, "load_intake_catalogue", lambda: deepcopy(catalogue))
    monkeypatch.setattr(intake, "load_intake_catalogue", lambda: deepcopy(catalogue))
    return catalogue


def search_and_select(row_id=None, **filters):
    snapshot = browser.search_ndsri_catalogue(**filters)
    assert snapshot["status"] == "current"
    chosen = row_id or snapshot["items"][0]["id"]
    return snapshot, browser.resolve_ndsri_selection(snapshot, chosen)


def test_expansion_has_many_explicit_ndsris_and_preserves_original_twelve_ids():
    catalogue = intake.load_intake_catalogue()
    assert catalogue["status"] == "current"
    ndsris = [row for row in catalogue["records"] if row.get("group") == "ndsri"]
    assert len(catalogue["records"]) >= 100
    assert ndsris and len({row["graph_fingerprint"] for row in ndsris}) > 1
    ids = {row["id"] for row in catalogue["records"]}
    for compound in ("ndma", "ndea", "nmba", "nmpa", "nipea", "ndipa"):
        for authority in ("fda", "ema"):
            assert f"{authority}-{compound}-lifetime-2026-12-31" in ids
    assert all(row.get("group") == "ndsri" for row in browser.search_ndsri_catalogue()["items"])


def test_default_browser_counts_and_bounded_display_are_records_not_risk():
    catalogue = intake.load_intake_catalogue()
    snapshot = browser.search_ndsri_catalogue()
    expected = [row for row in catalogue["records"] if row.get("group") == "ndsri"]
    assert snapshot["schema"] == browser.SCHEMA and snapshot["status"] == "current"
    assert snapshot["catalogue_fingerprint"] == catalogue["fingerprint"]
    assert snapshot["total_reference_count"] == len(catalogue["records"])
    assert snapshot["total_compound_count"] == len({row["graph_fingerprint"] for row in catalogue["records"]})
    assert snapshot["ndsri_reference_count"] == snapshot["matched_count"] == len(expected)
    assert snapshot["ndsri_compound_count"] == len({row["graph_fingerprint"] for row in expected})
    assert snapshot["displayed_count"] == len(snapshot["items"]) == min(25, len(expected))
    assert snapshot["truncated"] == (len(expected) > 25)
    assert snapshot["authority_counts"] == dict(Counter(row["jurisdiction"] for row in catalogue["records"]))


def test_all_expanded_rows_retain_positive_ng_values_exact_graphs_and_source_metadata():
    for row in intake.load_intake_catalogue()["records"]:
        _, audit = canonical_molecule_from_smiles(row["smiles"])
        assert audit["status"] == "passed", row["id"]
        assert audit["canonical_smiles"] == row["canonical_smiles"], row["id"]
        assert audit["graph_fingerprint"] == row["graph_fingerprint"], row["id"]
        assert row["ai_ng_day"] > 0 and not isinstance(row["ai_ng_day"], bool), row["id"]
        assert row["source_url"].startswith("https://"), row["id"]
        assert row["source_section"] and row["source_date"] and row["retrieved_on"], row["id"]
        for field in ("cpca_performed_by_app", "automatic_product_applicability_established",
                      "original_toxicology_studies_independently_reviewed"):
            assert row.get(field) is False, (row["id"], field)


@pytest.mark.parametrize("authority", ["FDA", "EMA"])
def test_authority_filter_keeps_ai_records_separate(authority):
    result = browser.search_ndsri_catalogue(jurisdiction=authority, limit=50)
    assert result["status"] == "current" and result["items"]
    assert all(row["jurisdiction"] == authority for row in result["items"])
    assert result["displayed_count"] <= 50


@pytest.mark.parametrize("query", ["NDMA", "62-75-9", "N-nitrosodimethylamine"])
def test_all_group_search_preserves_original_ndma_values_and_ids(query):
    result = browser.search_ndsri_catalogue(query, ndsri_only=False)
    hits = [row for row in result["items"] if row["id"] in {
        "fda-ndma-lifetime-2026-12-31", "ema-ndma-lifetime-2026-12-31"}]
    assert len(hits) == 2
    assert {row["ai_ng_day"] for row in hits} == {96.0}
    assert {row["jurisdiction"] for row in hits} == {"FDA", "EMA"}


def test_case_space_synonym_and_explicit_parent_search_remain_local(monkeypatch):
    row = synthetic_row(api_parent="Declared Parent", synonyms=["Source Alias"], source_api="Official API form")
    use_rows(monkeypatch, [row])
    for query in ("  source  ALIAS ", "declared parent", "official api form"):
        result = browser.search_ndsri_catalogue(query)
        assert result["matched_count"] == 1 and result["items"][0]["id"] == row["id"]
    assert browser.search_ndsri_catalogue("unrelated parent")["matched_count"] == 0


def test_missing_parent_metadata_is_not_inferred_from_a_name(monkeypatch):
    use_rows(monkeypatch, [synthetic_row(name="N-nitroso NameThatLooksLikeAnAPI")])
    _, resolved = search_and_select()
    candidate = browser.candidate_from_catalogue_record(resolved)
    assert candidate is not None
    for key in ("api_parent", "api_parents", "source_api"):
        assert key not in resolved and key not in candidate["catalogue_reference"]


def test_distinct_nitrosation_positions_keep_distinct_graphs_and_values(monkeypatch):
    rows = [
        synthetic_row("synthetic-position-1", "CN(N=O)CCNCC", name="N-nitroso SyntheticParent-1", api_parent="SharedAPI", ai_ng_day=100),
        synthetic_row("synthetic-position-2", "CNCCN(N=O)CC", name="N-nitroso SyntheticParent-2", api_parent="SharedAPI", ai_ng_day=400),
    ]
    assert rows[0]["graph_fingerprint"] != rows[1]["graph_fingerprint"]
    use_rows(monkeypatch, rows)
    snapshot = browser.search_ndsri_catalogue("SharedAPI")
    assert snapshot["matched_count"] == 2
    selected = [browser.resolve_ndsri_selection(snapshot, row["id"]) for row in rows]
    assert [row["ai_ng_day"] for row in selected] == [100, 400]
    assert [row["name"] for row in selected] == [row["name"] for row in rows]


@pytest.mark.parametrize("parameters", [
    {"query": None}, {"query": []}, {"query": "x" * 121},
    {"jurisdiction": "JP"}, {"jurisdiction": []},
    {"ndsri_only": 1}, {"ndsri_only": None},
    {"limit": True}, {"limit": 0}, {"limit": -1}, {"limit": 51}, {"limit": 1.5},
])
def test_invalid_query_types_limits_or_authorities_return_no_selectable_rows(parameters):
    result = browser.search_ndsri_catalogue(**parameters)
    assert result["status"] == "invalid_query"
    assert result["items"] == [] and result["matched_count"] == result["displayed_count"] == 0


def test_off_page_ids_cannot_be_resolved_without_being_displayed(monkeypatch):
    rows = [synthetic_row("synthetic-a", name="A source"),
            synthetic_row("synthetic-b", "CCN(N=O)CCCc1ccccc1", name="B source")]
    use_rows(monkeypatch, rows)
    snapshot = browser.search_ndsri_catalogue(limit=1)
    assert snapshot["matched_count"] == 2 and snapshot["displayed_count"] == 1 and snapshot["truncated"]
    assert browser.resolve_ndsri_selection(snapshot, "synthetic-a") is not None
    assert browser.resolve_ndsri_selection(snapshot, "synthetic-b") is None


def test_forged_display_values_cannot_change_resolved_source(monkeypatch):
    row = synthetic_row()
    use_rows(monkeypatch, [row])
    snapshot = browser.search_ndsri_catalogue()
    original = deepcopy(snapshot)
    snapshot["items"][0].update(ai_ng_day=999999, smiles="CCO", name="Forged safety claim", selection_allowed=False)
    snapshot["matched_count"] = 999999
    resolved = browser.resolve_ndsri_selection(snapshot, row["id"])
    assert resolved["ai_ng_day"] == row["ai_ng_day"]
    assert resolved["smiles"] == row["smiles"] and resolved["name"] == row["name"]
    assert resolved["selection_allowed"] is True
    assert browser.search_ndsri_catalogue() == original


@pytest.mark.parametrize("damage", ["schema", "status", "fingerprint", "no_query", "foreign_filter", "foreign_id"])
def test_selection_rejects_stale_snapshots_and_off_filter_ids(monkeypatch, damage):
    row = synthetic_row()
    use_rows(monkeypatch, [row])
    snapshot = browser.search_ndsri_catalogue()
    identifier = row["id"]
    if damage == "schema": snapshot["schema"] = "old"
    elif damage == "status": snapshot["status"] = "unavailable"
    elif damage == "fingerprint": snapshot["catalogue_fingerprint"] = "f" * 64
    elif damage == "no_query": snapshot.pop("query")
    elif damage == "foreign_filter": snapshot["query"]["jurisdiction"] = "FDA"
    else: identifier = "not-a-loaded-source-row"
    assert browser.resolve_ndsri_selection(snapshot, identifier) is None


@pytest.mark.parametrize("ai_values", [(100, 100), (100, 400)])
def test_ambiguous_same_authority_graph_is_not_merged_or_minimum_selected(monkeypatch, ai_values):
    rows = [synthetic_row("synthetic-a", ai_ng_day=ai_values[0]),
            synthetic_row("synthetic-b", ai_ng_day=ai_values[1])]
    use_rows(monkeypatch, rows)
    snapshot = browser.search_ndsri_catalogue()
    assert snapshot["matched_count"] == 2
    assert all(row["selection_allowed"] is False for row in snapshot["items"])
    for row in snapshot["items"]:
        assert browser.resolve_ndsri_selection(snapshot, row["id"]) is None
        assert browser.candidate_from_catalogue_record({**row, "catalogue_fingerprint": snapshot["catalogue_fingerprint"]}) is None
    parent = assess_mutagenicity(rows[0]["smiles"], daily_dose_mg=100)
    review = intake.build_intake_classification_review(parent, {"jurisdiction": "EMA",
        "concentration_ppm": 1, "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    assert review["intake"]["reference"] is review["intake"]["ratio"] is None
    assert review["intake"]["status"] == "withheld"


def test_same_graph_in_two_authorities_is_separately_selectable(monkeypatch):
    rows = [synthetic_row("synthetic-ema", jurisdiction="EMA", ai_ng_day=100),
            synthetic_row("synthetic-fda", jurisdiction="FDA", ai_ng_day=400)]
    use_rows(monkeypatch, rows)
    snapshot = browser.search_ndsri_catalogue()
    assert all(row["selection_allowed"] for row in snapshot["items"])
    assert snapshot["total_compound_count"] == 1 and snapshot["total_reference_count"] == 2
    for row in rows:
        resolved = browser.resolve_ndsri_selection(snapshot, row["id"])
        assert resolved["jurisdiction"] == row["jurisdiction"] and resolved["ai_ng_day"] == row["ai_ng_day"]


def test_real_diclofenac_reference_difference_is_kept_through_selection_and_intake():
    graphs = set()
    for authority, expected in (("EMA", 78000), ("FDA", 1500)):
        snapshot = browser.search_ndsri_catalogue("diclofenac", jurisdiction=authority)
        row = next(item for item in snapshot["items"] if item["name"] == "N-nitroso-diclofenac")
        resolved = browser.resolve_ndsri_selection(snapshot, row["id"])
        candidate = browser.candidate_from_catalogue_record(resolved)
        assert candidate is not None
        graphs.add(candidate["structure_audit"]["graph_fingerprint"])
        review = intake.build_intake_classification_review(assess_mutagenicity(candidate["smiles"]),
            {"jurisdiction": authority})
        assert review["intake"]["reference"]["id"] == resolved["id"]
        assert review["intake"]["reference"]["ai_ng_day"] == expected
        assert review["intake"]["adopted_ai_ng_day"] is None
    assert len(graphs) == 1


def test_candidate_uses_fresh_source_not_copied_fields(monkeypatch):
    row = synthetic_row()
    use_rows(monkeypatch, [row])
    _, resolved = search_and_select()
    resolved.update(smiles="CCO", name="Forged substance", ai_ng_day=1500, source_url="https://example.org/foreign")
    candidate = browser.candidate_from_catalogue_record(resolved)
    assert candidate["name"] == row["name"] and candidate["raw_provider_smiles"] == row["smiles"]
    assert candidate["catalogue_reference"]["ai_ng_day"] == row["ai_ng_day"]
    assert candidate["lookup_review_version"] == LOOKUP_REVIEW_VERSION
    assert candidate["provenance"]["record_id"] == row["id"]
    assert candidate["identity_verified"] is False
    assert candidate["structure_audit"]["graph_fingerprint"] == row["graph_fingerprint"]


@pytest.mark.parametrize("damage", ["fingerprint", "id", "no_fingerprint", "wrong_type"])
def test_candidate_rejects_missing_or_stale_source_binding(monkeypatch, damage):
    use_rows(monkeypatch, [synthetic_row()])
    _, resolved = search_and_select()
    if damage == "fingerprint": resolved["catalogue_fingerprint"] = "foreign"
    elif damage == "id": resolved["id"] = "foreign"
    elif damage == "no_fingerprint": resolved.pop("catalogue_fingerprint")
    else: resolved = []
    assert browser.candidate_from_catalogue_record(resolved) is None


@pytest.mark.parametrize("variant", ["isotope", "salt", "opposite_stereo", "unspecified_stereo"])
def test_source_ai_is_not_borrowed_across_isotopes_salts_or_stereochemistry(monkeypatch, variant):
    row = synthetic_row(smiles="C[C@H](F)N(C)N=O")
    use_rows(monkeypatch, [row])
    if variant == "isotope": smiles = "[13CH3][C@H](F)N(C)N=O"
    elif variant == "salt": smiles = row["smiles"] + ".[Na+]"
    elif variant == "opposite_stereo": smiles = row["smiles"].replace("@", "@@")
    else:
        molecule = Chem.MolFromSmiles(row["smiles"])
        Chem.RemoveStereochemistry(molecule)
        smiles = Chem.MolToSmiles(molecule)
    current = assess_mutagenicity(smiles)
    assert current["canonical_smiles"] != row["canonical_smiles"]
    review = intake.build_intake_classification_review(current, {"jurisdiction": "EMA"})
    assert review["intake"]["reference"] is None and review["intake"]["matched_references"] == []
    assert review["intake"]["ratio"] is None


def test_exact_ndsri_match_does_not_adopt_ai_or_class(monkeypatch):
    row = synthetic_row(smiles="C[C@H](F)N(C)N=O")
    use_rows(monkeypatch, [row])
    review = intake.build_intake_classification_review(assess_mutagenicity(row["smiles"]), {"jurisdiction": "EMA"})
    assert review["intake"]["reference"]["id"] == row["id"]
    assert review["intake"]["reference"]["ai_ng_day"] == 100
    assert review["intake"]["adopted_ai_ng_day"] is None and review["classification"]["final_class"] is None


def test_cached_catalogue_and_nested_search_results_are_detached():
    first = intake.load_intake_catalogue()
    expected = deepcopy(first)
    first["records"][0]["name"] = "Caller mutation"
    first["records"][0]["limitations"].clear()
    assert intake.load_intake_catalogue() == expected
    snapshot = browser.search_ndsri_catalogue()
    original = deepcopy(snapshot)
    snapshot["items"][0]["limitations"].clear()
    snapshot["items"][0]["ai_ng_day"] = 0
    assert browser.search_ndsri_catalogue() == original


def test_changed_source_bytes_invalidate_cache_snapshots_and_candidates(tmp_path, monkeypatch):
    path = tmp_path / "catalogue.json"
    original_bytes = intake.CATALOGUE_PATH.read_bytes()
    path.write_bytes(original_bytes)
    monkeypatch.setattr(intake, "CATALOGUE_PATH", path)
    snapshot = browser.search_ndsri_catalogue("NDMA", ndsri_only=False)
    record = browser.resolve_ndsri_selection(snapshot, "ema-ndma-lifetime-2026-12-31")
    assert record is not None
    path.write_bytes(original_bytes + b"\n ")
    fresh = browser.search_ndsri_catalogue("NDMA", ndsri_only=False)
    assert fresh["catalogue_fingerprint"] != snapshot["catalogue_fingerprint"]
    assert browser.resolve_ndsri_selection(snapshot, record["id"]) is None
    assert browser.candidate_from_catalogue_record(record) is None


def test_unavailable_catalogue_is_not_an_empty_negative_finding(monkeypatch):
    missing = {"status": "unavailable", "version": None, "snapshot_date": None, "fingerprint": None, "records": []}
    monkeypatch.setattr(browser, "load_intake_catalogue", lambda: deepcopy(missing))
    result = browser.search_ndsri_catalogue()
    assert result["status"] == "unavailable" and result["items"] == []
    assert browser.resolve_ndsri_selection(result, "anything") is None
    assert browser.candidate_from_catalogue_record({"id": "anything", "catalogue_fingerprint": None}) is None


def test_every_loaded_source_graph_keeps_n_nitroso_ttc_and_class_five_guards():
    """Exhaustive technical pattern/graph consistency, not mutagenicity validation."""
    rows = intake.load_intake_catalogue()["records"]
    assert rows and any(row.get("group") == "ndsri" for row in rows)
    assessments = {}
    for row in rows:
        fingerprint = row["graph_fingerprint"]
        if fingerprint not in assessments:
            parent = assess_mutagenicity(row["smiles"], daily_dose_mg=10)
            context = review_nitrosamine_context(row["smiles"])
            request = {"reviewer": "Synthetic negative-evidence gate fixture", "human_review_confirmed": True,
                "bacterial_result": "negative", "bacterial_study_adequacy_confirmed": True,
                "bacterial_source_url": "https://example.org/synthetic-not-a-study"}
            review = intake.build_intake_classification_review(parent, request)
            assessments[fingerprint] = (parent, context, review)
        parent, context, review = assessments[fingerprint]
        assert parent["status"] != "error", row["id"]
        assert context["n_nitroso_sites"], (row["id"], row["smiles"])
        assert context["generic_ttc_withheld"] is True, row["id"]
        assert parent["ttc_info"]["limit_ug_day"] is None, row["id"]
        assert parent["ttc_info"]["limit_ppm_unrounded"] is None, row["id"]
        assert review["classification"]["candidate_class"] is None, row["id"]
        path = next(item for item in review["classification"]["matrix"] if item["class"] == 5)
        assert path["status"] == "blocked_scope", row["id"]
        assert review["classification"]["final_class"] is None, row["id"]
        assert review["intake"]["adopted_ai_ng_day"] is None, row["id"]
