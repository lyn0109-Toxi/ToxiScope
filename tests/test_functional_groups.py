"""Descriptive motif fixtures; these do not validate identity or toxicology."""
import copy
import hashlib
import json
from unittest.mock import patch

import pytest
from rdkit import Chem

from core import functional_groups as fg
from core.structure import canonical_molecule_from_smiles


def groups(smiles):
    report = fg.describe_functional_groups(smiles)
    assert report["status"] == "completed"
    return {group["id"]: group for group in report["groups"]}


@pytest.mark.parametrize("smiles,expected", [
    ("CC(=O)Nc1ccc(O)cc1", {"phenol": 1, "amide": 1}),
    ("CC(=O)Oc1ccccc1C(=O)O", {"ester": 1, "carboxylic_acid": 1}),
    ("OCCO", {"alcohol": 2}),
    ("COC", {"ether": 1}),
    ("NC(N)=O", {"amide": 1}),
    ("COC(=O)N", {"amide": 1}),
    ("COC(=O)OC", {"ester": 1}),
    ("O=CO", {"carboxylic_acid": 1}),
    ("O=C[O-]", {"carboxylate": 1}),
    ("CC(=O)[O-].[Na+]", {"carboxylate": 1}),
    ("CN(C)C", {"amine": 1}),
    ("Nc1ccccc1", {"amine": 1}),
    ("C[NH3+]", {"ammonium": 1}),
    ("CC(=O)C", {"ketone": 1}),
    ("C=O", {"aldehyde": 1}),
    ("CC=O", {"aldehyde": 1}),
    ("CC#N", {"nitrile": 1}),
    ("C[N+](=O)[O-]", {"nitro": 1}),
    ("CS(=O)(=O)C", {"sulfone": 1}),
    ("CS(=O)(=O)N", {"sulfonamide": 1}),
    ("CS", {"thiol": 1}),
    ("CSC", {"thioether": 1}),
    ("Clc1ccccc1", {"halogen": 1}),
    ("CC(F)(F)F", {"halogen": 3}),
    ("C=CC=C", {"alkene": 2}),
    ("C#CC#C", {"alkyne": 2}),
    ("CC(=O)Cl", {"acyl_halide": 1}),
    ("CN=C=O", {"isocyanate": 1}),
    ("Cn1c(=O)c2c(ncn2C)n(C)c1=O", {"aromatic_n_carbonyl": 2}),
    ("O=c1cccc[nH]1", {"aromatic_n_carbonyl": 1}),
])
def test_known_graph_fixtures_have_conservative_occurrence_counts(smiles, expected):
    rows = groups(smiles)
    actual = {identifier: row["match_count"] for identifier, row in rows.items() if row["match_count"]}
    assert actual == expected


@pytest.mark.parametrize("smiles,absent", [
    ("CC(=O)N", ("amine", "ketone", "aldehyde")),
    ("NC=O", ("amine", "aldehyde")),
    ("Oc1ccccc1", ("alcohol", "ether")),
    ("CC(=O)O", ("alcohol", "ether", "ester")),
    ("COC(=O)N", ("ester", "ether", "amine")),
    ("CS(=O)(=O)N", ("sulfone", "amine", "thioether")),
    ("C[NH3+]", ("amine",)),
    ("[NH4+].[Cl-]", ("amine", "ammonium", "halogen")),
    ("CO[N+](=O)[O-]", ("nitro", "amine")),
    ("O=C(O)O", ("carboxylic_acid", "alcohol")),
    ("O=C([O-])[O-]", ("carboxylate",)),
    ("CC(=O)Cl", ("halogen",)),
    ("c1ccccc1", ("alkene",)),
    ("c1ccoc1", ("ether",)),
])
def test_overlapping_names_and_unsupported_forms_are_not_silently_misclassified(smiles, absent):
    rows = groups(smiles)
    assert all(rows[identifier]["match_count"] == 0 for identifier in absent)


def test_all_atom_sets_match_actual_queries_on_the_exact_canonical_graph():
    report = fg.describe_functional_groups("ClCC(=O)NCCOc1ccc(O)cc1")
    mol, audit = canonical_molecule_from_smiles(report["canonical_smiles"])
    assert report["atom_count"] == mol.GetNumAtoms()
    assert report["graph_fingerprint"] == audit["graph_fingerprint"]
    assert len({group["id"] for group in report["groups"]}) == report["group_definition_count"] == 23
    for group in report["groups"]:
        query = Chem.MolFromSmarts(group["smarts"])
        actual = sorted({tuple(sorted(match)) for match in mol.GetSubstructMatches(query, maxMatches=0)})
        assert group["matched_atoms"] == [list(match) for match in actual]
        assert group["match_count"] == len(actual)
        assert all(0 <= index < mol.GetNumAtoms() for match in group["matched_atoms"] for index in match)
        assert all(len(match) == len(set(match)) for match in group["matched_atoms"])


def test_phenol_and_amide_highlights_refer_to_oxygen_and_carbonyl_centers_not_amine():
    report = fg.describe_functional_groups("CC(=O)Nc1ccc(O)cc1")
    mol, _ = canonical_molecule_from_smiles(report["canonical_smiles"])
    rows = {group["id"]: group for group in report["groups"]}
    phenol = rows["phenol"]["matched_atoms"][0]
    assert len(phenol) == 1 and mol.GetAtomWithIdx(phenol[0]).GetSymbol() == "O"
    amide = rows["amide"]["matched_atoms"][0]
    assert sorted(mol.GetAtomWithIdx(index).GetSymbol() for index in amide) == ["C", "O"]
    assert mol.GetBondBetweenAtoms(*amide).GetBondType() == Chem.BondType.DOUBLE
    assert rows["amine"]["match_count"] == 0


def test_hydrogens_isotopes_charges_fragments_maps_and_stereo_remain_on_submitted_graph():
    raw = "[2H]O[C@H](F)C.[Na+].[Cl-]"
    report = fg.describe_functional_groups(raw)
    _, original = canonical_molecule_from_smiles(raw)
    assert report["graph_fingerprint"] == original["graph_fingerprint"]
    assert report["structure_audit"]["summary"]["fragment_count"] == 3
    assert report["structure_audit"]["summary"]["isotope_atom_count"] == 1
    assert report["structure_audit"]["summary"]["defined_stereo_count"] == 1
    assert report["structure_audit"]["summary"]["charged_atom_count"] == 2
    mapped = fg.describe_functional_groups("[H:5][O:4]CC")
    assert "[H:5]" in mapped["canonical_smiles"] and "[O:4]" in mapped["canonical_smiles"]
    assert next(group for group in mapped["groups"] if group["id"] == "alcohol")["match_count"] == 1


@pytest.mark.parametrize("source", [None, "", "CC name", "CC\nname", "CC |atomProp:0.foo.bar|", "*", "C(C)(C)(C)(C)C", "\ud800"])
def test_invalid_input_has_no_invented_zero_counts_or_unsafe_encoding(source):
    report = fg.describe_functional_groups(source)
    assert report["status"] == "error"
    assert report["canonical_smiles"] is None and report["graph_fingerprint"] is None
    assert report["atom_count"] is None and report["executed_group_count"] == 0
    assert all(group["match_count"] is None and group["matched_atoms"] is None and group["status"] == "not_performed" for group in report["groups"])
    json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")


def test_one_invalid_query_is_partial_coverage_with_unknown_count_instead_of_absence():
    definitions = copy.deepcopy(fg.FUNCTIONAL_GROUP_DEFINITIONS)
    definitions[0]["smarts"] = "["
    with patch.object(fg, "FUNCTIONAL_GROUP_DEFINITIONS", definitions):
        report = fg.describe_functional_groups("Oc1ccccc1")
    assert report["status"] == "partial"
    assert report["executed_group_count"] == 22
    assert report["groups"][0]["status"] == "failed"
    assert report["groups"][0]["match_count"] is None
    assert report["groups"][0]["matched_atoms"] is None
    assert report["groups"][0]["error"]


def test_all_query_failures_are_unavailable_and_large_enumerations_not_truncated_exact_counts():
    with patch("rdkit.Chem.MolFromSmarts", return_value=None):
        report = fg.describe_functional_groups("CCO")
    assert report["status"] == "unavailable"
    assert all(group["match_count"] is None for group in report["groups"])
    with patch.object(fg, "MAX_GROUP_MATCHES", 1):
        limited = fg.describe_functional_groups("OCCO")
    alcohol = next(group for group in limited["groups"] if group["id"] == "alcohol")
    assert limited["status"] == "partial"
    assert alcohol["match_count"] is None and alcohol["matched_atoms"] is None
    assert "Enumeration limit" in alcohol["error"]


def test_reports_are_deterministic_independent_copies_with_actual_definition_provenance():
    source = "CC(=O)Nc1ccc(O)cc1"
    report = fg.describe_functional_groups(source)
    assert report == fg.describe_functional_groups(source)
    definitions = [[group[key] for key in ("id", "label", "smarts", "description")] for group in report["groups"]]
    expected = hashlib.sha256(json.dumps(definitions, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    assert report["definition_fingerprint"] == expected
    assert report["rdkit_version"]
    assert report["definition_version"] == fg.DEFINITION_VERSION
    assert report["provenance"]["engine_documentation_url"].startswith("https://www.rdkit.org/")
    assert "not an externally validated" in report["limits"][0]
    assert "not identity" in report["scope"]
    report["groups"][0]["matched_atoms"].clear()
    assert fg.describe_functional_groups(source)["groups"][0]["match_count"] == 1
    json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")


@pytest.mark.parametrize("source", ["n1ccccc1", "Oc1ccccc1", "CC(=O)Nc1ccc(O)cc1", "Oc1ccccn1", "O=c1cc[nH]cc1"])
def test_aromatic_n_adjacent_carbonyl_is_not_inferred_from_other_aromatic_or_tautomeric_forms(source):
    report = fg.describe_functional_groups(source)
    row = next(group for group in report["groups"] if group["id"] == "aromatic_n_carbonyl")
    assert row["match_count"] == 0
    _, audit = canonical_molecule_from_smiles(source)
    assert report["canonical_smiles"] == audit["canonical_smiles"]
    assert report["graph_fingerprint"] == audit["graph_fingerprint"]


def test_caffeine_descriptor_returns_two_actual_aromatic_carbonyl_centers_without_redefining_amide():
    report = fg.describe_functional_groups("Cn1c(=O)c2c(ncn2C)n(C)c1=O")
    rows = {group["id"]: group for group in report["groups"]}
    assert rows["amide"]["match_count"] == 0
    assert rows["aromatic_n_carbonyl"]["match_count"] == 2
    mol, _ = canonical_molecule_from_smiles(report["canonical_smiles"])
    for match in rows["aromatic_n_carbonyl"]["matched_atoms"]:
        carbon = next(mol.GetAtomWithIdx(index) for index in match if mol.GetAtomWithIdx(index).GetSymbol() == "C")
        assert carbon.GetIsAromatic()
        assert any(neighbor.GetSymbol() == "N" and neighbor.GetIsAromatic() and mol.GetBondBetweenAtoms(carbon.GetIdx(), neighbor.GetIdx()).GetIsAromatic() for neighbor in carbon.GetNeighbors())
        assert mol.GetBondBetweenAtoms(*match).GetBondType() == Chem.BondType.DOUBLE
    assert report["definition_version"] == "functional-groups.smarts.v2"
