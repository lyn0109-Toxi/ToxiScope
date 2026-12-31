from copy import deepcopy

from .compendial import (
    GUIDELINE_SOURCES,
    PHARMACOPEIA_DB,
    get_pharmacopeia_info,
    get_regulatory_profile,
    match_known_impurities,
)
from .degradation import DEGRADATION_REVIEW_VERSION, DEGRADATION_RULES, build_degradation_review, predict_degradation_products
from .identity import LOOKUP_REVIEW_VERSION, get_smiles_from_name
from .harness import build_worker_report, get_harness_manifest, validate_assessment, validate_package
from .qsar import (
    ASHBY_ALERTS,
    EXPERIMENTAL_DB,
    KNOWN_MUTAGENS,
    assess_mutagenicity,
    attach_statistical_result,
    calculate_ttc_limit,
    get_experimental_detail,
    get_expert_rule_assessment,
    get_statistical_assessment,
)
from .reporting import degradation_quality_narrative, generate_regulatory_narrative
from .pharmacopoeia import SCHEMA as PHARMACOPOEIAL_REVIEW_SCHEMA, build_pharmacopoeial_review, pharmacopoeial_review_text
from .impurities import build_impurity_inventory, impurity_inventory_text
from .intake_review import build_intake_classification_review, replay_intake_review, intake_review_text


def assess_genotoxicity(smiles, drug_substance_smiles=None, daily_dose_mg=10, compound_name="Submitted compound"):
    """
    Backward-compatible public function used by the Streamlit app.

    The implementation returns limited rule-based screening for evidence review,
    not a statistical model, mutagenicity probability, or final ICH M7 class:
    - alerts
    - expert_alerts
    - statistical_alerts (empty compatibility field; no statistical model)
    - qsar_summary (legacy key with explicit screening limitations)
    - screening_method and limitations
    - structural_explanation
    - evidence_objects
    - ttc_info
    """
    result = assess_mutagenicity(
        smiles=smiles,
        drug_substance_smiles=drug_substance_smiles,
        daily_dose_mg=daily_dose_mg,
        compound_name=compound_name,
    )
    result["harness_manifest"] = get_harness_manifest()
    result["validation_gates"] = validate_assessment(result)
    return result


def build_evidence_package(compound_name, smiles, daily_dose_mg=10, *, dosage_form=None):
    assessment = assess_genotoxicity(smiles, daily_dose_mg=daily_dose_mg, compound_name=compound_name or "Submitted compound")
    known_matches = match_known_impurities(compound_name, smiles)
    degradation_review = build_degradation_review(smiles, parent_name=compound_name)
    degradants = degradation_review["products"]
    regulatory_profile = get_regulatory_profile(compound_name, smiles)
    source_quality_issues = list(assessment.get("source_quality_issues") or []) + list(regulatory_profile.get("source_quality_issues") or [])
    compendial_review = build_pharmacopoeial_review(compound_name, smiles, dosage_form=dosage_form)
    impurity_inventory = build_impurity_inventory(compendial_review, degradants)
    package = {
        "assessment": assessment,
        "lookup_review_version": LOOKUP_REVIEW_VERSION,
        "source_quality_issues": source_quality_issues,
        "known_impurity_matches": known_matches,
        "degradation_products": degradants,
        "degradation_review_version": DEGRADATION_REVIEW_VERSION,
        "degradation_rule_audit": degradation_review["rule_audit"],
        "regulatory_profile": regulatory_profile,
        "regulatory_source_map": regulatory_profile.get("regulatory_sources", []),
        "guideline_sources": GUIDELINE_SOURCES,
        "source_review_version": PHARMACOPOEIAL_REVIEW_SCHEMA,
        "pharmacopoeial_review": compendial_review,
        "impurity_inventory": impurity_inventory,
        "narrative": generate_regulatory_narrative({**assessment, "source_quality_issues": source_quality_issues}, compound_name or "the submitted compound") + "\n\n" + degradation_quality_narrative(degradation_review["rule_audit"]) + "\n\n" + pharmacopoeial_review_text(compendial_review) + "\n\n" + impurity_inventory_text(impurity_inventory),
        "harness_manifest": get_harness_manifest(),
    }
    package["intake_classification_review"] = build_intake_classification_review(assessment)
    package["narrative"] += "\n\n" + intake_review_text(assessment, package["intake_classification_review"])
    return package


def build_harnessed_evidence_package(compound_name, smiles, daily_dose_mg=10, project_id="TXS-2026-001", analyst="Lee Young-nam", *, dosage_form=None):
    package = build_evidence_package(compound_name, smiles, daily_dose_mg=daily_dose_mg, dosage_form=dosage_form)
    package["validation_gates"] = validate_package(package)
    package["worker_report"] = build_worker_report(package, project_id=project_id, analyst=analyst)
    package["harness_manifest"] = package["worker_report"]["harness"]
    return package


def attach_package_model_result(package, model_result, *, compound_name=None):
    """Refresh model-dependent exports, preserving the parent/source snapshot."""
    updated = deepcopy(package)
    if not isinstance(updated.get("assessment"), dict):
        raise ValueError("An existing structural assessment is required.")
    previous = updated["assessment"].get("statistical_model")
    assessment = attach_statistical_result(updated["assessment"], model_result)
    if isinstance(previous, dict) and previous.get("run_status") not in (None, "not_performed"):
        history = updated.get("previous_statistical_model_snapshots", [])
        updated["previous_statistical_model_snapshots"] = (history if isinstance(history, list) else [])[-2:] + [deepcopy(previous)]
    updated["assessment"] = assessment
    saved_review = updated.get("intake_classification_review")
    updated["intake_classification_review"] = (replay_intake_review(assessment, saved_review) if saved_review is not None else build_intake_classification_review(assessment))
    assessment["validation_gates"] = validate_assessment(assessment)
    merged = {**assessment, "source_quality_issues": updated.get("source_quality_issues", assessment.get("source_quality_issues", []))}
    reference = updated.get("pharmacopoeial_review") or {}
    name = compound_name or (reference.get("input") or {}).get("compound_name") or "the submitted compound"
    updated["narrative"] = "\n\n".join((generate_regulatory_narrative(merged, name),
        degradation_quality_narrative(updated.get("degradation_rule_audit")),
        pharmacopoeial_review_text(reference), impurity_inventory_text(updated.get("impurity_inventory") or {}),
        intake_review_text(assessment, updated["intake_classification_review"])))
    manifest = updated.get("harness_manifest") or {}
    updated["validation_gates"] = validate_package(updated)
    updated["worker_report"] = build_worker_report(updated, project_id=manifest.get("project_id", "TXS-2026-001"), analyst=manifest.get("analyst", "Lee Young-nam"))
    updated["harness_manifest"] = updated["worker_report"]["harness"]
    assessment["harness_manifest"] = deepcopy(updated["harness_manifest"])
    return updated


def attach_package_intake_review(package, request, *, compound_name=None):
    """Record reviewer assertions without replacing the parent/class/TTC."""
    updated = deepcopy(package)
    assessment = updated.get("assessment")
    if not isinstance(assessment, dict):
        raise ValueError("A structural assessment is required.")
    previous = updated.get("intake_classification_review")
    if previous:
        updated["previous_intake_reviews"] = (updated.get("previous_intake_reviews") or [])[-2:] + [deepcopy(previous)]
    updated["intake_classification_review"] = build_intake_classification_review(assessment, request)
    return _refresh_intake_exports(updated, compound_name=compound_name)


def refresh_package_intake_review(package, *, compound_name=None):
    """Replay cached review and synchronize reports without a new assertion."""
    updated = deepcopy(package)
    assessment = updated.get("assessment")
    if not isinstance(assessment, dict):
        raise ValueError("A structural assessment is required.")
    previous = updated.get("intake_classification_review")
    reviewed = replay_intake_review(assessment, previous) if previous is not None else build_intake_classification_review(assessment)
    if previous != reviewed:
        updated["stored_narrative"] = deepcopy(updated.get("narrative"))
    if previous is not None and previous != reviewed:
        updated["stored_intake_classification_review"] = deepcopy(previous)
    updated["intake_classification_review"] = reviewed
    return _refresh_intake_exports(updated, compound_name=compound_name)


def _refresh_intake_exports(updated, *, compound_name=None):
    assessment = updated["assessment"]
    reference = updated.get("pharmacopoeial_review") or {}
    name = compound_name or (reference.get("input") or {}).get("compound_name") or "the submitted compound"
    merged = {**assessment, "source_quality_issues": updated.get("source_quality_issues", [])}
    updated["narrative"] = "\n\n".join((generate_regulatory_narrative(merged, name), degradation_quality_narrative(updated.get("degradation_rule_audit")),
        pharmacopoeial_review_text(reference), impurity_inventory_text(updated.get("impurity_inventory") or {}), intake_review_text(assessment, updated["intake_classification_review"])))
    manifest = updated.get("harness_manifest") or {}
    updated["validation_gates"] = validate_package(updated)
    updated["worker_report"] = build_worker_report(updated, project_id=manifest.get("project_id", "TXS-2026-001"), analyst=manifest.get("analyst", "Lee Young-nam"))
    updated["harness_manifest"] = updated["worker_report"]["harness"]
    return updated
