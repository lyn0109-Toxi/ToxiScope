"""Recorded execution is not inferred from current rules or empty alert lists."""
from copy import deepcopy
from dataclasses import dataclass
from unittest.mock import patch
import hashlib
import json

import numpy as np
import pandas as pd
import pytest
from rdkit import Chem
from rdkit.Chem import rdDepictor

from core.qsar import ASHBY_ALERTS, SCREENING_METHOD, assess_mutagenicity
from presentation.screening_data import (
    executed_rule_coverage,
    structural_feature_counts,
    evidence_record_composition,
)


ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"
NITROBENZENE = "O=[N+]([O-])c1ccccc1"


@pytest.fixture
def completed():
    return assess_mutagenicity(ACETAMINOPHEN)


def test_acetaminophen_has_recorded_completed_zero_matches_not_missing_output(completed):
    before = deepcopy(completed)
    table = executed_rule_coverage(completed)
    inventory = completed["screening_inventory"]
    assert table.attrs["availability"] == "available"
    assert table.attrs["execution_status"] == "completed"
    assert len(table) == inventory["rule_count"] == inventory["executed_rule_count"]
    assert set(table["실행 상태"]) == {"completed"}
    assert table["일치 수"].tolist() == [0] * len(inventory["rules"])
    assert table["rule_id"].tolist() == [rule["rule_id"] for rule in inventory["rules"]]
    assert table["SMARTS"].tolist() == [rule["smarts"] for rule in inventory["rules"]]
    assert table.attrs["canonical_smiles"] == completed["canonical_smiles"]
    assert completed == before


def test_inventory_is_a_stored_snapshot_not_current_rule_inference(completed):
    expected = executed_rule_coverage(completed)
    with patch.dict(ASHBY_ALERTS, {}, clear=True):
        actual = executed_rule_coverage(completed)
    pd.testing.assert_frame_equal(actual, expected)
    assert actual.attrs == expected.attrs
    legacy = {"status": "review", "canonical_smiles": completed["canonical_smiles"], "expert_alerts": []}
    unknown = executed_rule_coverage(legacy)
    assert unknown.empty
    assert unknown.attrs["availability"] == "unavailable"


def test_nitro_rule_counts_and_indices_come_from_recorded_execution():
    result = assess_mutagenicity(NITROBENZENE)
    table = executed_rule_coverage(result)
    nitro = table.loc[table["규칙"] == "Nitro Group"].iloc[0]
    assert nitro["실행 상태"] == "completed"
    assert nitro["일치 수"] == 1
    assert len(nitro["matched_atoms"]) == 1
    molecule = Chem.MolFromSmiles(result["canonical_smiles"])
    assert all(0 <= index < molecule.GetNumAtoms() for match in nitro["matched_atoms"] for index in match)


def test_completed_snapshot_cannot_claim_a_query_with_incorrect_atom_width():
    result = assess_mutagenicity(NITROBENZENE)
    nitro = next(rule for rule in result["screening_inventory"]["rules"] if rule["rule_name"] == "Nitro Group")
    nitro["matched_atoms"] = [[0]]
    table = executed_rule_coverage(result)
    assert table.empty and table.attrs["availability"] == "unavailable"


def test_completed_snapshot_rejects_invalid_stored_smarts_even_when_hashes_agree(completed):
    inventory = completed["screening_inventory"]
    inventory["rules"][0]["smarts"] = "["
    for rule in inventory["rules"]:
        identity = json.dumps([rule["rule_name"], rule["smarts"]], ensure_ascii=False, separators=(",", ":"))
        rule["rule_id"] = "rule-" + hashlib.sha256(identity.encode()).hexdigest()[:16]
    identity = json.dumps([[rule["rule_name"], rule["smarts"]] for rule in inventory["rules"]],
                          ensure_ascii=False, separators=(",", ":"))
    inventory["ruleset_fingerprint"] = hashlib.sha256(identity.encode()).hexdigest()
    table = executed_rule_coverage(completed)
    assert table.empty and table.attrs["availability"] == "unavailable"


def test_failed_and_unperformed_rules_have_unknown_counts():
    with patch.dict(ASHBY_ALERTS["Nitro Group"], {"smarts": "["}):
        partial_result = assess_mutagenicity(ACETAMINOPHEN)
    table = executed_rule_coverage(partial_result)
    assert table.attrs["execution_status"] == "partial"
    assert table.attrs["availability"] == "available"
    failed = table.loc[table["실행 상태"] == "failed"]
    assert len(failed) == 1
    assert failed["일치 수"].isna().all()
    error_result = assess_mutagenicity("not-a-smiles")
    unavailable = executed_rule_coverage(error_result)
    assert unavailable.attrs["availability"] == "unavailable"
    assert set(unavailable["실행 상태"]) == {"not_performed"}
    assert unavailable["일치 수"].isna().all()


@pytest.mark.parametrize("mutate", [
    lambda result: result.update(status="safe"),
    lambda result: result.update(status=["review"]),
    lambda result: result.update(status="error"),
    lambda result: result.update(canonical_smiles=None),
    lambda result: result.update(canonical_smiles=pd.NA),
    lambda result: result["screening_inventory"].update(schema=pd.NA),
    lambda result: result["screening_inventory"].update(schema=[]),
    lambda result: result["screening_inventory"].update(execution_status=[]),
    lambda result: result["screening_inventory"].update(rule_count=True),
    lambda result: result["screening_inventory"].update(rule_count=99),
    lambda result: result["screening_inventory"].update(executed_rule_count=0),
    lambda result: result["screening_inventory"].update(ruleset_fingerprint="0" * 64),
    lambda result: result["screening_inventory"].update(limitations={}),
    lambda result: result["screening_inventory"].update(canonical_smiles="CC"),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=False),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=None),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=1, matched_atoms=[]),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=1, matched_atoms=[[-1]]),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=1, matched_atoms=[[True]]),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=1, matched_atoms=[[999]]),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=2, matched_atoms=[[0], [0]]),
    lambda result: result["screening_inventory"]["rules"][0].update(match_count=1, matched_atoms=[[0, 0]]),
    lambda result: result["screening_inventory"]["rules"][0].update(execution_status="failed", error="failure", match_count=0),
    lambda result: result["screening_inventory"]["rules"][0].update(execution_status=[]),
    lambda result: result["screening_inventory"]["rules"][0].update(rule_id="modified-id"),
    lambda result: result["screening_inventory"]["rules"][0].update(rule_name="Modified name"),
])
def test_malformed_inventory_is_unavailable_not_a_zero_match_screen(completed, mutate):
    mutate(completed)
    table = executed_rule_coverage(completed)
    assert table.empty
    assert table.attrs["availability"] == "unavailable"
    assert table.attrs["reason"]


@pytest.mark.parametrize("value", [None, "invalid", [], {}, {"screening_inventory": None}, {"screening_inventory": []}])
def test_missing_inventory_has_no_invented_rule_rows(value):
    table = executed_rule_coverage(value)
    assert table.empty
    assert table.attrs["availability"] == "unavailable"


@pytest.mark.parametrize("smiles,expected", [
    (ACETAMINOPHEN, {"aromatic_rings": 1, "amide": 1, "hydroxyl": 1}),
    (NITROBENZENE, {"aromatic_rings": 1, "amide": 0, "hydroxyl": 0}),
    ("CC(=O)Nc1ccccc1", {"aromatic_rings": 1, "amide": 1, "hydroxyl": 0}),
    ("NC(=O)N", {"aromatic_rings": 0, "amide": 2, "hydroxyl": 0}),
    ("CC(=O)O", {"aromatic_rings": 0, "amide": 0, "hydroxyl": 1}),
    ("c1ccc2ccccc2c1", {"aromatic_rings": 2, "amide": 0, "hydroxyl": 0}),
    ("C1CCCCC1", {"aromatic_rings": 0, "amide": 0, "hydroxyl": 0}),
])
def test_real_rdkit_structural_features_are_descriptive_and_explicit(smiles, expected):
    table = structural_feature_counts(smiles)
    assert table.attrs["availability"] == "available"
    assert dict(zip(table["feature_id"], table["개수"])) == expected
    assert table["정의"].str.len().min() > 0
    assert "not toxicity" in table.attrs["meaning"]
    canonical = Chem.MolFromSmiles(table.attrs["canonical_smiles"])
    assert all(0 <= index < canonical.GetNumAtoms() for groups in table["matched_atoms"] for group in groups for index in group)


def test_features_use_a_canonical_copy_without_mutating_the_input_molecule():
    molecule = Chem.MolFromSmiles("Oc1ccc(NC(C)=O)cc1")
    rdDepictor.Compute2DCoords(molecule)
    before = Chem.MolToMolBlock(molecule)
    from_mol = structural_feature_counts(molecule)
    from_canonical = structural_feature_counts(Chem.MolToSmiles(molecule, isomericSmiles=True))
    assert Chem.MolToMolBlock(molecule) == before
    pd.testing.assert_frame_equal(from_mol, from_canonical)
    assert from_mol.attrs == from_canonical.attrs


@pytest.mark.parametrize("value", [None, "", "not-a-smiles", [], 0, Chem.Mol()])
def test_missing_or_invalid_structure_is_unavailable_not_three_zero_counts(value):
    table = structural_feature_counts(value)
    assert table.empty
    assert table.attrs["availability"] == "unavailable"


def test_missing_rdkit_does_not_create_structural_or_execution_zeroes(completed):
    import builtins
    original_import = builtins.__import__

    def without_rdkit(name, *args, **kwargs):
        if name == "rdkit" or name.startswith("rdkit."):
            raise ImportError("Synthetic missing RDKit")
        return original_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=without_rdkit):
        features = structural_feature_counts(ACETAMINOPHEN)
        coverage = executed_rule_coverage(completed)
    assert features.empty and features.attrs["availability"] == "unavailable"
    assert coverage.empty and coverage.attrs["availability"] == "unavailable"


def test_evidence_composition_counts_actual_local_and_rule_records():
    no_alert = assess_mutagenicity(ACETAMINOPHEN)
    no_alert_table = evidence_record_composition(no_alert)
    assert dict(zip(no_alert_table["bucket_id"], no_alert_table["기록 수"])) == {"rule_screen": 1}
    aniline = assess_mutagenicity("Nc1ccccc1")
    table = evidence_record_composition(aniline)
    assert dict(zip(table["bucket_id"], table["기록 수"])) == {"rule_screen": 1}
    assert len(aniline["source_quality_issues"]) == 2
    assert aniline["historical_evidence"] == []
    assert table["기록 수"].sum() == len(aniline["evidence_objects"])
    assert table.attrs["total_records"] == len(aniline["evidence_objects"])


def test_names_tiers_confidence_and_malformed_records_do_not_become_verified_observations():
    records = [
        {"evidence_type": "structural rule match"},
        {"evidence_type": "structural screening observation"},
        {"method": SCREENING_METHOD},
        {"evidence_type": "unverified local assay assertion"},
        {"method": "Unverified local dossier"},
        {"details": {"record_origin": "local_dossier", "source_verified": False}},
        {"source_name": "Verified experimental Ames assay", "source_tier": "experimental", "confidence": "High"},
        {"source_name": SCREENING_METHOD, "source_tier": "qsar"},
        {"source_verified": False},
        {"evidence_type": [], "method": {}, "verification_status": pd.NA},
        None, "malformed record", 7,
    ]
    before = deepcopy(records)
    table = evidence_record_composition(records)
    assert dict(zip(table["bucket_id"], table["기록 수"])) == {"rule_screen": 3, "unverified_local": 3, "other": 7}
    assert table["기록 수"].sum() == len(records)
    assert table.attrs["malformed_records"] == 3
    assert table.attrs["count_basis"].startswith("All supplied record slots")
    assert records[:9] == before[:9]
    assert "verified observations" in table.attrs["count_basis"]


def test_empty_evidence_list_is_distinct_from_unavailable_evidence_inventory():
    empty = evidence_record_composition({"evidence_objects": []})
    assert empty.empty and empty.attrs["availability"] == "available"
    assert empty.attrs["total_records"] == 0
    for value in (None, {}, {"evidence_objects": None}, "bad", {"evidence_objects": {}}, np.array(1)):
        unavailable = evidence_record_composition(value)
        assert unavailable.empty and unavailable.attrs["availability"] == "unavailable"


def test_evidence_dataclasses_are_counted_without_mutation_or_dropped_slots():
    @dataclass
    class Record:
        evidence_type: str = "structural rule match"

    record = Record()
    table = evidence_record_composition([record, {}])
    assert table["기록 수"].sum() == 2
    assert table.attrs["malformed_records"] == 0
    assert record.evidence_type == "structural rule match"
