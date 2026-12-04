"""Impurity source occurrences, candidate graphs and studies retain their scope."""
from copy import deepcopy
import json
import re
import socket
import urllib.request

import pytest
import requests

from core import genotoxicity
from core.compendial import PHARMACOPEIA_DB
from core.degradation import _known_product_result
from core.genotoxicity import get_genotoxicity_evidence
from core.genotoxicity_sources import CHEMICAL_REFERENCES
from core.impurities import build_impurity_inventory, impurity_inventory_text
from core.pharmacopoeia import build_pharmacopoeial_review
from core.pharmacopoeia_sources import PARENTS
from core.structure import audit_rule_atoms, canonical_molecule_from_smiles


APAP = "CC(=O)Nc1ccc(O)cc1"
FOUR_AP = "Nc1ccc(O)cc1"
SALICYLIC_ACID = "O=C(O)c1ccccc1O"
THEOPHYLLINE = "Cn1c(=O)c2[nH]cnc2n(C)c1=O"
NITRO = "O=[N+]([O-])c1ccccc1"


def parent_review(parent_id="acetaminophen"):
    parent = next(row for row in PARENTS if row["id"] == parent_id)
    return build_pharmacopoeial_review(parent["aliases"][0], parent["smiles"])


def named_row(inventory, name):
    return next(row for row in inventory["rows"] if row["name"] == name)


@pytest.mark.parametrize("smiles,chemical_id,count", [
    (FOUR_AP, "4-aminophenol", 5),
    (SALICYLIC_ACID, "salicylic-acid", 5),
    (THEOPHYLLINE, "theophylline", 6),
])
def test_exact_reference_graphs_load_scoped_studies_without_an_overall_safety_decision(smiles, chemical_id, count):
    evidence = get_genotoxicity_evidence(smiles)
    assert evidence["coverage_status"] == "source_records_loaded"
    assert evidence["chemical_reference"]["chemical_id"] == chemical_id
    assert evidence["chemical_reference"]["identity_verified"] is False
    assert len(evidence["studies"]) == count
    assert all(study["chemical_id"] == chemical_id for study in evidence["studies"])
    assert all(study["source"]["original_study_reviewed"] is False for study in evidence["studies"])
    assert evidence["overall_genotoxicity_conclusion"] is None
    assert evidence["ich_m7_class"] is evidence["acceptable_intake"] is None
    assert evidence["customer_sample_observation"] == "not_assessed"
    assert evidence["original_studies_independently_reviewed"] is False


@pytest.mark.parametrize("smiles", [
    FOUR_AP + ".[Cl-]", "[15NH2]c1ccc(O)cc1", "Nc1ccccc1O", "Nc1cccc(O)c1",
    "[Na+].O=C([O-])c1ccccc1O", "Cn1cnc2c1c(=O)[nH]c(=O)n2C",
])
def test_salts_isotopes_positions_and_related_xanthines_are_not_normalized_into_evidence(smiles):
    evidence = get_genotoxicity_evidence(smiles)
    assert evidence["canonical_smiles"]
    assert evidence["coverage_status"] == "not_loaded"
    assert evidence["chemical_reference"] is None and evidence["studies"] == []
    assert evidence["overall_genotoxicity_conclusion"] is None
    assert evidence["ich_m7_class"] is evidence["acceptable_intake"] is None


@pytest.mark.parametrize("smiles", [None, "", FOUR_AP + " trailing-name", "*"])
def test_unavailable_structure_is_unknown_and_cannot_produce_a_negative_evidence_result(smiles):
    evidence = get_genotoxicity_evidence(smiles)
    assert evidence["coverage_status"] == "structure_unavailable"
    assert evidence["canonical_smiles"] is evidence["graph_fingerprint"] is None
    assert evidence["chemical_reference"] is None and evidence["studies"] == []
    assert evidence["overall_genotoxicity_conclusion"] is None


def test_canonical_equivalence_and_detached_evidence_preserve_all_reported_conditions():
    canonical = get_genotoxicity_evidence(FOUR_AP)
    equivalent = get_genotoxicity_evidence(" Oc1ccc(N)cc1 ")
    assert canonical == equivalent
    original = deepcopy(canonical)
    canonical["chemical_reference"]["aliases"].clear()
    canonical["studies"][0]["source"]["url"] = "https://example.invalid/changed"
    canonical["studies"][0]["limitations"].clear()
    assert get_genotoxicity_evidence(FOUR_AP) == original
    assert {study["reported_result"] for study in original["studies"]} == {"positive", "negative"}
    for study in original["studies"]:
        assert {"metabolic_activation", "route", "dose_text", "exposure_time", "reporter_qualification", "limitations"} <= study.keys()


def test_apap_groups_three_named_4ap_occurrences_without_losing_chapter_api_or_tablet_scope():
    report = parent_review()
    inventory = build_impurity_inventory(report)
    row = named_row(inventory, "4-Aminophenol")
    assert len(inventory["rows"]) == 8
    assert row["identity_status"] == "reference_name_linked"
    assert row["structure"]["status"] == "available_reference"
    assert len(row["genotoxicity"]["studies"]) == 5
    assert {source["record_id"] for source in row["source_assertions"]} == {
        "usp-apap-227", "usp-apap-api", "usp-apap-tablets",
    }
    assert {source["role"] for source in row["source_assertions"]} == {
        "degradation_product_context", "reference_standard_mentioned",
    }
    expected = [(record["record_id"], item["designation"], item["role"], record["scope"], record["url"], record["edition_label"])
                for record in report["records"] for item in record["impurities"]]
    actual = [(source["record_id"], source["designation"], source["role"], source["scope"], source["url"], source["edition_label"])
              for item in inventory["rows"] for source in item["source_assertions"]]
    assert sorted(actual, key=str) == sorted(expected, key=str)
    assert len({source["occurrence_id"] for item in inventory["rows"] for source in item["source_assertions"]}) == len(expected)


def test_apap_sidecar_candidates_do_not_resolve_original_unknown_ep_or_bp_codes():
    inventory = build_impurity_inventory(parent_review())
    candidates = [row for row in inventory["rows"] if row["identity_status"] == "source_linked_candidate"]
    unresolved = [row for row in inventory["rows"] if row["identity_status"] == "unresolved_source_item"]
    assert len(candidates) == 4 and len(unresolved) == 3
    assert {row["raw_designations"][0] for row in candidates} == {
        f"USP Acetaminophen Related Compound {letter} RS" for letter in "BCDJ"
    }
    assert {row["raw_designations"][0] for row in unresolved} == {
        "Paracetamol impurity J CRS", "Paracetamol impurity K CRS", "Impurity K",
    }
    for row in candidates:
        assert row["structure"]["status"] == "candidate_reference"
        assert row["identity_candidate"]["identity_verified"] is False
        assert row["identity_candidate"]["identity_source"]["full_source_accessed"] is False
        raw = row["raw_source_records"][0]["item"]
        assert raw["chemical_identity"] is None and raw["reference_structure"] is None
        assert row["genotoxicity"]["coverage_status"] == "not_loaded"
    for row in unresolved:
        assert row["structure"]["canonical_smiles"] is None and row["identity_candidate"] is None
        assert row["rule_assessment"] is None and row["genotoxicity"]["studies"] == []
        assert row["genotoxicity"]["coverage_status"] == "structure_unavailable"


def test_caffeine_has_theophylline_and_three_distinct_candidates_but_no_material_component_inference():
    inventory = build_impurity_inventory(parent_review("caffeine"))
    assert len(inventory["rows"]) == 5
    theophylline = named_row(inventory, "Theophylline")
    assert len(theophylline["genotoxicity"]["studies"]) == 6
    assert theophylline["genotoxicity"]["chemical_reference"]["pubchem_cid"] == 2153
    candidates = [row for row in inventory["rows"] if row["identity_status"] == "source_linked_candidate"]
    assert len(candidates) == 3
    assert len({row["structure"]["graph_fingerprint"] for row in candidates} | {theophylline["structure"]["graph_fingerprint"]}) == 4
    material = named_row(inventory, "Caffeine for system suitability CRS")
    assert material["record_kind"] == "reference_material"
    assert material["structure"]["canonical_smiles"] is None
    assert material["identity_candidate"] is None and material["genotoxicity"]["studies"] == []
    assert material["rule_assessment"] is None
    assert material["source_assertions"][0]["scope"]["material"] == "general"


def test_aspirin_salicylic_reference_does_not_assign_structures_to_bp_peak_letters_or_materials():
    inventory = build_impurity_inventory(parent_review("aspirin"))
    assert len(inventory["rows"]) == 9
    salicylic = named_row(inventory, "Salicylic Acid")
    assert len(salicylic["genotoxicity"]["studies"]) == 5
    assert {source["scope"]["material"] for source in salicylic["source_assertions"]} == {"drug_substance", "drug_product"}
    unresolved = [row for row in inventory["rows"] if row is not salicylic]
    assert len(unresolved) == 8
    assert all(row["identity_status"] == "unresolved_source_item" for row in unresolved)
    assert all(row["structure"]["canonical_smiles"] is None and row["genotoxicity"]["studies"] == [] for row in unresolved)
    assert {row["record_kind"] for row in unresolved} == {"reference_material", "impurity_reference"}


@pytest.mark.parametrize("mutation", [
    lambda report: report["parent_binding"].update(status="name_only"),
    lambda report: report["parent_binding"].update(status="mismatch"),
    lambda report: report["parent_binding"].update(parent_id="aspirin"),
    lambda report: report["input"].update(canonical_smiles="CCO"),
    lambda report: report["input"].update(graph_fingerprint="corrupt"),
    lambda report: report.pop("input"),
])
def test_retained_source_records_cannot_bypass_missing_conflicting_or_tampered_parent_binding(mutation):
    report = parent_review()
    assert report["records"]
    mutation(report)
    inventory = build_impurity_inventory(report)
    assert inventory["official_sources_bound"] is False
    assert not any(row["origin_kind"].startswith("official_") for row in inventory["rows"])


def test_unbound_name_candidate_records_remain_unloaded_in_the_official_inventory():
    report = build_pharmacopoeial_review("paracetamol", "CCO")
    assert report["name_candidate_records"] and not report["records"]
    inventory = build_impurity_inventory(report)
    assert inventory["rows"] == [] and inventory["official_sources_bound"] is False


def test_brominated_legacy_name_with_nonbrominated_graph_is_quarantined_and_raw_metadata_retained():
    parent = PHARMACOPEIA_DB["Brivaracetam"]
    report = build_pharmacopoeial_review("Brivaracetam", parent["smiles"])
    row = named_row(build_impurity_inventory(report), "2-Bromobutyryl chloride")
    assert row["origin_kind"] == "legacy_local_reference" and row["identity_status"] == "identity_conflict"
    assert row["structure"]["status"] == "withheld_identity_conflict"
    assert row["structure"]["canonical_smiles"] is row["structure"]["graph_fingerprint"] is None
    assert row["structure"]["audit"]["input_smiles"] == "CCCC(=O)Cl"
    assert row["raw_source_records"][0]["name"] == "2-Bromobutyryl chloride"
    assert row["raw_source_records"][0]["smiles"] == "CCCC(=O)Cl"
    assert row["rule_assessment"] is None and row["genotoxicity"]["chemical_reference"] is None
    assert row["genotoxicity"]["studies"] == [] and row["genotoxicity"]["coverage_status"] == "identity_conflict"


def test_legacy_product_fallback_retains_provenance_once_without_becoming_official():
    report = build_pharmacopoeial_review("Brivaracetam", PHARMACOPEIA_DB["Brivaracetam"]["smiles"])
    raw = next(item for item in report["legacy_local_references"] if item["id"] == "PGI-1")
    product = _known_product_result(raw)
    combined = build_impurity_inventory(report, [product])
    fallback = build_impurity_inventory({}, [product])
    assert len([row for row in combined["rows"] if row["name"] == raw["name"]]) == 1
    assert len(fallback["rows"]) == 1
    row = fallback["rows"][0]
    assert row["origin_kind"] == "legacy_local_reference" and row["identity_status"] == "identity_conflict"
    assert row["source_assertions"][0]["source_kind"] == "legacy_local_reference"
    assert fallback["official_sources_bound"] is False and row["rule_assessment"] is None


def test_child_rule_maps_are_fresh_for_child_graph_and_never_copy_parent_dose_or_ttc():
    report = parent_review()
    report["input"]["daily_dose_mg"] = 500
    report["ttc_info"] = {"limit_ppm": 20, "calculation_version": "parent-only"}
    product = {"origin_kind": "reaction_prediction", "name": "Nitro fixture", "pathway": "Synthetic rule fixture",
               "smiles": NITRO, "ttc_info": {"limit_ppm": 20}, "impurity_exposure": {"daily_dose_mg": 500},
               "structure_assessment": {"canonical_smiles": APAP, "expert_alerts": [{"matched_atoms": [[8, 9, 10]]}]}}
    row = next(row for row in build_impurity_inventory(report, [product])["rows"] if row["origin_kind"] == "reaction_prediction")
    assessment = row["rule_assessment"]
    assert assessment["canonical_smiles"] == canonical_molecule_from_smiles(NITRO)[1]["canonical_smiles"]
    assert assessment["canonical_smiles"] != report["input"]["canonical_smiles"]
    assert audit_rule_atoms(assessment)["status"] == "passed"
    assert assessment["rule_atom_audit"]["trusted_highlight_atoms"] == [0, 1, 2]
    assert row["impurity_exposure"] is assessment["impurity_exposure"] is None
    assert "ttc_info" not in assessment
    assert row["raw_source_records"][0]["ttc_info"] == {"limit_ppm": 20}
    assert assessment["class"] == "Not assigned (expert review required)"


def test_same_reference_and_reaction_graph_keep_distinct_origins_without_observed_formation():
    product = {"origin_kind": "reaction_prediction", "pathway": "Synthetic hydrolysis fixture", "smiles": FOUR_AP}
    inventory = build_impurity_inventory(parent_review(), [product])
    rows = [row for row in inventory["rows"] if row["structure"]["canonical_smiles"] == FOUR_AP]
    assert len(rows) == 2 and len({row["row_id"] for row in rows}) == 2
    assert {row["origin_kind"] for row in rows} == {"official_reference", "reaction_prediction"}
    assert len({row["structure"]["graph_fingerprint"] for row in rows}) == 1
    assert all(row["formation_status"] == "not_established" and row["customer_sample_status"] == "not_assessed" for row in rows)
    reaction = next(row for row in rows if row["origin_kind"] == "reaction_prediction")
    assert reaction["record_kind"] == "reaction_hypothesis"
    assert reaction["source_assertions"][0]["role"] == "hypothesis"
    assert len(reaction["genotoxicity"]["studies"]) == 5
    assert reaction["genotoxicity"]["customer_sample_observation"] == "not_assessed"


def test_offline_generation_keeps_inputs_and_returned_nested_rows_detached(monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("Curated source lookup and rule screening must stay offline")

    monkeypatch.setattr(requests.sessions.Session, "request", no_network)
    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    report = parent_review()
    products = [{"origin_kind": "reaction_prediction", "pathway": "Test fixture", "smiles": FOUR_AP}]
    originals = deepcopy((report, products))
    inventory = build_impurity_inventory(report, products)
    before = deepcopy(inventory)
    inventory["parent_context"]["input"]["compound_name"] = "Changed"
    inventory["rows"][0]["raw_source_records"][0]["item"]["designation"] = "Changed"
    inventory["rows"][0]["genotoxicity"]["studies"][0]["source"]["url"] = "https://example.invalid/changed"
    assert (report, products) == originals
    assert build_impurity_inventory(report, products) == before


def test_row_ids_and_fingerprints_are_stable_but_source_content_changes_affect_export_fingerprint(monkeypatch):
    report = parent_review()
    first, repeated = build_impurity_inventory(report), build_impurity_inventory(report)
    assert first == repeated
    assert len({row["row_id"] for row in first["rows"]}) == len(first["rows"])
    assert re.fullmatch(r"[0-9a-f]{24}", first["inventory_fingerprint"])
    evidence = get_genotoxicity_evidence(FOUR_AP)
    assert re.fullmatch(r"[0-9a-f]{64}", evidence["dataset_fingerprint"])
    assert {get_genotoxicity_evidence(reference["smiles"])["dataset_fingerprint"] for reference in CHEMICAL_REFERENCES} == {evidence["dataset_fingerprint"]}
    records = deepcopy(genotoxicity.STUDY_RECORDS)
    records[0]["limitations"].append("Additional reviewed source qualification")
    monkeypatch.setattr(genotoxicity, "STUDY_RECORDS", records)
    changed = build_impurity_inventory(report)
    assert get_genotoxicity_evidence(FOUR_AP)["dataset_fingerprint"] != evidence["dataset_fingerprint"]
    assert changed["inventory_fingerprint"] != first["inventory_fingerprint"]
    assert [row["row_id"] for row in changed["rows"]] == [row["row_id"] for row in first["rows"]]


def test_text_and_json_export_preserve_candidate_identity_links_and_qualified_assay_results():
    for parent_id in ("acetaminophen", "aspirin", "caffeine"):
        inventory = build_impurity_inventory(parent_review(parent_id))
        original = deepcopy(inventory)
        assert json.loads(json.dumps(inventory, allow_nan=False)) == inventory
        text = impurity_inventory_text(inventory)
        assert "not sample detection" in text and "no ICH M7 class or acceptable intake assigned" in text
        for row in inventory["rows"]:
            for assertion in row["source_assertions"]:
                if assertion["url"]:
                    assert assertion["url"] in text
            candidate = row["identity_candidate"]
            if candidate:
                assert candidate["identity_source"]["url"] in text
                assert "official search-index metadata" in text and "full source/COA not reviewed" in text
                assert candidate["structure"]["source_url"] in text
            for study in row["genotoxicity"]["studies"]:
                assert study["study_id"] in text and study["source"]["url"] in text
                assert study["source"]["locator"] in text and study["reported_result"] in text
                if study["reporter_qualification"]:
                    assert study["reporter_qualification"] in text
                for condition in ("metabolic_activation", "route", "dose_text", "exposure_time"):
                    if study[condition] is not None:
                        assert study[condition] in text
                assert all(limit in text for limit in study["limitations"])
        assert inventory == original


def test_missing_inventory_export_never_claims_negative_or_absence():
    for value in (None, {}, "legacy", {"schema": "old"}):
        text = impurity_inventory_text(value)
        assert "unavailable" in text and "no negative genotoxicity or absence conclusion" in text
