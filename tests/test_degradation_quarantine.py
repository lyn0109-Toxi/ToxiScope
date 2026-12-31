"""Unsafe legacy transformations cannot reappear through equivalent inputs."""
from copy import deepcopy
import json
from unittest.mock import patch

import pytest

from core.degradation import DEGRADATION_REVIEW_VERSION, build_degradation_review, predict_degradation_products
from core.regulatory import build_harnessed_evidence_package


def rule(review, name):
    return next(row for row in review["rule_audit"]["rules"] if row["rule_name"] == name)


@pytest.mark.parametrize("smiles", ["CC(=O)O", "[H]OC(=O)C", "O=C(O)CC(=O)O", "[H]OC(=O)CC(=O)O"])
def test_decarboxylation_never_runs_for_implicit_or_explicit_H_acids(smiles):
    from rdkit.Chem import AllChem
    original = AllChem.ReactionFromSmarts
    def permitted_only(smarts):
        assert "[H:4]" not in smarts, "The quarantined decarboxylation rule must never execute"
        return original(smarts)
    with patch("rdkit.Chem.AllChem.ReactionFromSmarts", side_effect=permitted_only):
        review = build_degradation_review(smiles)
    assert review["products"] == []
    quarantined = rule(review, "Decarboxylation")
    assert quarantined["execution_status"] == "quarantined"
    assert "create carbon" in quarantined["quarantine_reason"]
    assert quarantined["outcomes"] == []


@pytest.mark.parametrize("smiles", ["C[N+](=O)[O-]", "O=[N+]([O-])c1ccccc1"])
def test_charged_nitro_products_are_not_generated_or_screened(smiles):
    review = build_degradation_review(smiles)
    assert review["products"] == []
    assert rule(review, "Aromatic Nitro Reduction")["execution_status"] == "quarantined"


@pytest.mark.parametrize("smiles,name", [
    ("O=C1OCCC1", "Acid Hydrolysis (Ester)"),
    ("C1CCOC1=O", "Acid Hydrolysis (Ester)"),
    ("O=C1NCCC1", "Base Hydrolysis (Amide)"),
    ("C1CCNC1=O", "Base Hydrolysis (Amide)"),
])
def test_cyclic_hydrolysis_is_withheld_before_duplicated_chain_products(smiles, name):
    review = build_degradation_review(smiles)
    assert review["products"] == []
    blocked = rule(review, name)
    assert blocked["execution_status"] == "quarantined_for_input"
    assert "duplicates ring-chain atoms" in blocked["quarantine_reason"]
    assert blocked["outcomes"] == []


@pytest.mark.parametrize("smiles,expected", [
    ("CC(=O)OC", {"CC(=O)O", "CO"}),
    ("CC(=O)NCC", {"CC(=O)O", "CCN"}),
    ("COC(=O)c1ccccc1", {"O=C(O)c1ccccc1", "CO"}),
])
def test_allowed_simple_acyclic_hypotheses_have_only_technical_balance(smiles, expected):
    review = build_degradation_review(smiles)
    assert {product["smiles"] for product in review["products"]} == expected
    for product in review["products"]:
        assert product["balance_audit"]["status"] == "passed"
        assert "not chemical" in product["balance_audit"]["scope"]
        assert product["formation_status"] == "Not established"
        assert product["class"] == "Not assigned (expert review required)"
        assert product["reaction_outcome_id"]
        assert product["degradation_review_version"] == DEGRADATION_REVIEW_VERSION
    assert review["rule_audit"]["chemical_prediction_validated"] is False
    assert predict_degradation_products(smiles) == review["products"]


def test_disconnected_carbon_fragment_loss_is_blocked_by_complete_outcome_gate():
    review = build_degradation_review("CC(=O)OC.CC")
    assert review["products"] == []
    assert review["rule_audit"]["blocked_outcome_count"] == 1
    assert rule(review, "Acid Hydrolysis (Ester)")["execution_status"] == "quarantined_outcomes"
    outcome = rule(review, "Acid Hydrolysis (Ester)")["outcomes"][0]
    assert outcome["status"] == "quarantined"
    assert outcome["balance_audit"]["status"] == "failed"
    assert outcome["balance_audit"]["expected_atoms"]["Z6:isotope0"] == 5
    assert outcome["balance_audit"]["observed_atoms"]["Z6:isotope0"] == 3


def test_allowed_hydrolysis_retains_carbon_isotope_in_balance_audit():
    review = build_degradation_review("[13CH3]C(=O)OC")
    assert {product["smiles"] for product in review["products"]} == {"[13CH3]C(=O)O", "CO"}
    balance = rule(review, "Acid Hydrolysis (Ester)")["outcomes"][0]["balance_audit"]
    assert balance["expected_atoms"]["Z6:isotope13"] == balance["observed_atoms"]["Z6:isotope13"] == 1


def test_package_exports_quarantine_audit_even_when_products_are_empty():
    package = build_harnessed_evidence_package("Audit acid fixture", "[H]OC(=O)C")
    assert package["degradation_products"] == []
    assert package["degradation_review_version"] == DEGRADATION_REVIEW_VERSION
    audit = package["degradation_rule_audit"]
    assert audit["version"] == DEGRADATION_REVIEW_VERSION
    assert audit["quarantined_rule_count"] == 2
    assert audit["chemical_prediction_validated"] is False
    assert audit["formation_established"] is False
    assert json.loads(json.dumps(audit, allow_nan=False)) == audit
    before = deepcopy(audit)
    audit["rules"][0]["rule_snapshot"]["smarts"] = "changed export"
    assert build_harnessed_evidence_package("Audit acid fixture", "[H]OC(=O)C")["degradation_rule_audit"] == before
