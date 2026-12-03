"""Technical graph/atom-index checks, not identity or toxicity validation."""
import builtins
import copy
import hashlib
import json
from unittest.mock import patch

import pytest
from rdkit import Chem

from core import qsar
from core.degradation import _known_product_result, predict_degradation_products
from core.structure import (
    PARSER_POLICY_VERSION,
    audit_rule_atoms,
    audit_structure,
    canonical_molecule_from_smiles,
)
from presentation.screening_data import structural_feature_counts


NITRO = "O=[N+]([O-])c1ccccc1"


@pytest.mark.parametrize("source", [None, "", "   ", 5, "CC ethanol", "CC\nname", "CC\tname", "C C", "CC|atomProp:0.foo.bar|", "C[C@H](O)F |&1:1|", "*", "C[*:1]", "C(C)(C)(C)(C)C", "c1ccccc", "N->[Cu+2]", "C/C=C", "C[C@@H](C)O"])
def test_unsupported_or_invalid_input_never_becomes_a_no_alert_screen(source):
    mol, report = canonical_molecule_from_smiles(source)
    assert mol is None
    assert report["status"] == "failed"
    assert report["canonical_smiles"] is None
    assert report["summary"] == {}
    assert report["errors"]
    assert any(check["status"] == "failed" for check in report["checks"])
    result = qsar.assess_mutagenicity(source)
    assert result["status"] == "error"
    assert result["structure_audit"]["status"] == "failed"
    assert result["rule_atom_audit"]["status"] != "passed"
    assert result["rule_atom_audit"]["trusted_highlight_atoms"] is None
    assert result["screening_inventory"]["executed_rule_count"] == 0
    assert all(row["match_count"] is None for row in result["screening_inventory"]["rules"])
    assert qsar.canonicalize_smiles(source) is None
    assert qsar.get_expert_rule_assessment(source) == []


def test_outer_whitespace_is_permitted_but_raw_and_graph_fingerprints_are_distinct():
    raw = " \nClCC\t "
    mol, report = canonical_molecule_from_smiles(raw)
    assert report["status"] == "passed"
    assert report["canonical_smiles"] == "CCCl"
    assert Chem.MolToSmiles(mol, canonical=False) == "CCCl"
    assert report["input_smiles"] == raw
    assert report["input_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    assert report["graph_fingerprint"] == hashlib.sha256(b"CCCl").hexdigest()
    assert report["graph_fingerprint"] == audit_structure("CCCl")["graph_fingerprint"]
    assert report["input_sha256"] != audit_structure("CCCl")["input_sha256"]
    assert report["parser_policy_version"] == PARSER_POLICY_VERSION
    assert report["canonical_roundtrip"]["status"] == "passed"
    assert report["identity_verified"] is False and report["biological_validity_established"] is False
    assert report["rdkit_version"]
    assert report == audit_structure(raw)
    json.dumps(report, allow_nan=False)


def test_derived_graph_properties_and_all_salt_fragment_charges_are_preserved():
    mol, salt = canonical_molecule_from_smiles("[Na+].[Cl-]")
    assert mol.GetNumAtoms() == 2
    assert salt["summary"]["fragment_count"] == 2
    assert salt["summary"]["formal_charge"] == 0
    assert salt["summary"]["charged_atom_count"] == 2
    assert sorted(fragment["formal_charge"] for fragment in salt["fragments"]) == [-1, 1]
    assert all(fragment["atom_count"] == 1 for fragment in salt["fragments"])
    assert salt["summary"]["molecular_weight"] == pytest.approx(58.443)
    assert salt["warnings"]
    _, acetaminophen = canonical_molecule_from_smiles("CC(=O)Nc1ccc(O)cc1")
    assert acetaminophen["summary"]["formula"] == "C8H9NO2"
    assert acetaminophen["summary"]["molecular_weight"] == pytest.approx(151.165)


def test_isotopes_explicit_and_mapped_hydrogens_are_not_removed():
    mol, report = canonical_molecule_from_smiles("[2H]O[H]")
    assert mol.GetNumAtoms() == report["summary"]["atom_count"] == 3
    assert report["summary"]["isotope_atom_count"] == 1
    assert "[2H]" in report["summary"]["formula"]
    mapped, mapped_report = canonical_molecule_from_smiles("[H:7][N:2]([H:8])c1ccccc1")
    assert mapped.GetNumAtoms() == 9
    assert sorted(atom.GetAtomMapNum() for atom in mapped.GetAtoms() if atom.GetAtomMapNum()) == [2, 7, 8]
    assert sum(atom.GetAtomicNum() == 1 for atom in mapped.GetAtoms()) == 2
    result = qsar.assess_mutagenicity("[H:7][N:2]([H:8])c1ccccc1")
    assert result["canonical_smiles"] == mapped_report["canonical_smiles"]
    assert result["rule_atom_audit"]["status"] == "passed"
    features = structural_feature_counts(result["canonical_smiles"])
    assert features.attrs["canonical_smiles"] == result["canonical_smiles"]


@pytest.mark.parametrize("defined,unspecified", [("C[C@H](F)Cl", "CC(F)Cl"), ("F/C=C/F", "FC=CF")])
def test_defined_and_unspecified_stereochemistry_remain_distinct(defined, unspecified):
    _, known = canonical_molecule_from_smiles(defined)
    _, unknown = canonical_molecule_from_smiles(unspecified)
    assert known["summary"]["defined_stereo_count"] == 1
    assert known["summary"]["unspecified_stereo_count"] == 0
    assert unknown["summary"]["defined_stereo_count"] == 0
    assert unknown["summary"]["unspecified_stereo_count"] == 1
    assert unknown["warnings"]
    assert known["canonical_smiles"] != unknown["canonical_smiles"]


@pytest.mark.parametrize("left,right", [("C[C@H](F)Cl", "C[C@@H](F)Cl"), ("F/C=C/F", "F/C=C\\F"), ("[13CH4]", "C"), ("[CH3:7]O", "CO")])
def test_stereo_isotope_and_map_graph_changes_have_distinct_processing_fingerprints(left, right):
    first, second = audit_structure(left), audit_structure(right)
    assert first["status"] == second["status"] == "passed"
    assert first["graph_fingerprint"] != second["graph_fingerprint"]


def test_drawing_dependency_failure_is_an_unavailable_audit_not_a_valid_graph():
    original = builtins.__import__
    def no_rdkit(name, *args, **kwargs):
        if name == "rdkit" or name.startswith("rdkit."):
            raise ImportError("Synthetic missing RDKit")
        return original(name, *args, **kwargs)
    with patch("builtins.__import__", side_effect=no_rdkit):
        mol, report = canonical_molecule_from_smiles("CCO")
        result = qsar.assess_mutagenicity("CCO")
    assert mol is None and report["status"] == "unavailable"
    assert report["summary"] == {}
    assert result["structure_audit"]["status"] == "unavailable"
    assert result["structure_audit"]["input_smiles"] == "CCO"


def test_current_atom_audit_rechecks_only_recorded_smarts_and_keeps_source_immutable():
    result = qsar.assess_mutagenicity(NITRO)
    original = copy.deepcopy(result)
    with patch.dict(qsar.ASHBY_ALERTS, {}, clear=True):
        checked = audit_rule_atoms(result)
    assert checked["status"] == "passed"
    assert checked["checked_rule_count"] == len(result["screening_inventory"]["rules"])
    assert checked["trusted_highlight_atoms"] == [0, 1, 2]
    assert checked["rdkit_version"] == result["structure_audit"]["rdkit_version"]
    assert "not a second independent model" in checked["scope"]
    assert result == original
    assert checked == audit_rule_atoms(result)
    json.dumps(checked, allow_nan=False)


@pytest.mark.parametrize("raw,update_hash", [("CCO", True), (NITRO + " silently-discarded-name", True), (NITRO + "\nname", True), (NITRO + " ", False)])
def test_raw_input_reparse_and_hash_are_required_before_atom_trust(raw, update_hash):
    result = qsar.assess_mutagenicity(NITRO)
    result["structure_audit"]["input_smiles"] = raw
    if update_hash:
        result["structure_audit"]["input_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
    checked = audit_rule_atoms(result)
    assert checked["status"] == "failed"
    assert checked["trusted_highlight_atoms"] is None


def test_missing_raw_input_cannot_be_replaced_by_a_valid_canonical_string():
    result = qsar.assess_mutagenicity(NITRO)
    result["structure_audit"].pop("input_smiles")
    assert audit_rule_atoms(result)["status"] == "failed"


@pytest.mark.parametrize("mode", ["expert_only", "inventory_only", "both"])
def test_in_range_but_wrong_atom_maps_fail_actual_snapshot_query_consistency(mode):
    result = qsar.assess_mutagenicity(NITRO)
    if mode in {"expert_only", "both"}:
        result["expert_alerts"][0]["matched_atoms"] = [[3, 4, 5]]
    if mode in {"inventory_only", "both"}:
        next(row for row in result["screening_inventory"]["rules"] if row["rule_name"] == "Nitro Group")["matched_atoms"] = [[3, 4, 5]]
    checked = audit_rule_atoms(result)
    assert checked["status"] == "failed"
    assert checked["trusted_highlight_atoms"] is None


@pytest.mark.parametrize("mutation", [
    lambda result: result.pop("screening_inventory"),
    lambda result: result.pop("structure_audit"),
    lambda result: result["structure_audit"].update(parser_policy_version="legacy"),
    lambda result: result["structure_audit"].update(graph_fingerprint="corrupt"),
    lambda result: result["screening_inventory"].update(canonical_smiles="CCO"),
    lambda result: result["screening_inventory"].update(ruleset_fingerprint="corrupt"),
    lambda result: result["screening_inventory"].update(executed_rule_count=True),
    lambda result: result["expert_alerts"].clear(),
])
def test_legacy_or_corrupt_metadata_never_produces_trusted_highlights(mutation):
    result = qsar.assess_mutagenicity(NITRO)
    mutation(result)
    audit = audit_rule_atoms(result)
    assert audit["status"] != "passed"
    assert audit["trusted_highlight_atoms"] is None


def test_partial_rule_execution_has_no_trusted_overlay_or_false_zero_audit():
    broken = dict(qsar.ASHBY_ALERTS["Nitro Group"], smarts="[")
    with patch.dict(qsar.ASHBY_ALERTS, {"Nitro Group": broken}):
        result = qsar.assess_mutagenicity(NITRO)
    assert result["rule_atom_audit"]["status"] == "partial"
    assert result["rule_atom_audit"]["trusted_highlight_atoms"] is None
    row = next(row for row in result["rule_atom_audit"]["rules"] if row["rule_name"] == "Nitro Group")
    assert row["recorded_match_count"] is None and row["recomputed_match_count"] is None


def test_clean_no_match_graph_has_audited_empty_highlights_without_a_safety_claim():
    result = qsar.assess_mutagenicity("CC(=O)Nc1ccc(O)cc1")
    assert result["rule_atom_audit"]["status"] == "passed"
    assert result["rule_atom_audit"]["trusted_highlight_atoms"] == []
    assert result["status"] == "review"
    assert result["class"] == qsar.UNASSIGNED_CLASS


def test_unsupported_drug_substance_tail_is_not_silently_used_for_shared_alerts():
    result = qsar.assess_mutagenicity(NITRO, drug_substance_smiles=NITRO + " drug-name")
    assert result["shared_alerts"] == []
    assert "comparison was not performed" in result["note"]


def test_rejected_parent_graph_does_not_run_degradation_reactions():
    with patch("rdkit.Chem.AllChem.ReactionFromSmarts", side_effect=AssertionError("No reaction on rejected graph")):
        assert predict_degradation_products("CC(=O)OC name") == []


def test_products_bind_their_own_canonical_graph_audit_and_never_copy_ttc_context():
    item = {"name": "Synthetic local nitro entry", "smiles": "c1ccccc1[N+](=O)[O-]", "class": 3}
    result = _known_product_result(item)
    context = result["structure_assessment"]
    assert result["smiles"] == item["smiles"]
    assert context["canonical_smiles"] == qsar.canonicalize_smiles(item["smiles"])
    assert context["structure_audit"]["input_smiles"] == item["smiles"]
    assert audit_rule_atoms(context)["status"] == "passed"
    assert "ttc_info" not in context
    assert "daily_dose_mg" not in context
    for product in predict_degradation_products("COC(=O)C"):
        context = product["structure_assessment"]
        assert context["canonical_smiles"] == qsar.canonicalize_smiles(product["smiles"])
        assert audit_rule_atoms(context)["status"] == "passed"
        assert "ttc_info" not in context
    assert _known_product_result({"name": "Missing structure", "class": 3})["structure_assessment"] is None
    assert _known_product_result({"name": "Unsupported structure", "smiles": "*"})["structure_assessment"] is None


def test_display_structural_counts_use_the_same_strict_parser_policy():
    assert structural_feature_counts("CC name").empty
    assert structural_feature_counts("CC\nname").empty
    assert structural_feature_counts("*").empty
    molecule = Chem.MolFromSmiles("[2H]O[H]", sanitize=False)
    # Its explicit hydrogen graph must survive the display adapter's copy path.
    table = structural_feature_counts(molecule)
    assert "[2H]" in table.attrs["canonical_smiles"]


def test_explicit_ordinary_hydrogens_retain_the_same_unverified_local_leads_without_changing_graph():
    before = copy.deepcopy(qsar.EXPERIMENTAL_DB)
    implicit = qsar.assess_mutagenicity("Nc1ccccc1")
    explicit = qsar.assess_mutagenicity("[H]N([H])c1ccccc1")
    assert implicit["structure_audit"]["summary"]["atom_count"] == 7
    assert explicit["structure_audit"]["summary"]["atom_count"] == 9
    assert explicit["canonical_smiles"].count("[H]") == 2
    assert implicit["structure_audit"]["graph_fingerprint"] != explicit["structure_audit"]["graph_fingerprint"]
    for result in (implicit, explicit):
        historical = result["historical_evidence"][0]
        assert historical["name"] == "Aniline"
        assert historical["source_verified"] is False
        assert "not identity verification" in historical["lookup_scope"]
        assert "ordinary-H normalization on a copy" in historical["lookup_method"]
        assert result["class"] == qsar.UNASSIGNED_CLASS
        assert result["rule_atom_audit"]["status"] == "passed"
        assays = [item for item in result["evidence_objects"] if item["evidence_type"] == "unverified local assay assertion"]
        assert len(assays) == 3
        assert all(item["confidence"] == "Low" and item["details"]["source_verified"] is False for item in assays)
    assert qsar.get_experimental_detail("Nc1ccccc1")["assay_data"] == qsar.get_experimental_detail("[H]N([H])c1ccccc1")["assay_data"]
    assert qsar.EXPERIMENTAL_DB == before


@pytest.mark.parametrize("source", ["[2H]N([H])c1ccccc1", "[NH3+]c1ccccc1", "[Na+].Nc1ccccc1"])
def test_local_hydrogen_lookup_does_not_strip_isotopes_charges_or_other_fragments(source):
    result = qsar.assess_mutagenicity(source)
    assert result["structure_audit"]["status"] == "passed"
    assert result["historical_evidence"] == []
    assert qsar.get_experimental_detail(source) is None


@pytest.mark.parametrize("source", ["\ud800", "CC\udfff", "\ud800\udc00"])
def test_invalid_unicode_source_fails_without_fabricated_hash_or_unsafe_report_text(source):
    molecule, report = canonical_molecule_from_smiles(source)
    assert molecule is None and report["status"] == "failed"
    assert report["input_smiles"] is None
    assert report["input_sha256"] is None
    assert report["graph_fingerprint"] is None
    assert report["input_ascii_repr"] == ascii(source)
    assert "UTF-8" in report["errors"][0]
    json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")
    result = qsar.assess_mutagenicity(source)
    assert result["status"] == "error"
    json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")


@pytest.mark.parametrize("status", ["safe", "error", None, [], {}, ["completed"]])
def test_unknown_or_error_assessment_status_never_produces_trusted_atom_overlay(status):
    result = qsar.assess_mutagenicity(NITRO)
    result["status"] = status
    report = audit_rule_atoms(result)
    assert report["status"] == ("unavailable" if status == "error" else "failed")
    assert report["trusted_highlight_atoms"] is None
    json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")


@pytest.mark.parametrize("value", [[], {}, None, "\ud800"])
@pytest.mark.parametrize("target", ["rule_execution_status", "rule_name", "rule_id", "smarts", "aggregate_status", "structure_status", "alert_name"])
def test_malformed_or_unencodable_metadata_has_an_explicit_json_safe_nonpassed_audit(target, value):
    result = qsar.assess_mutagenicity(NITRO)
    if target in {"rule_execution_status", "rule_name", "rule_id", "smarts"}:
        key = "execution_status" if target == "rule_execution_status" else target
        result["screening_inventory"]["rules"][0][key] = value
    elif target == "aggregate_status":
        result["screening_inventory"]["execution_status"] = value
    elif target == "structure_status":
        result["structure_audit"]["status"] = value
    else:
        result["expert_alerts"][0]["alert"] = value
    report = audit_rule_atoms(result)
    assert report["status"] in {"failed", "unavailable"}
    assert report["trusted_highlight_atoms"] is None
    json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")


def test_invalid_unicode_stored_raw_input_cannot_crash_hashing_or_leak_into_audit_json():
    result = qsar.assess_mutagenicity(NITRO)
    result["structure_audit"]["input_smiles"] = "\ud800"
    report = audit_rule_atoms(result)
    assert report["status"] == "failed"
    assert report["trusted_highlight_atoms"] is None
    json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")
