"""Reference leads and implemented reaction rules cannot establish formation."""
from copy import deepcopy
import json
from unittest.mock import patch

import pytest
from rdkit import Chem

from core import compendial
from core.degradation import DEGRADATION_RULES, _known_product_result, predict_degradation_products
from core.harness import build_worker_report, get_harness_manifest, validate_package
from core.ontology import classify_degradation_risk
from core.structure import audit_rule_atoms


@pytest.fixture
def legacy_reference(monkeypatch):
    record = {
        "id": "USP / EP legacy identifier assertion", "name": "Synthetic local impurity",
        "origin": "Oxidative degradation", "evidence_source_category": "pharmacopeia-style supplier listing",
        "smiles": "c1ccccc1[N+](=O)[O-]", "class": 3,
        "source_name": "Vendor claiming USP / EP related compound identity",
        "source_url": "https://example.invalid/vendor-reference", "issue": "Unverified legacy origin note",
        "nested": {"raw_source_notes": ["original assertion"]},
    }
    library = {"Demo Parent": {"smiles": "CCO", "impurities": [record]}}
    monkeypatch.setattr(compendial, "PHARMACOPEIA_DB", library)
    return record


def test_vendor_reference_is_inference_and_not_observed_or_compendial_evidence(legacy_reference):
    product = _known_product_result(legacy_reference)
    assert product["origin_kind"] == "legacy_local_reference"
    assert product["risk"] == "Review needed"
    assert product["source_verified"] is product["identity_verified"] is False
    assert product["verification_status"] == "unverified"
    assert product["is_observed_evidence"] is False
    assert product["formation_status"] == "Not established"
    reference = next(e for e in product["evidence_objects"] if e["evidence_type"] == "unverified local impurity reference")
    assert reference["source_tier"] == "inference" and reference["source_tier_rank"] == 6
    assert reference["confidence"] == "Low"
    assert reference["source_url"] == legacy_reference["source_url"]
    assert reference["source_name"] == legacy_reference["source_name"]
    assert reference["details"]["verification_status"] == "unverified"
    assert reference["details"]["origin_kind"] == "legacy_local_reference"
    assert reference["details"]["identity_verified"] is reference["details"]["is_observed_evidence"] is False
    assert "not established" in reference["result"]
    assert "not observed formation evidence" in product["risk_basis"]
    assert not any(e["source_tier"] == "compendial" for e in product["evidence_objects"])


def test_legacy_assertions_are_retained_without_mutating_the_source(legacy_reference):
    before = deepcopy(legacy_reference)
    product = _known_product_result(legacy_reference)
    assert product["source_assertions"] == before
    assert product["known_match"]["class"] == 3
    assert product["class"] == "Not assigned (expert review required)"
    assert product["evidence_source_category"] == before["evidence_source_category"]
    product["source_assertions"]["nested"]["raw_source_notes"].append("changed output")
    product["known_match"]["nested"]["raw_source_notes"].append("changed output")
    assert legacy_reference == before


def test_missing_source_and_structure_have_no_known_or_compendial_fallback():
    product = _known_product_result({"name": "Synthetic missing structure", "class": 5})
    assert product["pathway"] == "Unverified local impurity reference"
    assert product["condition"] == "Formation conditions not established"
    assert product["structure_assessment"] is None
    assert product["status"] == "review" and product["risk"] == "Review needed"
    reference = product["evidence_objects"][0]
    assert reference["source_name"] == "Legacy local impurity reference (unverified)"
    assert reference["source_tier"] == "inference"
    assert "Known USP/EP/DMF" not in json.dumps(product)


@pytest.mark.parametrize("parent,graph_status", [("OCC", "match"), ("CCN", "mismatch"), ("CCO trailing-name", "unavailable")])
def test_name_leads_keep_parent_context_without_verifying_identity(legacy_reference, parent, graph_status):
    products = predict_degradation_products(parent, parent_name="Demo Parent")
    assert len(products) == 1
    product = products[0]
    binding = product["known_match"]["parent_binding"]
    assert binding["graph_status"] == graph_status
    assert binding["identity_verified"] is False and binding["source_verified"] is False
    assert product["parent_structure_audit"]["input_smiles"] == parent
    assert product["formation_status"] == "Not established"
    context = product["structure_assessment"]
    assert context["structure_audit"]["input_smiles"] == legacy_reference["smiles"]
    assert context["canonical_smiles"] != binding["submitted_canonical_smiles"]
    assert audit_rule_atoms(context)["status"] == "passed"
    assert "ttc_info" not in context and "daily_dose_mg" not in context


def test_rejected_parent_never_runs_reactions_or_promotes_name_leads(legacy_reference):
    with patch("rdkit.Chem.AllChem.ReactionFromSmarts", side_effect=AssertionError("Rejected graph cannot run reactions")):
        product, = predict_degradation_products("CCO trailing-name", parent_name="Demo Parent")
    assert product["origin_kind"] == "legacy_local_reference"
    assert product["risk"] == "Review needed"
    assert product["parent_structure_audit"]["status"] == "failed"
    assert product["known_match"]["parent_binding"]["submitted_processing_status"] == "failed"
    assert product["source_verified"] is False and product["is_observed_evidence"] is False
    assert predict_degradation_products("CCO trailing-name", parent_name="Demo") == []


def test_reaction_hypotheses_retain_exact_rule_and_priority_without_risk_claims():
    before = deepcopy(DEGRADATION_RULES)
    products = predict_degradation_products("COC(=O)C")
    assert {product["smiles"] for product in products} == {"CC(=O)O", "CO"}
    for product in products:
        assert product["origin_kind"] == "reaction_prediction"
        assert product["legacy_review_priority"] == "High"
        assert product["risk"] == "Review needed"
        assert product["is_observed_evidence"] is False
        assert product["formation_status"] == "Not established"
        assert "SMARTS hypothesis" in product["pathway"]
        assert "uncalibrated" in " ".join(product["limitations"]).lower()
        evidence = next(e for e in product["evidence_objects"] if e["evidence_type"] == "predicted degradation product")
        assert evidence["source_tier"] == "inference"
        assert evidence["details"]["rule_snapshot"] == before[product["legacy_rule_name"]]
        # Preserve the previous public rule-detail keys as raw implementation metadata.
        assert all(evidence["details"][key] == value for key, value in before[product["legacy_rule_name"]].items())
        assert evidence["details"]["is_observed_evidence"] is False
        assert "not observed or validated" in evidence["result"]
        context = product["structure_assessment"]
        assert context["canonical_smiles"] == product["smiles"]
        assert audit_rule_atoms(context)["status"] == "passed"
        assert "ttc_info" not in context and "ttc_info" not in product
    assert DEGRADATION_RULES == before
    assert classify_degradation_risk(products)[0] == "Review needed"


@pytest.mark.parametrize("smiles", ["C[N+](=O)[O-]", "c1ccccc1[N+](=O)[O-]"])
def test_actual_nitro_rule_scope_and_charged_product_are_disclosed(smiles):
    product, = predict_degradation_products(smiles)
    assert product["legacy_rule_name"] == "Aromatic Nitro Reduction"
    assert product["pathway"] == "Nitro reduction SMARTS hypothesis"
    assert product["legacy_review_priority"] == "Critical" and product["risk"] == "Review needed"
    assert Chem.GetFormalCharge(Chem.MolFromSmiles(product["smiles"])) == 1
    assert product["structure_assessment"]["structure_audit"]["summary"]["formal_charge"] == 1
    assert any("also matches aliphatic nitro groups" in text and "may retain nitrogen charge" in text for text in product["limitations"])
    assert "not a clinical or mutagenic risk estimate" in " ".join(product["limitations"])
    assert all(e["compound"] == "Nitro reduction SMARTS hypothesis product" for e in product["evidence_objects"])


@pytest.mark.parametrize("known,products", [([], []), ([{"source_url": "https://example.invalid/vendor"}], []),
                                           ([], [{"origin_kind": "reaction_prediction"}])])
def test_harness_counts_never_pass_source_coverage_or_formation(known, products):
    package = {"known_impurity_matches": known, "degradation_products": products}
    gates = {g["gate"]: g for g in validate_package(package)}
    assert gates["Known Impurity Search"]["status"] == "review"
    assert gates["Degradation Assessment"]["status"] == "review"
    assert f"{len(known)} local reference candidate(s)" in gates["Known Impurity Search"]["detail"]
    assert "empty result does not establish absence" in gates["Known Impurity Search"]["detail"]
    assert "software output only" in gates["Degradation Assessment"]["detail"]
    assert "not validated" in gates["Degradation Assessment"]["detail"]
    report = build_worker_report(package)
    assert report["summary"]["known_impurity_count"] == len(known)
    assert report["summary"]["degradation_product_count"] == len(products)
    assert "not scientific validation" in report["validation"]["scope"]
    assert json.dumps(report)
    manifest = get_harness_manifest()
    assert manifest["version"] == "v4.7.0" and manifest["policy"] == "R01-R13"
    assert [rule["id"] for rule in manifest["rules"]] == [f"R{number:02d}" for number in range(1, 14)]
