"""Execution provenance and dimensional checks, not toxicology validation."""
import copy
import json
import math
from unittest.mock import patch

import pytest
from rdkit import Chem

from core import qsar


ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"
NITROBENZENE = "O=[N+]([O-])c1ccccc1"


def test_reference_mass_fraction_conversion_matches_micrograms_per_gram():
    result = qsar.calculate_ttc_limit(500)
    assert result["limit_ug_day"] == 10
    assert result["limit_ppm"] == 20.0  # 10 ug / 0.5 g, not 0.02 ug/mg mislabeled ppm
    assert result["limit_ppm_unrounded"] == result["limit_ppm"]
    assert result["daily_dose_mg"] == 500
    assert result["calculation_version"] == qsar.TTC_CALCULATION_VERSION == "ttc-mass-fraction.v2"
    assert result["input_units"]["daily_dose_mg"] == "mg/day"
    assert "ug/g" in result["output_units"]["limit_ppm"]
    assert "1000" in result["calculation_formula"]
    # Reconstruct ug/day from ppm=ug/g and the entered mg/day denominator.
    assert result["limit_ppm"] * result["daily_dose_mg"] / 1000 == result["limit_ug_day"]


@pytest.mark.parametrize("days,intake", [(1, 120), (30, 120), (31, 20), (365, 20), (366, 10), (3650, 10), (3651, 1.5)])
def test_existing_generic_duration_table_is_preserved_with_correct_units(days, intake):
    result = qsar.calculate_ttc_limit(1000, duration_days=days)
    assert result["duration_days"] == days
    assert result["limit_ug_day"] == intake
    assert result["limit_ppm"] == intake  # denominator is exactly one gram/day
    assert result["applicability_status"] == "Not established"
    assert result["substance_specific_ai_established"] is False
    assert "Generic" in result["reference_kind"]
    assert result["reference_source_url"] == "https://www.fda.gov/media/170461/download"
    assert result["limitations"]
    assert any("approximate" in text for text in result["limitations"])


def test_reference_values_are_not_rounded_into_false_zero():
    result = qsar.calculate_ttc_limit(1_000_000, duration_days=3651)
    assert result["limit_ppm"] == pytest.approx(0.0015)
    assert result["limit_ppm"] > 0


@pytest.mark.parametrize("dose", [0, -1, math.nan, math.inf, -math.inf, True, False, None, "500", 1e-320])
def test_invalid_or_unrepresentable_dose_cannot_produce_a_numeric_reference_ppm(dose):
    result = qsar.calculate_ttc_limit(dose)
    assert result["limit_ppm"] == "N/A"
    assert result["limit_ppm_unrounded"] is None
    assert result["calculation_status"] == "not_calculated"
    assert result["input_error"]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("duration", [0, -1, math.nan, math.inf, True, 30.5, "30", None])
def test_invalid_durations_are_not_silently_assigned_a_reference_category(duration):
    with pytest.raises(ValueError, match="duration_days"):
        qsar.calculate_ttc_limit(500, duration_days=duration)


def test_no_alert_inventory_records_the_rules_actually_executed_for_the_structure():
    with patch.object(qsar, "_matched_atoms", wraps=qsar._matched_atoms) as matcher:
        result = qsar.assess_mutagenicity(ACETAMINOPHEN, daily_dose_mg=500)
    inventory = result["screening_inventory"]
    assert matcher.call_count == len(qsar.ASHBY_ALERTS)  # no separate inferred execution pass
    assert inventory["schema"] == "structural-rule-execution.v1"
    assert inventory["execution_status"] == "completed"
    assert inventory["canonical_smiles"] == result["canonical_smiles"]
    assert inventory["rule_count"] == inventory["executed_rule_count"] == len(qsar.ASHBY_ALERTS)
    assert inventory["ruleset_version"] == qsar.SCREENING_RULESET_VERSION
    assert len(inventory["ruleset_fingerprint"]) == 64
    assert len({row["rule_id"] for row in inventory["rules"]}) == inventory["rule_count"]
    assert all(row["execution_status"] == "completed" and row["match_count"] == 0 and row["matched_atoms"] == [] for row in inventory["rules"])
    assert {row["rule_name"] for row in inventory["rules"]} == set(qsar.ASHBY_ALERTS)
    assert all(row["smarts"] == qsar.ASHBY_ALERTS[row["rule_name"]]["smarts"] for row in inventory["rules"])
    assert inventory["limitations"]
    assert result["status"] == "review" and result["class"] == qsar.UNASSIGNED_CLASS
    assert result["ttc_info"]["limit_ppm"] == 20
    json.dumps(result, allow_nan=False)


def test_rule_matches_and_atom_indices_are_identical_to_the_preserved_public_api():
    result = qsar.assess_mutagenicity(NITROBENZENE)
    assert result["expert_alerts"] == qsar.get_expert_rule_assessment(result["canonical_smiles"])
    rows = {row["rule_name"]: row for row in result["screening_inventory"]["rules"]}
    for alert in result["expert_alerts"]:
        row = rows[alert["alert"]]
        assert row["matched_atoms"] == alert["matched_atoms"]
        assert row["match_count"] == len(alert["matched_atoms"])
        assert all(0 <= index < Chem.MolFromSmiles(result["canonical_smiles"]).GetNumAtoms() for match in row["matched_atoms"] for index in match)
    original = copy.deepcopy(result["screening_inventory"])
    result["expert_alerts"][0]["matched_atoms"].clear()
    assert result["screening_inventory"] == original


def test_snapshot_is_stable_and_does_not_change_when_live_rule_inventory_changes():
    first = qsar.assess_mutagenicity(ACETAMINOPHEN)["screening_inventory"]
    assert first == qsar.assess_mutagenicity(ACETAMINOPHEN)["screening_inventory"]
    original = copy.deepcopy(first)
    changed = dict(qsar.ASHBY_ALERTS["Nitro Group"], smarts="[N]")
    with patch.dict(qsar.ASHBY_ALERTS, {"Nitro Group": changed}):
        new = qsar.assess_mutagenicity(ACETAMINOPHEN)["screening_inventory"]
    assert first == original
    assert new["ruleset_fingerprint"] != first["ruleset_fingerprint"]
    first_ids = {row["rule_name"]: row["rule_id"] for row in first["rules"]}
    new_ids = {row["rule_name"]: row["rule_id"] for row in new["rules"]}
    assert first_ids["Nitro Group"] != new_ids["Nitro Group"]
    assert first_ids["Aromatic Amine"] == new_ids["Aromatic Amine"]


def test_invalid_pattern_is_partial_unavailable_not_zero_match_or_complete_coverage():
    broken = dict(qsar.ASHBY_ALERTS["Nitro Group"], smarts="[")
    with patch.dict(qsar.ASHBY_ALERTS, {"Nitro Group": broken}):
        result = qsar.assess_mutagenicity(ACETAMINOPHEN)
    inventory = result["screening_inventory"]
    row = next(row for row in inventory["rules"] if row["rule_name"] == "Nitro Group")
    assert inventory["execution_status"] == "partial"
    assert inventory["rule_count"] == len(qsar.ASHBY_ALERTS)
    assert inventory["executed_rule_count"] == inventory["rule_count"] - 1
    assert row["execution_status"] == "failed" and row["error"]
    assert row["match_count"] is None and row["matched_atoms"] is None
    assert "incomplete" in result["qsar_summary"]["expert_call"].lower()
    assert "incomplete" in result["structural_explanation"].lower()
    assert not any(e["result"] == "No rule matched; mutagenicity undetermined" for e in result["evidence_objects"])


def test_all_patterns_unavailable_cannot_claim_a_completed_no_alert_screen():
    with patch("rdkit.Chem.MolFromSmarts", return_value=None):
        result = qsar.assess_mutagenicity(ACETAMINOPHEN)
    inventory = result["screening_inventory"]
    assert inventory["execution_status"] == "unavailable"
    assert inventory["executed_rule_count"] == 0
    assert all(row["match_count"] is None for row in inventory["rules"])
    assert "incomplete" in result["note"].lower()


def test_invalid_smiles_records_no_rule_execution_instead_of_zero_matches():
    result = qsar.assess_mutagenicity("invalid SMILES")
    inventory = result["screening_inventory"]
    assert result["status"] == "error"
    assert inventory["execution_status"] == "unavailable"
    assert inventory["canonical_smiles"] is None
    assert inventory["executed_rule_count"] == 0
    assert all(row["execution_status"] == "not_performed" and row["match_count"] is None and row["matched_atoms"] is None for row in inventory["rules"])
