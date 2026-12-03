from __future__ import annotations

from typing import Any
from copy import deepcopy

from .compendial import match_known_impurities
from .evidence import make_evidence, sort_evidence
from .qsar import assess_mutagenicity
from .structure import canonical_molecule_from_smiles


DEGRADATION_RULES = {
    "Acid Hydrolysis (Ester)": {
        "smarts": "[CX3:1](=[OX1:2])[OX2:3][CX4:4]>>[CX3:1](=[OX1:2])[OX2:3].[OX2][CX4:4]",
        "condition": "Acidic stress (pH < 2), heat",
        "rationale": "Acid-catalyzed substitution at the carbonyl center; relevant to prodrugs, esters, and lactone-forming systems.",
        "reg_significance": "Evaluate under ICH Q3A/Q3B thresholds and stability-indicating method expectations.",
        "risk_level": "High",
    },
    "Base Hydrolysis (Amide)": {
        "smarts": "[CX3:1](=[OX1:2])[NX3:3][CX4:4]>>[CX3:1](=[OX1:2])[OX2].[NX3:3][CX4:4]",
        "condition": "Basic stress (pH > 10), prolonged heat",
        "rationale": "Base-promoted amide cleavage can produce amines/acids that require identity and impurity qualification.",
        "reg_significance": "Potential process or degradation impurity depending on formation route.",
        "risk_level": "Medium",
    },
    "Aromatic Nitro Reduction": {
        "smarts": "[N+:1](=[O:2])[O-:3]>>[NX3:1]([H])[H]",
        "condition": "Reducing agents or anaerobic conditions",
        "rationale": "Implemented nitro-to-amine graph rule hypothesis; its SMARTS does not require an aromatic attachment and generated nitrogen may retain charge.",
        "reg_significance": "Potential structural-alert formation pathway requiring qualified review; no ICH M7 class established.",
        "risk_level": "Critical",
    },
    "Decarboxylation": {
        "smarts": "[CX3:1](=[OX1:2])[OX2:3][H:4]>>[CX4:1].[OX1]=[CX3]=[OX1]",
        "condition": "Thermal stress or acid catalysis",
        "rationale": "Loss of carbon dioxide may change potency and impurity profile.",
        "reg_significance": "Usually Q3A/Q3B qualification unless a mutagenic alert is introduced.",
        "risk_level": "Medium",
    },
}


LOCAL_REFERENCE_LIMITATIONS = [
    "Legacy local impurity reference only; source content, chemical identity and pharmacopoeial inclusion have not been independently verified.",
    "A name-linked candidate does not establish that the submitted parent forms this product or that the product was observed in a sample.",
]
REACTION_PREDICTION_LIMITATIONS = [
    "Implemented reaction SMARTS generates graph hypotheses only; no experimental formation, mechanistic validity or product identity is established.",
    "Suggested stress conditions were not evaluated; reaction rates, yields and product presence are not predicted.",
    "Legacy review priority is an uncalibrated heuristic, not a clinical or mutagenic risk estimate or a regulatory classification.",
    "Reaction fragments are screened separately; no complete reaction balance or actual mixture composition is established.",
]


def known_degradation_products(parent_name: str | None, *, parent_smiles: str | None = None) -> list[dict[str, Any]]:
    """Return unverified name-linked local leads, never confirmed degradants."""
    products = []
    for match in match_known_impurities(parent_name, parent_smiles):
        if not {"exact_name", "exact_alias"}.intersection(match.get("match_bases", [])):
            continue
        origin = (match.get("origin") or "").lower()
        source_category = (match.get("evidence_source_category") or "").lower()
        if (
            "degradation" in origin
            or "oxidative" in origin
            or "related substance" in origin
            or "pharmacopeia" in source_category
            or "stability" in source_category
            or "lactone" in match.get("name", "").lower()
        ):
            products.append(match)
    return products


def _structure_assessment(toxicity: dict[str, Any]) -> dict[str, Any] | None:
    """Keep product-specific graph context; parent/default TTC is not copied."""
    if not toxicity.get("canonical_smiles"):
        return None
    keys = ("status", "canonical_smiles", "screening_method", "structure_audit", "screening_inventory", "expert_alerts", "rule_atom_audit")
    return deepcopy({key: toxicity.get(key) for key in keys})


def _known_product_result(item: dict[str, Any]) -> dict[str, Any]:
    smiles = item.get("smiles")
    toxicity = assess_mutagenicity(smiles, compound_name=item["name"]) if smiles else {
        "class": "Not assigned (expert review required)",
        "status": "review",
        "screening_method": "Rule-based structural alert screening",
        "limitations": ["Structure not loaded; screening was not performed and a local library class cannot establish an ICH M7 classification."],
        "alerts": [],
        "evidence_objects": [],
        "structural_explanation": "Structure not loaded; rule-based screening was not performed. " + ("Unverified local note: " + item["issue"] if item.get("issue") else "Local source and formation assertions require review."),
    }
    local_record = {
        **deepcopy(item),
        "origin_kind": "legacy_local_reference",
        "verification_status": "unverified",
        "source_verified": False,
        "identity_verified": False,
        "is_observed_evidence": False,
        "formation_status": "Not established",
        "classification_status": "Local library class assertion; not independently verified or assigned by screening.",
    }
    if not smiles:
        risk_basis = "Structure not loaded; structural screening was not performed. Mutagenic risk is undetermined."
    elif toxicity.get("status") == "error":
        risk_basis = "Structural screening did not complete. Mutagenic risk is undetermined."
    elif toxicity.get("expert_alerts"):
        risk_basis = "Structural rule match requires expert review; mutagenicity and final ICH M7 class remain undetermined."
    else:
        risk_basis = "Limited structural screening does not establish mutagenic risk; review supporting source evidence."
    limitations = list(toxicity.get("limitations", [])) + LOCAL_REFERENCE_LIMITATIONS
    evidence = list(toxicity.get("evidence_objects", []))
    evidence.append(
        make_evidence(
            compound=item["name"],
            smiles=smiles,
            evidence_type="unverified local impurity reference",
            endpoint="candidate impurity identity and origin",
            result="Unverified local candidate; formation in the submitted parent or sample is not established",
            source_tier="inference",
            source_name=item.get("source_name") or "Legacy local impurity reference (unverified)",
            source_url=item.get("source_url"),
            reasoning="Unverified local note: " + (item.get("issue") or "Candidate impurity entry found in the local library.") + " The source, identity, formation and class assertions have not been independently verified.",
            confidence="Low",
            regulatory_mapping=["FDA ANDA impurities guidance", "ICH Q3A/Q3B", "ICH M7(R2) if mutagenic alert is present"],
            details=local_record,
        )
    )
    return {
        "pathway": "Unverified local impurity reference",
        "condition": "Unverified local origin assertion: " + item["origin"] if item.get("origin") else "Formation conditions not established",
        "rationale": "Unverified local note: " + item["issue"] if item.get("issue") else "Local candidate only; source and formation require review.",
        "significance": "Verify the cited source, exact identity, relevant monograph scope and product-specific analytical evidence before using this local candidate in an impurity assessment.",
        "origin_kind": "legacy_local_reference",
        "verification_status": "unverified",
        "source_verified": False,
        "identity_verified": False,
        "is_observed_evidence": False,
        "formation_status": "Not established",
        "risk": "Review needed",
        "risk_basis": risk_basis + " An unverified local reference is not observed formation evidence or a clinical risk estimate.",
        "name": item["name"],
        "source_url": item.get("source_url"),
        "source_name": item.get("source_name"),
        "evidence_source_category": item.get("evidence_source_category"),
        "smiles": smiles or "Structure not loaded",
        "class": toxicity.get("class"),
        "status": toxicity.get("status"),
        "screening_method": toxicity.get("screening_method"),
        "limitations": limitations,
        "known_match": local_record,
        "source_assertions": deepcopy(item),
        "evidence_objects": sort_evidence(evidence),
        "structural_explanation": toxicity.get("structural_explanation"),
        "structure_assessment": _structure_assessment(toxicity),
    }


def predict_degradation_products(smiles: str, parent_name: str | None = None) -> list[dict[str, Any]]:
    """Combine unverified local candidates and implemented rule hypotheses."""
    mol, parent_audit = canonical_molecule_from_smiles(smiles)
    products = [_known_product_result(item) for item in known_degradation_products(parent_name, parent_smiles=smiles)]
    for product in products:
        product["parent_structure_audit"] = deepcopy(parent_audit)
    if mol is None:
        return products

    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
        from rdkit import RDLogger
    except ImportError:
        return products

    RDLogger.DisableLog("rdApp.warning")

    seen_smiles = {Chem.MolToSmiles(mol)}
    for product in products:
        if product.get("smiles") and product["smiles"] != "Structure not loaded":
            seen_smiles.add(product["smiles"])

    for name, data in DEGRADATION_RULES.items():
        rxn = AllChem.ReactionFromSmarts(data["smarts"])
        if rxn is None:
            continue
        outcomes = rxn.RunReactants((mol,))
        for outcome in outcomes:
            for prod_mol in outcome:
                try:
                    Chem.SanitizeMol(prod_mol)
                    product_smiles = Chem.MolToSmiles(prod_mol)
                except Exception:
                    continue
                if product_smiles in seen_smiles:
                    continue
                rule_label = "Nitro reduction" if name == "Aromatic Nitro Reduction" else name
                product_name = f"{rule_label} SMARTS hypothesis product"
                limitations = REACTION_PREDICTION_LIMITATIONS.copy()
                if name == "Aromatic Nitro Reduction":
                    limitations.append("The legacy 'Aromatic Nitro Reduction' SMARTS also matches aliphatic nitro groups and may retain nitrogen charge; an aromatic amine or toxicological outcome must not be assumed.")
                toxicity = assess_mutagenicity(product_smiles, compound_name=product_name)
                pathway_evidence = make_evidence(
                    compound=product_name,
                    smiles=product_smiles,
                    evidence_type="predicted degradation product",
                    endpoint="implemented reaction-rule graph hypothesis",
                    result="Rule-generated candidate; formation not observed or validated",
                    source_tier="inference",
                    source_name="RDKit reaction SMARTS degradation rule",
                    reasoning=data["rationale"] + " This is an implemented rule hypothesis, not an observed or validated degradation pathway.",
                    confidence="Low",
                    regulatory_mapping=["ICH Q1A/Q1B/Q1E", "ICH Q3A/Q3B", "ICH M7(R2) if alerting"],
                    details={**deepcopy(data), "rule_name": name, "rule_snapshot": deepcopy(data), "origin_kind": "reaction_prediction",
                             "is_observed_evidence": False, "formation_status": "Not established",
                             "legacy_review_priority": data["risk_level"], "limitations": limitations.copy()},
                )
                products.append(
                    {
                        "pathway": f"{rule_label} SMARTS hypothesis",
                        "condition": "Suggested context, not evaluated: " + data["condition"],
                        "rationale": "Implemented rule hypothesis: " + data["rationale"],
                        "significance": "Rule-generated candidate only; source, experimental formation and relevance require qualified review. " + data["reg_significance"],
                        "origin_kind": "reaction_prediction",
                        "is_observed_evidence": False,
                        "formation_status": "Not established",
                        "legacy_rule_name": name,
                        "legacy_review_priority": data["risk_level"],
                        "risk": "Review needed",
                        "risk_basis": "Uncalibrated reaction-rule heuristic only; neither clinical nor mutagenic risk is estimated, and product formation is not established.",
                        "name": product_name,
                        "smiles": product_smiles,
                        "class": toxicity.get("class"),
                        "status": toxicity.get("status"),
                        "screening_method": toxicity.get("screening_method"),
                        "limitations": list(toxicity.get("limitations", [])) + limitations,
                        "parent_structure_audit": deepcopy(parent_audit),
                        "evidence_objects": sort_evidence([pathway_evidence] + toxicity.get("evidence_objects", [])),
                        "structural_explanation": toxicity.get("structural_explanation"),
                        "structure_assessment": _structure_assessment(toxicity),
                    }
                )
                seen_smiles.add(product_smiles)
    return products
