"""Local reference leads must not establish identity or compendial coverage."""
from copy import deepcopy

import pytest

from core import compendial


@pytest.fixture
def local_library(monkeypatch):
    records = {
        "Demo Parent": {
            "aliases": ["Explicit Demo Alias"], "smiles": "CCO",
            "monograph_ref": "Unverified historical assertion",
            "dmf_summary": "Unverified process note",
            "regulatory_sources": [{"name": "Unverified source", "url": "https://example.invalid/reference"}],
            "impurities": [{"id": "REF-1", "name": "Demo impurity", "smiles": "CCN", "class": 5,
                            "nested": {"raw_notes": ["original"]}}],
        },
    }
    monkeypatch.setattr(compendial, "PHARMACOPEIA_DB", records)
    return records


@pytest.mark.parametrize("name", [None, "", "  \t\n", "A", "Demo", "not Demo Parent", "Demo Parent Tablets"])
def test_blank_partial_and_extended_names_do_not_load_a_profile(local_library, name):
    assert compendial.get_pharmacopeia_info(name) is None
    assert compendial.match_known_impurities(name) == []


@pytest.mark.parametrize("name, match", [("  dEMo  Parent  ", "exact_name"),
                                        ("explicit demo alias", "exact_alias")])
def test_only_exact_normalized_names_and_explicit_aliases_load_unverified_leads(local_library, name, match):
    profile = compendial.get_pharmacopeia_info(name)
    assert profile["reference_parent_name"] == "Demo Parent" and profile["name_match"] == match
    assert profile["profile_type"] == profile["source_kind"] == "legacy_local_reference"
    assert profile["verification_status"] == "unverified"
    assert profile["identity_verified"] is False and profile["source_verified"] is False
    record = profile["impurities"][0]
    assert record["record_kind"] == "reference_candidate" and record["source_kind"] == "legacy_local_reference"
    assert record["class"] == 5 and record["class_verification_status"] == "unverified"
    assert record["identity_verified"] is False and record["source_verified"] is False


def test_ambiguous_or_malformed_aliases_cannot_select_the_first_record(local_library):
    local_library["Other Parent"] = {"aliases": ["Explicit Demo Alias"], "smiles": "CCC", "impurities": []}
    assert compendial.get_pharmacopeia_info("Explicit Demo Alias") is None
    local_library["Other Parent"]["aliases"] = "Accidental string"
    assert compendial.get_pharmacopeia_info("A") is None


@pytest.mark.parametrize("reference, submitted, expected", [
    ("CCO", "OCC", "match"),
    ("CCO", "CCN", "mismatch"),
    ("CCO", "CCO.[Na+]", "mismatch"),
    ("CCO", "[13CH3]CO", "mismatch"),
    ("C[C@H](O)F", "C[C@@H](O)F", "mismatch"),
    ("C[C@H](O)F", "CC(O)F", "mismatch"),
    ("F/C=C/F", "F/C=C\\F", "mismatch"),
])
def test_parent_binding_compares_graphs_without_erasing_salts_isotopes_or_stereo(local_library, reference, submitted, expected):
    local_library["Demo Parent"]["smiles"] = reference
    profile = compendial.get_regulatory_profile("Demo Parent", submitted)
    binding = profile["parent_binding"]
    assert binding["name_match"] == "exact_name" and binding["graph_status"] == expected
    assert binding["submitted_canonical_smiles"] and binding["reference_canonical_smiles"]
    assert binding["submitted_graph_fingerprint"] and binding["reference_graph_fingerprint"]
    assert binding["identity_verified"] is False and binding["source_verified"] is False
    assert profile["profile_type"] == "legacy_local_reference"
    assert compendial.match_known_impurities("Demo Parent", submitted)[0]["parent_binding"] == binding


@pytest.mark.parametrize("reference, submitted, expected", [
    ("CCO", None, "not_checked"),
    (None, "CCO", "unavailable"),
    ("not a graph", "CCO", "unavailable"),
    ("CCO", "CCO trailing-name", "unavailable"),
    ("CCO", "", "unavailable"),
])
def test_missing_or_failed_graph_processing_is_not_a_match_or_absence(local_library, reference, submitted, expected):
    local_library["Demo Parent"]["smiles"] = reference
    binding = compendial.get_regulatory_profile("Demo Parent", submitted)["parent_binding"]
    assert binding["graph_status"] == expected
    assert binding["identity_verified"] is False


def test_unknown_name_with_valid_graph_remains_discovery_not_empty_coverage(local_library):
    profile = compendial.get_regulatory_profile("Unknown", "CCO")
    assert profile["profile_type"] == "source-discovery"
    assert profile["impurities"] == [] and profile["regulatory_sources"]
    binding = profile["parent_binding"]
    assert binding["name_match"] == "none" and binding["reference_parent_name"] is None
    assert binding["submitted_canonical_smiles"] == "CCO"
    assert binding["graph_status"] == "unavailable" and profile["source_verified"] is False


def test_all_returned_reference_metadata_is_deeply_detached_from_library(local_library):
    original = deepcopy(local_library)
    profile = compendial.get_pharmacopeia_info("Demo Parent")
    profile["aliases"].append("New alias")
    profile["regulatory_sources"][0]["name"] = "Changed source"
    profile["impurities"][0]["nested"]["raw_notes"].append("Changed note")
    matches = compendial.match_known_impurities("Demo Parent", "CCN")
    matches[0]["nested"]["raw_notes"].append("Changed match")
    assert local_library == original


def test_impurity_graph_match_is_canonical_and_deduplicates_the_name_lead(local_library):
    matches = compendial.match_known_impurities("Demo Parent", "NCC")
    assert len(matches) == 1
    assert matches[0]["match_bases"] == ["exact_name", "canonical_impurity_graph"]
    assert matches[0]["impurity_graph_status"] == "match"
    assert matches[0]["parent_binding"]["graph_status"] == "mismatch"
    assert matches[0]["identity_verified"] is False
    graph_only = compendial.match_known_impurities(None, "NCC")
    assert len(graph_only) == 1 and graph_only[0]["match_type"] == "canonical_impurity_graph"
    assert graph_only[0]["source_kind"] == "legacy_local_reference"


def test_local_structure_helper_preserves_api_without_compendial_authentication(local_library):
    record = compendial.get_local_smiles("Explicit Demo Alias")
    assert record["smiles"] == "CCO" and record["source_kind"] == "legacy_local_reference"
    assert record["source_verified"] is False and record["identity_verified"] is False
    assert compendial.get_local_smiles("Demo") is None


def test_known_quarantined_parent_graph_is_auditable_but_never_a_usable_reference():
    from rdkit import Chem
    from rdkit.Chem import rdMolDescriptors

    before = deepcopy(compendial.PHARMACOPEIA_DB["Atorvastatin"])
    assert rdMolDescriptors.CalcMolFormula(Chem.MolFromSmiles(before["smiles"])) == "C25H26FNO5S"
    assert before["structure_verification_status"] == "quarantined"
    assert "C33H35FN2O5" in before["structure_quarantine"]["reason"]
    assert compendial.get_local_smiles("Atorvastatin") is None
    profile = compendial.get_pharmacopeia_info("Atorvastatin")
    assert profile["smiles"] is None and profile["source_quality_issues"][0]["status"] == "quarantined"
    for submitted in (before["smiles"], "CCO", None):
        report = compendial.get_regulatory_profile("Atorvastatin", submitted)
        binding = report["parent_binding"]
        assert binding["graph_status"] == binding["reference_processing_status"] == "quarantined"
        assert binding["reference_canonical_smiles"] is binding["reference_graph_fingerprint"] is None
        assert binding["source_quality_issues"][0]["record_id"] == "library:Atorvastatin"
        assert binding["reference_review_version"] == compendial.LOCAL_REFERENCE_REVIEW_VERSION
        assert binding["identity_verified"] is False
    profile["source_quality_issues"][0]["review_source_urls"].append("changed-by-test")
    assert compendial.PHARMACOPEIA_DB["Atorvastatin"] == before
