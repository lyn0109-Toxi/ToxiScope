"""Recognised high-potency cues do not inherit the generic TTC reference."""
from copy import deepcopy
import pytest
from core.qsar import assess_mutagenicity
from core.reporting import generate_regulatory_narrative


@pytest.mark.parametrize("smiles", ["CN(C)N=O", "CN(N=O)C(=O)N", "CN=[N+]([O-])C"])
def test_high_potency_cues_withhold_generic_limits_in_the_assessment_and_report(smiles):
    result = assess_mutagenicity(smiles)
    assert result["expert_alerts"]
    assert result["nitrosamine_review"]["generic_ttc_withheld"] is True
    assert result["ttc_info"]["calculation_status"] == "withheld_cohort_of_concern"
    text = generate_regulatory_narrative(result)
    assert "Withheld for high-potency cohort review" in text
    assert "1000 ppm" not in text and "10 ug/day" not in text
    assert result["class"] == "Not assigned (expert review required)"


def test_precursor_context_remains_separate_from_structural_alert_counts():
    result = assess_mutagenicity("CCNCC")
    assert result["nitrosamine_review"]["status"] == "precursor_context_only"
    assert result["expert_alerts"] == []
    assert result["ttc_info"]["calculation_status"] == "calculated"
    assert result["ttc_info"]["applicability_status"] == "Not established"
