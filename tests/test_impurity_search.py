"""Offline search/selection regression checks; no identity or safety inference."""
from copy import deepcopy
import json
import socket
import urllib.request

import pytest
import requests

from core import impurity_search
from core.compendial import PHARMACOPEIA_DB
from core.impurities import _id, build_impurity_inventory
from core.impurity_search import MAX_QUERY_LENGTH, matched_inventory, search_impurity_evidence
from core.pharmacopoeia import build_pharmacopoeial_review
from core.pharmacopoeia_sources import PARENTS
from core.structure import canonical_molecule_from_smiles


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Impurity catalogue search must never perform network lookup")
    monkeypatch.setattr(requests.sessions.Session, "request", denied)
    monkeypatch.setattr(urllib.request, "urlopen", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)


def selected_rows(match):
    return [row for row in match["inventory"]["rows"] if row["row_id"] in match["matched_row_ids"]]


@pytest.mark.parametrize("query,parent_id", [
    ("Acetaminophen", "acetaminophen"), ("paracetamol", "acetaminophen"),
    ("아세트아미노펜", "acetaminophen"), ("아스피린", "aspirin"),
    ("acetylsalicylic acid", "aspirin"), ("텔미사르탄", "telmisartan"),
    ("카페인", "caffeine"), ("Atorvastatin", "legacy:Atorvastatin"),
    ("Rosuvastatin", "legacy:Rosuvastatin"), ("Brivaracetam", "legacy:Brivaracetam"),
])
def test_controlled_parent_names_and_aliases_return_the_complete_scoped_inventory(query, parent_id):
    result = search_impurity_evidence(query)
    assert result["schema"] == "impurity-evidence-search.v1"
    assert result["query"] == query and result["query_type"] == "text"
    assert result["status"] == "matches"
    match, = result["matches"]
    assert match["parent_id"] == parent_id and match["match_basis"] == "parent"
    assert match["matched_row_ids"] == [row["row_id"] for row in match["inventory"]["rows"]]
    assert match["inventory"]["customer_sample_status"] == "not_assessed"
    assert match["inventory"]["completeness"] == "not_established"


@pytest.mark.parametrize("parent", PARENTS, ids=lambda parent: parent["id"])
def test_official_search_keeps_original_source_scopes_qualifications_and_fingerprint(parent):
    original = build_impurity_inventory(build_pharmacopoeial_review(parent["aliases"][0], parent["smiles"]))
    match, = search_impurity_evidence(parent["name"])["matches"]
    assert match["inventory"] == original
    assert match["inventory"]["inventory_fingerprint"] == original["inventory_fingerprint"]
    assert matched_inventory(match) == original


@pytest.mark.parametrize("query,parent_id,name", [
    ("p-aminophenol", "acetaminophen", "4-Aminophenol"),
    ("4-아미노페놀", "acetaminophen", "4-Aminophenol"),
    ("123-30-8", "acetaminophen", "4-Aminophenol"),
    ("살리실산", "aspirin", "Salicylic Acid"),
    ("69-72-7", "aspirin", "Salicylic Acid"),
    ("테오필린", "caffeine", "Theophylline"),
    ("1,3-dimethylxanthine", "caffeine", "Theophylline"),
    ("58-55-9", "caffeine", "Theophylline"),
    ("1693-37-4", "acetaminophen", "N-(4-hydroxyphenyl)propanamide"),
    ("519-32-4", "caffeine", "1,3,9-Trimethyl-3,9-dihydro-1H-purine-2,6-dione"),
])
def test_impurity_names_cas_and_loaded_aliases_identify_rows_without_discarding_parent_context(query, parent_id, name):
    match, = search_impurity_evidence(query)["matches"]
    assert match["parent_id"] == parent_id and match["match_basis"] == "impurity"
    row, = selected_rows(match)
    assert row["name"] == name
    assert len(match["inventory"]["rows"]) > 1
    assert row["customer_sample_status"] == "not_assessed"
    assert row["impurity_exposure"] is None
    if row["identity_candidate"]:
        assert row["identity_candidate"]["identity_verified"] is False
        assert row["identity_candidate"]["identity_source"]["full_source_accessed"] is False
        assert row["genotoxicity"]["studies"] == []


@pytest.mark.parametrize("query,equivalent", [
    ("  ＣＡＦＦＥＩＮＥ  ", "caffeine"),
    ("１２３－３０－８", "123-30-8"),
    ("  Ｐ－ＡＭＩＮＯＰＨＥＮＯＬ  ", "p-aminophenol"),
])
def test_text_normalizes_typography_case_and_outer_spaces_only(query, equivalent):
    result = search_impurity_evidence(query)
    assert result["query"] == query
    assert result["matches"] == search_impurity_evidence(equivalent)["matches"]


def test_assay_and_source_title_search_retains_actual_studies_and_their_conditions():
    assay = search_impurity_evidence("복귀돌연변이")
    assert {match["parent_id"] for match in assay["matches"]} == {"acetaminophen", "aspirin", "caffeine"}
    for match in assay["matches"]:
        assert match["match_basis"] == "impurity"
        assert all(any("복귀돌연변이" in study["assay"] for study in row["genotoxicity"]["studies"])
                   for row in selected_rows(match))
    match, = search_impurity_evidence("SCCS/1409/11")["matches"]
    row, = selected_rows(match)
    assert row["name"] == "4-Aminophenol"
    assert len(row["genotoxicity"]["studies"]) == 5
    assert all("metabolic_activation" in study and "reported_result" in study and "limitations" in study
               for study in row["genotoxicity"]["studies"])


def test_exact_source_designations_do_not_map_letters_to_other_authorities_or_invent_structures():
    match, = search_impurity_evidence("USP Acetaminophen Related Compound J RS")["matches"]
    row, = selected_rows(match)
    assert row["identity_status"] == "source_linked_candidate"
    assert row["name"] == "N-(4-chlorophenyl)acetamide"
    assert row["raw_designations"] == ["USP Acetaminophen Related Compound J RS"]
    unresolved, = search_impurity_evidence("Paracetamol impurity J CRS")["matches"]
    unresolved_row, = selected_rows(unresolved)
    assert unresolved_row["row_id"] != row["row_id"]
    assert unresolved_row["structure"]["canonical_smiles"] is None
    assert unresolved_row["identity_candidate"] is None
    assert unresolved_row["genotoxicity"]["studies"] == []


def test_missing_legacy_parent_structure_is_not_filled_by_a_name_guess():
    assert PHARMACOPEIA_DB["Rosuvastatin"]["smiles"] is None
    match, = search_impurity_evidence("Rosuvastatin")["matches"]
    assert match["inventory"]["official_sources_bound"] is False
    assert match["inventory"]["parent_context"]["input"]["canonical_smiles"] is None
    assert all(row["origin_kind"] == "legacy_local_reference" for row in match["inventory"]["rows"])


@pytest.mark.parametrize("parent", PARENTS, ids=lambda parent: parent["id"])
def test_exact_canonical_parent_smiles_returns_all_rows(parent):
    result = search_impurity_evidence(parent["smiles"], query_type="smiles")
    match = next(match for match in result["matches"] if match["parent_id"] == parent["id"])
    assert match["match_basis"] == "parent"
    assert match["matched_row_ids"] == [row["row_id"] for row in match["inventory"]["rows"]]


@pytest.mark.parametrize("smiles,parent_id,name", [
    ("Oc1ccc(N)cc1", "acetaminophen", "4-Aminophenol"),
    ("c1ccc(O)c(C(=O)O)c1", "aspirin", "Salicylic Acid"),
    ("CN1C2=C(C(=O)N(C1=O)C)NC=N2", "caffeine", "Theophylline"),
    ("CC(=O)Nc1ccc(Cl)cc1", "acetaminophen", "N-(4-chlorophenyl)acetamide"),
])
def test_alternative_smiles_spelling_matches_only_the_exact_supported_impurity_graph(smiles, parent_id, name):
    result = search_impurity_evidence(smiles, query_type="smiles")
    match, = result["matches"]
    assert match["parent_id"] == parent_id and match["match_basis"] == "impurity"
    row, = selected_rows(match)
    assert row["name"] == name
    assert row["structure"]["canonical_smiles"] == canonical_molecule_from_smiles(smiles)[1]["canonical_smiles"]
    assert not any(item["identity_status"] == "unresolved_source_item" for item in selected_rows(match))


@pytest.mark.parametrize("smiles", [
    "[Na+].O=C([O-])c1ccccc1O", "CC(=O)Oc1ccccc1C(=O)O.Cl",
    "[13CH3]n1c(=O)c2c(ncn2C)n(C)c1=O",
    PHARMACOPEIA_DB["Atorvastatin"]["smiles"].replace("C(O)", "[C@H](O)", 1),
])
def test_salts_fragments_isotopes_and_added_stereo_are_not_normalized_into_catalogue_matches(smiles):
    assert canonical_molecule_from_smiles(smiles)[1]["status"] == "passed"
    result = search_impurity_evidence(smiles, query_type="smiles")
    assert result["status"] == "not_loaded" and result["matches"] == []


def test_identity_conflicted_raw_graph_stays_unsearchable_while_its_name_and_provenance_are_retained():
    match, = search_impurity_evidence("2-Bromobutyryl chloride")["matches"]
    row, = selected_rows(match)
    assert row["identity_status"] == "identity_conflict"
    assert row["structure"]["status"] == "withheld_identity_conflict"
    assert row["structure"]["canonical_smiles"] is None
    assert row["rule_assessment"] is None
    assert row["genotoxicity"]["chemical_reference"] is None and row["genotoxicity"]["studies"] == []
    assert row["raw_source_records"][0]["smiles"] == "CCCC(=O)Cl"
    result = search_impurity_evidence("CCCC(=O)Cl", query_type="smiles")
    assert result["status"] == "not_loaded" and result["matches"] == []


def test_foreign_legacy_graph_hits_are_not_merged_into_another_parent_inventory(monkeypatch):
    original_builder = impurity_search.build_pharmacopoeial_review
    foreign = original_builder("Brivaracetam", PHARMACOPEIA_DB["Brivaracetam"]["smiles"])["legacy_local_references"]
    def with_foreign_graph_hits(name, smiles):
        report = original_builder(name, smiles)
        if name == "caffeine":
            report["legacy_local_references"].extend(deepcopy(foreign))
        return report
    monkeypatch.setattr(impurity_search, "build_pharmacopoeial_review", with_foreign_graph_hits)
    match, = search_impurity_evidence("2-Bromobutyryl chloride")["matches"]
    assert match["parent_id"] == "legacy:Brivaracetam"
    caffeine, = search_impurity_evidence("caffeine")["matches"]
    assert not any(row["origin_kind"] == "legacy_local_reference" for row in caffeine["inventory"]["rows"])


@pytest.mark.parametrize("query", ["", " ", "\u00a0"])
@pytest.mark.parametrize("query_type", ["text", "smiles"])
def test_blank_query_is_empty_without_a_negative_or_absence_conclusion(query, query_type):
    result = search_impurity_evidence(query, query_type=query_type)
    assert result["status"] == "empty" and result["matches"] == []
    assert result["automatic_external_lookup"] is False
    assert any("never absence" in limitation for limitation in result["limitations"])


@pytest.mark.parametrize("query,query_type", [
    (None, "text"), (123, "text"), ([], "text"), (b"caffeine", "text"),
    ("caffeine", None), ("caffeine", []), ("caffeine", "TEXT"), ("caffeine", "cas"),
    ("a" * (MAX_QUERY_LENGTH + 1), "text"), ("\ud800", "text"),
    ("caffeine\n", "text"), ("caffeine\t", "text"), ("caffeine\x00", "text"),
    ("caf\u200beine", "text"), ("caf\u202eeine", "text"),
    ("CCO\n", "smiles"),
])
def test_invalid_query_types_lengths_unicode_and_controls_fail_closed(query, query_type):
    result = search_impurity_evidence(query, query_type=query_type)
    assert result["status"] == "invalid_input" and result["matches"] == []
    assert result["error_code"]
    assert result["automatic_external_lookup"] is False
    json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")


@pytest.mark.parametrize("query", ["C1CC", "CCO ethanol", "*", "CCO |atomProp:0.test.value|"])
def test_invalid_or_extended_smiles_are_not_silently_repaired(query):
    result = search_impurity_evidence(query, query_type="smiles")
    assert result["status"] == "invalid_input" and result["matches"] == []


def test_boundary_length_and_unknown_queries_stay_local_and_not_loaded():
    for query, query_type in (("x" * MAX_QUERY_LENGTH, "text"), ("PRIVATE-UNLOADED-CANDIDATE", "text"), ("CCO", "smiles")):
        result = search_impurity_evidence(query, query_type=query_type)
        assert result["status"] == "not_loaded" and result["matches"] == []
        assert result["search_scope"] == "local_catalogue"
        assert result["automatic_external_lookup"] is False
        assert result["coverage"]["completeness"] == "not_established"


def test_coverage_lists_all_seven_parents_without_duplicate_telmisartan_or_live_currentness_claim():
    coverage = search_impurity_evidence("")["coverage"]
    assert coverage["parent_count"] == 7
    assert len(coverage["parent_names"]) == len(set(coverage["parent_names"])) == 7
    assert coverage["parent_names"].count("Telmisartan") == 1
    assert set(coverage["parent_ids"]) == {parent["id"] for parent in PARENTS} | {
        "legacy:Atorvastatin", "legacy:Rosuvastatin", "legacy:Brivaracetam"}
    assert coverage["source_checked_on"] == "2026-12-04"
    assert coverage["source_checked_dates"] == ["2026-12-03", "2026-12-04"]
    assert coverage["monograph_fulltext_reviewed"] is False


def test_search_response_is_deterministic_serializable_and_detached_from_sources_and_other_calls():
    original_catalogues = deepcopy((PARENTS, PHARMACOPEIA_DB))
    first = search_impurity_evidence("p-aminophenol")
    baseline = deepcopy(first)
    assert first == search_impurity_evidence("p-aminophenol")
    assert json.loads(json.dumps(first, allow_nan=False)) == first
    inventory = first["matches"][0]["inventory"]
    row = selected_rows(first["matches"][0])[0]
    row["genotoxicity"]["studies"][0]["source"]["url"] = "https://example.invalid/changed"
    row["raw_source_records"][0]["item"]["designation"] = "Changed"
    inventory["parent_context"]["input"]["compound_name"] = "Changed"
    first["coverage"]["parent_names"].clear()
    assert search_impurity_evidence("p-aminophenol") == baseline
    assert (PARENTS, PHARMACOPEIA_DB) == original_catalogues


def test_matched_inventory_detaches_and_recomputes_subset_fingerprint_without_rewriting_the_full_inventory():
    match, = search_impurity_evidence("p-aminophenol")["matches"]
    original = deepcopy(match)
    selected = matched_inventory(match)
    assert match == original
    assert len(selected["rows"]) == 1 < len(match["inventory"]["rows"])
    assert selected["source_inventory_fingerprint"] == match["inventory"]["inventory_fingerprint"]
    assert selected["inventory_fingerprint"] == _id({"parent_context": selected["parent_context"], "rows": selected["rows"]})
    assert selected["inventory_fingerprint"] != selected["source_inventory_fingerprint"]
    assert selected["rows"] == selected_rows(match)
    selected["rows"][0]["genotoxicity"]["studies"].clear()
    assert match == original


def test_parent_selection_preserves_original_fingerprint_and_never_aliases_nested_objects():
    match, = search_impurity_evidence("caffeine")["matches"]
    selected = matched_inventory(match)
    assert selected == match["inventory"]
    assert "source_inventory_fingerprint" not in selected
    selected["rows"].clear()
    assert match["inventory"]["rows"]


def test_selection_rejects_row_ids_from_another_parent_without_mutating_the_match():
    match, = search_impurity_evidence("p-aminophenol")["matches"]
    other, = search_impurity_evidence("theophylline")["matches"]
    original = deepcopy(match)
    match["matched_row_ids"] = other["matched_row_ids"]
    with pytest.raises(ValueError, match="source parent inventory"):
        matched_inventory(match)
    assert match["inventory"] == original["inventory"]


@pytest.mark.parametrize("match", [None, {}, {"match_basis": "parent", "inventory": {}},
    {"match_basis": "unknown", "inventory": {"schema": "impurity-evidence-inventory.v1"}}])
def test_invalid_selection_inputs_do_not_fabricate_an_empty_inventory(match):
    with pytest.raises(ValueError):
        matched_inventory(match)
