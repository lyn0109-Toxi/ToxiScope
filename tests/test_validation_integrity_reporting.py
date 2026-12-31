"""Reports retain technical failure and known reference/rule quarantines."""
import platform

from core.harness import validate_assessment
from core.qsar import assess_mutagenicity
from core.regulatory import build_harnessed_evidence_package
from core.reporting import degradation_quality_narrative, generate_regulatory_narrative


def test_invalid_input_fails_the_workflow_gate():
    package = build_harnessed_evidence_package("Invalid input", "not-a-smiles")
    gates = {row["gate"]: row for row in package["worker_report"]["validation"]["gates"]}
    assert gates["Structure Input"]["status"] == "fail"
    assert package["worker_report"]["validation"]["failed"] >= 1
    assert package["harness_manifest"]["runtime_versions"]["python"] == platform.python_version()
    assert package["harness_manifest"]["runtime_versions"]["rdkit"]


def test_quarantined_assay_report_is_not_an_outcome():
    result = assess_mutagenicity("Nc1ccccc1")
    text = generate_regulatory_narrative(result, "Aniline")
    assert "Quarantined reference: Aniline" in text
    assert "https://ntp.niehs.nih.gov/publications/reports/tr/tr211" in text
    assert "Their exclusion does not establish a negative result or safety" in text
    assert "TA98/TA100" not in text and "Class 2" not in text
    gates = {row["gate"]: row for row in validate_assessment(result)}
    assert gates["Reference Integrity"]["status"] == "review"


def test_old_reference_policy_cannot_pass_integrity_review():
    result = assess_mutagenicity("CCO")
    result.pop("reference_review_version")
    assert "reassessment required" in generate_regulatory_narrative(result)
    gates = {row["gate"]: row for row in validate_assessment(result)}
    assert gates["Reference Integrity"]["status"] == "review"


def test_empty_product_report_keeps_withheld_rules():
    package = build_harnessed_evidence_package("Rule audit", "[H]OC(=O)C")
    text = degradation_quality_narrative(package["degradation_rule_audit"])
    assert "Decarboxylation: quarantined" in text
    assert "empty product lists do not establish stability or absence" in text
    assert "Chemical prediction validated: No" in package["narrative"]


def test_parent_identity_quarantine_survives_the_combined_package_and_text():
    package = build_harnessed_evidence_package("Atorvastatin", "CCO")
    assert package["lookup_review_version"]
    assert any(row["record_id"] == "library:Atorvastatin" for row in package["source_quality_issues"])
    assert "Quarantined reference: Atorvastatin" in package["narrative"]
    assert package["regulatory_profile"]["smiles"] is None
