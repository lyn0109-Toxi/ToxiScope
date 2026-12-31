"""Rule matches are screening observations, never calibrated toxicity probabilities."""

import builtins
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rdkit import Chem
from rdkit.Chem import rdMolDescriptors

from core.qsar import (
    EXPERIMENTAL_DB,
    KNOWN_MUTAGENS,
    REFERENCE_REVIEW_VERSION,
    assess_mutagenicity,
    get_experimental_detail,
    get_expert_rule_assessment,
    get_statistical_assessment,
)


ASPIRIN = "CC(=O)OC1=CC=CC=C1C(=O)O"
NITROBENZENE = "c1ccc(cc1)[N+](=O)[O-]"


def assert_no_probability_fields(testcase, value):
    """Check nested evidence/export structures, not just top-level alerts."""
    if isinstance(value, dict):
        for key, item in value.items():
            testcase.assertNotIn("probability", str(key).lower())
            assert_no_probability_fields(testcase, item)
    elif isinstance(value, list):
        for item in value:
            assert_no_probability_fields(testcase, item)


class RuleBasedScreeningTests(unittest.TestCase):
    def test_each_rule_family_reports_atom_matches_without_probability(self):
        examples = (
            ("Nc1ccccc1", "Aromatic Amine"),
            ("Nc1ccc2ccccc2c1", "Fused-Ring Aromatic Amine"),
            (NITROBENZENE, "Nitro Group"),
            ("C1OC1", "Epoxide / Aziridine"),
            ("C1NC1", "Epoxide / Aziridine"),
            ("CCCl", "Alkyl Halide / Acyl Halide"),
            ("CC(=O)Cl", "Alkyl Halide / Acyl Halide"),
        )
        for smiles, expected_alert in examples:
            with self.subTest(smiles=smiles):
                alerts = get_expert_rule_assessment(smiles)
                matching = [a for a in alerts if a["alert"] == expected_alert]
                self.assertTrue(matching, expected_alert)
                atom_count = Chem.MolFromSmiles(smiles).GetNumAtoms()
                for alert in alerts:
                    self.assertIn("rule", alert["method"].lower())
                    self.assertTrue(alert["matched_atoms"])
                    self.assertTrue(all(
                        0 <= index < atom_count
                        for match in alert["matched_atoms"] for index in match
                    ))
                    self.assertNotEqual(alert.get("likelihood"), "Certain")
                assert_no_probability_fields(self, alerts)

    def test_legacy_fragment_entry_point_does_not_execute_optional_statistical_model(self):
        for smiles in (NITROBENZENE, "Nc1ccccc1", ASPIRIN, "invalid"):
            with self.subTest(smiles=smiles):
                with patch("core.qsar_vega.run_vega", side_effect=AssertionError("Explicit model execution required")):
                    self.assertEqual(get_statistical_assessment(smiles), [])
                    result = assess_mutagenicity(smiles)
                self.assertEqual(result["statistical_model"]["run_status"], "not_performed")
                self.assertEqual(result["statistical_model"]["prediction"], "undetermined")

    def test_no_rule_match_remains_unknown_and_needs_review(self):
        result = assess_mutagenicity(ASPIRIN)
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["alerts"], [])
        self.assertEqual(result["expert_alerts"], [])
        self.assertEqual(result["statistical_alerts"], [])
        self.assertEqual(result["statistical_model"]["run_status"], "not_performed")
        self.assertEqual(result["statistical_model"]["prediction"], "undetermined")
        self.assertNotIn("ICH M7 Class", result["class"])
        self.assertIn("rule-based", result["screening_method"].lower())
        self.assertTrue(result["limitations"])
        summary = result["qsar_summary"]
        self.assertNotEqual(summary["expert_call"].lower(), "negative")
        self.assertIn("not performed", summary["statistical_call"].lower())
        self.assertNotIn("concordant", summary["concordance"].lower())
        self.assertIn("no alert", result["structural_explanation"].lower())

    def test_matched_rule_is_screening_alert_not_an_ich_class(self):
        result = assess_mutagenicity(NITROBENZENE)
        self.assertEqual(result["status"], "alert")
        self.assertEqual([a["alert"] for a in result["expert_alerts"]], ["Nitro Group"])
        self.assertEqual(result["statistical_alerts"], [])
        self.assertEqual(result["alerts"], result["expert_alerts"])
        self.assertNotIn("ICH M7 Class", result["class"])
        self.assertIn("not performed", result["qsar_summary"]["statistical_call"].lower())
        self.assertNotIn("concordant", result["qsar_summary"]["concordance"].lower())
        assert_no_probability_fields(self, result)

    def test_shared_drug_substance_motif_never_establishes_control_or_class_four(self):
        # The broad nitro SMARTS matches aromatic and aliphatic environments.
        result = assess_mutagenicity(
            NITROBENZENE, drug_substance_smiles="c1ccccc1CC[N+](=O)[O-]"
        )
        self.assertEqual(result["status"], "alert")
        self.assertNotIn("ICH M7 Class", result["class"])
        self.assertIn("Nitro Group", result["shared_alerts"])
        self.assertIn("review", result["note"].lower())

    def test_invalid_drug_substance_does_not_hide_impurity_alert(self):
        result = assess_mutagenicity(NITROBENZENE, drug_substance_smiles="not a smiles")
        self.assertEqual(result["status"], "alert")
        self.assertTrue(result["expert_alerts"])
        self.assertNotIn("ICH M7 Class", result["class"])
        self.assertEqual(result["shared_alerts"], [])

    def test_invalid_or_empty_structure_is_an_error_not_safe(self):
        for smiles in ("invalid", ""):
            with self.subTest(smiles=smiles):
                result = assess_mutagenicity(smiles)
                self.assertEqual(result["status"], "error")
                self.assertTrue(result["message"])
                self.assertEqual(result["alerts"], [])

    def test_missing_rdkit_is_an_error_not_no_alert(self):
        original_import = builtins.__import__

        def without_rdkit(name, *args, **kwargs):
            if name == "rdkit" or name.startswith("rdkit."):
                raise ImportError("RDKit unavailable in regression test")
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=without_rdkit):
            result = assess_mutagenicity(NITROBENZENE)
        self.assertEqual(result["status"], "error")
        self.assertIn("RDKit", result["message"])
        self.assertEqual(result["alerts"], [])

    def test_conflicting_aniline_dossier_is_quarantined_not_reported_as_assay_evidence(self):
        detail = get_experimental_detail("Nc1ccccc1")
        self.assertIsNone(detail)
        result = assess_mutagenicity("Nc1ccccc1")
        self.assertEqual(result["status"], "alert")
        self.assertNotIn("ICH M7 Class", result["class"])
        self.assertEqual(result["historical_evidence"], [])
        self.assertEqual({issue["record_id"] for issue in result["source_quality_issues"]},
                         {"legacy-aniline-assays", "legacy-aniline-class-hint"})
        for issue in result["source_quality_issues"]:
            self.assertEqual(issue["status"], "quarantined")
            self.assertFalse(issue["used_as_assay_evidence"])
            self.assertFalse(issue["used_for_ich_m7_class"])
            self.assertFalse(issue["negative_result_established"])
            self.assertTrue(issue["review_source_urls"])
        historical_evidence = [
            e for e in result["evidence_objects"]
            if "historical" in e["evidence_type"].lower()
            or "assay" in e["evidence_type"].lower()
            or "dossier" in e["evidence_type"].lower()
        ]
        self.assertEqual(historical_evidence, [])
        self.assertNotIn("reported_ich_m7_class", json.dumps(result))
        self.assertNotIn("assay_data", json.dumps(result))
        # Raw rejected claims remain available for audit, not regular output.
        self.assertEqual(EXPERIMENTAL_DB["Nc1ccccc1"]["assay_data"][0]["source"], "NTP TR-211")
        self.assertEqual(EXPERIMENTAL_DB["Nc1ccccc1"]["verification_status"], "quarantined")
        for alert in result["expert_alerts"]:
            self.assertIn("rule", alert["method"].lower())
        self.assertEqual(result["statistical_alerts"], [])
        assert_no_probability_fields(self, result)

    def test_serialized_results_do_not_retain_fixed_probability_claims(self):
        for smiles in (ASPIRIN, NITROBENZENE, "Nc1ccccc1", "C1OC1", "CCCl"):
            with self.subTest(smiles=smiles):
                result = assess_mutagenicity(smiles)
                assert_no_probability_fields(self, result)
                text = json.dumps(result).lower()
                for misleading in (
                    "estimated probability", "statistical (sar)",
                    "dual-method qsar screen", "concordant positive", "concordant negative",
                ):
                    self.assertNotIn(misleading, text)

    def test_equivalent_smiles_preserve_quarantine_without_reviving_rejected_leads(self):
        self.assertTrue(KNOWN_MUTAGENS)
        for source_smiles, source_record in KNOWN_MUTAGENS.items():
            canonical = Chem.MolToSmiles(Chem.MolFromSmiles(source_smiles), isomericSmiles=True)
            for smiles in (source_smiles, canonical):
                with self.subTest(record=source_record["name"], smiles=smiles):
                    result = assess_mutagenicity(smiles)
                    self.assertIn(result["status"], ("review", "alert"))
                    self.assertNotIn("ICH M7 Class", result["class"])
                    self.assertEqual(result["historical_evidence"], [])
                    self.assertIn(source_record["quarantine_id"],
                                  [item["record_id"] for item in result["source_quality_issues"]])
                    self.assertNotIn("reported_ich_m7_class", json.dumps(result))

    def test_legacy_benzoapyrene_graph_mismatch_is_retained_only_in_quarantine(self):
        source_smiles, raw = next((smiles, record) for smiles, record in KNOWN_MUTAGENS.items()
                                 if record["name"] == "Benzo[a]pyrene")
        self.assertEqual(rdMolDescriptors.CalcMolFormula(Chem.MolFromSmiles(source_smiles)), "C22H14")
        self.assertEqual(raw["verification_status"], "quarantined")
        self.assertIn("C20H12", raw["quarantine_reason"])
        result = assess_mutagenicity(source_smiles)
        self.assertEqual(result["historical_evidence"], [])
        self.assertEqual(result["class"], "Not assigned (expert review required)")

    def test_source_quarantine_does_not_create_a_negative_or_transfer_to_other_graphs(self):
        for smiles in ("CCO", "[2H]N([H])c1ccccc1", "[NH3+]c1ccccc1", "[Na+].Nc1ccccc1"):
            with self.subTest(smiles=smiles):
                result = assess_mutagenicity(smiles)
                self.assertEqual(result["source_quality_issues"], [])
                self.assertEqual(result["historical_evidence"], [])
                self.assertNotIn(result["status"], ("negative", "safe"))
        self.assertEqual(assess_mutagenicity("invalid")["source_quality_issues"], [])

    def test_reference_review_version_is_bound_to_valid_and_error_results(self):
        for smiles in ("CCO", "Nc1ccccc1", "invalid"):
            with self.subTest(smiles=smiles):
                result = assess_mutagenicity(smiles)
                self.assertEqual(result["reference_review_version"], REFERENCE_REVIEW_VERSION)


if __name__ == "__main__":
    unittest.main()
