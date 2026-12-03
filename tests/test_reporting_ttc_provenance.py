"""Text exports must not revive unversioned TTC unit errors."""
import copy
import math

import pytest

from core.qsar import TTC_CALCULATION_VERSION, assess_mutagenicity, calculate_ttc_limit
from core.regulatory import build_harnessed_evidence_package
from core.reporting import generate_regulatory_narrative


ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"


def concentration_line(narrative):
    return next(line for line in narrative.splitlines() if line.startswith("- Calculated concentration at entered dose:"))


def test_narrative_preserves_correct_concentration_and_snapshot_input_provenance():
    result = assess_mutagenicity(ACETAMINOPHEN, daily_dose_mg=500)
    before = copy.deepcopy(result)
    narrative = generate_regulatory_narrative(result, "Synthetic acetaminophen example")
    assert concentration_line(narrative).endswith("20 ppm")
    assert "Entered drug daily dose (snapshot): 500 mg/day" in narrative
    assert "Treatment duration (snapshot): 3650 dosing days" in narrative
    assert "limit_ppm = limit_ug_day * 1000 / daily_dose_mg" in narrative
    assert f"Calculation version: {TTC_CALCULATION_VERSION}" in narrative
    assert "Applicability: Not established; generic reference only" in narrative
    assert "not a substance-specific acceptable intake or dosing recommendation" in narrative
    assert result == before


@pytest.mark.parametrize("version", [None, "", "ttc-mass-fraction.v1", "future-unknown-version"])
def test_direct_public_reporting_call_hides_legacy_or_unknown_numeric_ppm(version):
    ttc = {"limit_ug_day": 10, "limit_ppm": 0.02, "duration_days": 3650, "daily_dose_mg": 500}
    if version is not None:
        ttc["calculation_version"] = version
    narrative = generate_regulatory_narrative({"ttc_info": ttc})
    assert "recalculation required" in concentration_line(narrative).lower()
    assert "0.02" not in narrative
    assert not concentration_line(narrative).endswith("ppm")


@pytest.mark.parametrize("dose", [0, -1, math.nan, math.inf])
def test_invalid_reference_inputs_are_not_promoted_to_calculated_concentration(dose):
    ttc = calculate_ttc_limit(dose)
    narrative = generate_regulatory_narrative({"ttc_info": ttc})
    line = concentration_line(narrative)
    assert "N/A" in line and "not calculated" in line
    assert not line.endswith("ppm")
    assert "Applicability: Not established" in narrative


@pytest.mark.parametrize("mutation", [
    {"limit_ppm": 0.02}, {"daily_dose_mg": None}, {"duration_days": 0},
    {"limit_ppm": math.inf}, {"calculation_status": "not_calculated"},
])
def test_current_version_alone_cannot_promote_inconsistent_or_partial_snapshot(mutation):
    ttc = calculate_ttc_limit(500)
    ttc.update(mutation)
    narrative = generate_regulatory_narrative({"ttc_info": ttc})
    assert "N/A" in concentration_line(narrative)
    assert not concentration_line(narrative).endswith("ppm")


def test_missing_ttc_does_not_create_numeric_provenance():
    narrative = generate_regulatory_narrative({"status": "error"})
    assert "recalculation required" in concentration_line(narrative).lower()
    assert "dose (snapshot): Not available" in narrative
    assert "duration (snapshot): Not available" in narrative


def test_public_package_text_export_uses_versioned_snapshot_and_correct_units():
    package = build_harnessed_evidence_package("Synthetic acetaminophen example", ACETAMINOPHEN, daily_dose_mg=500)
    assert concentration_line(package["narrative"]).endswith("20 ppm")
    assert package["assessment"]["ttc_info"]["calculation_version"] in package["narrative"]
    assert "500 mg/day" in package["narrative"]
