"""Text exports describe a fresh same-method technical audit, not stale trust."""
import copy
from unittest.mock import patch

from core import qsar
from core.reporting import generate_regulatory_narrative
from core.structure import PARSER_POLICY_VERSION


NITRO = "O=[N+]([O-])c1ccccc1"


def test_actual_valid_report_includes_bound_input_policy_hash_and_fresh_consistency():
    result = qsar.assess_mutagenicity(NITRO, daily_dose_mg=500)
    before = copy.deepcopy(result)
    narrative = generate_regulatory_narrative(result)
    assert f"Input parser policy (snapshot): {PARSER_POLICY_VERSION}" in narrative
    assert result["structure_audit"]["input_sha256"] in narrative
    assert "Fresh stored-rule atom consistency: passed" in narrative
    assert "same-method processing; not identity or biological validation" in narrative
    assert "Rule screening finding: Alert identified" in narrative
    assert "Calculated concentration at entered dose: 20 ppm" in narrative
    assert "500 mg/day" in narrative
    assert result == before


def test_corrupt_both_recorded_atom_maps_fail_fresh_text_audit_despite_cached_pass():
    result = qsar.assess_mutagenicity(NITRO)
    assert result["rule_atom_audit"]["status"] == "passed"
    result["expert_alerts"][0]["matched_atoms"] = [[3, 4, 5]]
    next(row for row in result["screening_inventory"]["rules"] if row["rule_name"] == "Nitro Group")["matched_atoms"] = [[3, 4, 5]]
    narrative = generate_regulatory_narrative(result)
    assert "Fresh stored-rule atom consistency: failed" in narrative
    assert "Rule screening finding: Stored snapshot only; reassessment required." in narrative
    assert "Structural interpretation (stored snapshot only; reassessment required):" in narrative
    assert "Stored findings are not a fresh verified rule claim" in narrative
    assert "Fresh stored-rule atom consistency: passed" not in narrative


def test_legacy_or_missing_audit_metadata_remains_unavailable_in_text():
    result = qsar.assess_mutagenicity(NITRO)
    result.pop("structure_audit")
    narrative = generate_regulatory_narrative(result)
    assert "Fresh stored-rule atom consistency: unavailable" in narrative
    assert "Input parser policy (snapshot): Not recorded" in narrative
    assert "Raw input SHA-256 (snapshot): Not available" in narrative
    assert "Stored snapshot only; reassessment required" in narrative
    empty = generate_regulatory_narrative({})
    assert "Fresh stored-rule atom consistency: unavailable" in empty


def test_partial_execution_is_not_promoted_to_a_fresh_verified_rule_claim():
    broken = dict(qsar.ASHBY_ALERTS["Nitro Group"], smarts="[")
    with patch.dict(qsar.ASHBY_ALERTS, {"Nitro Group": broken}):
        result = qsar.assess_mutagenicity(NITRO)
    narrative = generate_regulatory_narrative(result)
    assert "Fresh stored-rule atom consistency: partial" in narrative
    assert "Stored snapshot only; reassessment required" in narrative


def test_error_input_text_does_not_claim_passed_processing_or_fresh_screening():
    result = qsar.assess_mutagenicity("CC\nname")
    narrative = generate_regulatory_narrative(result)
    assert "Input processing status (snapshot): failed" in narrative
    assert "Fresh stored-rule atom consistency: unavailable" in narrative
    assert "Not performed (screening was not completed)" in narrative
    assert "passed" not in narrative


def test_reporting_reexecutes_only_stored_smarts_and_preserves_ttc_legacy_guard():
    result = qsar.assess_mutagenicity(NITRO)
    result["ttc_info"] = {"limit_ppm": 0.02, "limit_ug_day": 10, "daily_dose_mg": 500}
    with patch.dict(qsar.ASHBY_ALERTS, {}, clear=True):
        narrative = generate_regulatory_narrative(result)
    assert "Fresh stored-rule atom consistency: passed" in narrative
    assert "recalculation required" in narrative
    assert "0.02" not in narrative
