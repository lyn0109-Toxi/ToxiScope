"""Source-bound NDSRI comparisons, not toxicity scores or regulatory decisions.

The structural screen is recomputed from each source graph. Published intake
references remain authority-specific. Only a source-current, input-bound saved
review may supply user attestations for its own graph and jurisdiction.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from functools import lru_cache
import math

from .ndsri_catalogue import search_ndsri_catalogue
from .intake_review import build_intake_classification_review, replay_intake_review
from .qsar import assess_mutagenicity, GENOTOX_REVIEW_VERSION, SCREENING_RULESET_VERSION
from .structure import canonical_molecule_from_smiles, audit_rule_atoms, PARSER_POLICY_VERSION

SCHEMA = "ndsri-comparison.v1"
VERSION = "ndsri-comparison.2026-12-31.v1"
LIMITATIONS = [
    "Rule counts and pattern occurrences are not risk, potency, probability or independent chemical-site counts.",
    "Published lifetime AI references remain separate by authority; a higher AI does not establish a safer product.",
    "Published CPCA categories are not ICH M7 classes and are not newly calculated by this comparison.",
    "Default study evidence is not reviewed; a structural alert does not by itself establish Class 3.",
    "Saved evidence entries are user attestations, not independently reviewed studies or verified sample identity.",
    "No statistical model, external lookup, CPCA, LTL adjustment, adopted AI, final class or exposure verdict is produced.",
]


@lru_cache(maxsize=256)
def _cached_assessment(canonical, source_fingerprint, engine_version, ruleset_version, parser_version, dose, engine):
    # Full source bytes and current policy versions bind this local-only cache.
    return engine(canonical, daily_dose_mg=dose, compound_name="Official-reference graph")


def _assessment(canonical, fingerprint, dose=None):
    return deepcopy(_cached_assessment(canonical, fingerprint, GENOTOX_REVIEW_VERSION,
        SCREENING_RULESET_VERSION, PARSER_POLICY_VERSION, dose, assess_mutagenicity))


def _assessment_is_current(assessment, row):
    if not isinstance(assessment, dict):
        return False
    structure = assessment.get("structure_audit")
    inventory = assessment.get("screening_inventory")
    if not isinstance(structure, dict) or not isinstance(inventory, dict):
        return False
    rules = inventory.get("rules")
    return bool(assessment.get("status") != "error"
        and assessment.get("genotox_review_version") == GENOTOX_REVIEW_VERSION
        and structure.get("status") == "passed" and structure.get("parser_policy_version") == PARSER_POLICY_VERSION
        and all(structure.get(k) == row.get(k) for k in ("canonical_smiles", "graph_fingerprint"))
        and assessment.get("canonical_smiles") == row.get("canonical_smiles")
        and inventory.get("ruleset_version") == SCREENING_RULESET_VERSION
        and inventory.get("execution_status") == "completed" and isinstance(rules, list)
        and type(inventory.get("rule_count")) is int and inventory["rule_count"] > 0
        and inventory.get("executed_rule_count") == inventory["rule_count"] == len(rules)
        and all(isinstance(r, dict) and r.get("execution_status") == "completed"
                and type(r.get("match_count")) is int and r["match_count"] >= 0 for r in rules)
        and audit_rule_atoms(assessment).get("status") == "passed")


def _alerts(assessment, current):
    if not current:
        return {"status": "withheld", "matched_rule_count": None, "matched_site_count": None,
            "highlight_atom_count": None, "matched_rule_ids": [], "rules": [],
            "executed_rule_count": None, "ruleset_version": SCREENING_RULESET_VERSION}
    inventory = assessment["screening_inventory"]
    rules = [{"id": r["rule_id"], "name": r["rule_name"], "label": deepcopy(r.get("label", {})),
        "category_id": r.get("category_id"), "category_label": deepcopy(r.get("category_label", {})),
        "status": r["execution_status"], "match_count": r["match_count"],
        "matched_atoms": deepcopy(r["matched_atoms"]), "source_urls": deepcopy(r.get("source_urls", []))}
        for r in inventory["rules"]]
    matched = [r for r in rules if r["match_count"] > 0]
    atoms = {i for r in matched for indices in r["matched_atoms"] for i in indices}
    return {"status": "completed", "matched_rule_count": len(matched),
        "matched_site_count": sum(r["match_count"] for r in matched), "highlight_atom_count": len(atoms),
        "matched_rule_ids": [r["id"] for r in matched], "rules": rules,
        "executed_rule_count": inventory["executed_rule_count"], "ruleset_version": inventory["ruleset_version"],
        "count_scope": "Per-rule pattern occurrences; overlaps retained, not independent chemical sites."}


def _withheld_review(reason):
    return {"status": "withheld", "request": {}, "classification": {"candidate_class": None,
        "final_class": None, "status": "evidence_review_required", "matrix": [], "evidence": [],
        "gaps": [reason], "nitrosamine_scope": False, "high_potency_scope": False}}


def _review_view(review, state, source):
    classification = review.get("classification") if isinstance(review.get("classification"), dict) else {}
    request = review.get("request") if isinstance(review.get("request"), dict) else {}
    qualified = [e for e in classification.get("evidence", []) if isinstance(e, dict) and e.get("qualified") is True]
    return {"review_state": state, "review_status": review.get("status", "withheld"),
        "classification_status": classification.get("status", "evidence_review_required"),
        "candidate_class": classification.get("candidate_class") if review.get("status") == "current" else None,
        "final_class": None, "adopted_ai_ng_day": None,
        "matrix": deepcopy(classification.get("matrix", [])), "evidence": deepcopy(classification.get("evidence", [])),
        "gaps": deepcopy(classification.get("gaps", [])), "nitrosamine_scope": classification.get("nitrosamine_scope") is True,
        "high_potency_scope": classification.get("high_potency_scope") is True,
        "has_user_attestation": bool(request.get("human_review_confirmed") is True and request.get("reviewer")),
        "qualified_study_record_count": len(qualified), "source": source,
        "scope": "User attestations and technical source binding, not independent study review or a final decision."}


def _package_context(package):
    result = {"status": "not_available", "graph_fingerprint": None, "jurisdiction": None,
        "reason": "no_saved_review", "assessment": None, "saved_review": None}
    if package is None:
        return result
    if not isinstance(package, Mapping):
        return {**result, "status": "withheld", "reason": "package_not_a_mapping"}
    assessment = package.get("assessment")
    review = package.get("intake_classification_review")
    if not isinstance(assessment, dict) or not isinstance(review, dict):
        return result
    _, graph = canonical_molecule_from_smiles(assessment.get("canonical_smiles"))
    request = review.get("request")
    authority = request.get("jurisdiction") if isinstance(request, dict) else None
    result.update(status="withheld", reason="saved_review_unbound", jurisdiction=authority if authority in ("FDA", "EMA") else None,
        graph_fingerprint=graph.get("graph_fingerprint") if graph.get("status") == "passed" else None,
        assessment=assessment, saved_review=review)
    return result


def _package_review(context, row, fingerprint):
    saved_assessment, saved_review = context["assessment"], context["saved_review"]
    if not _assessment_is_current(saved_assessment, row):
        return _withheld_review("saved_assessment_policy_or_graph_unconfirmed")
    dose_info = saved_assessment.get("ttc_info")
    dose = dose_info.get("daily_dose_mg") if isinstance(dose_info, dict) else None
    if dose is not None and (isinstance(dose, bool) or not isinstance(dose, (int, float)) or not math.isfinite(dose) or dose <= 0):
        return _withheld_review("saved_dose_unconfirmed")
    fresh = _assessment(row["canonical_smiles"], fingerprint, dose)
    # Atom-audit coherence alone cannot prove that all current rules are present.
    if (not _assessment_is_current(fresh, row)
            or saved_assessment.get("screening_inventory") != fresh.get("screening_inventory")):
        return _withheld_review("saved_full_rule_inventory_differs_from_current_engine")
    replayed = replay_intake_review(fresh, saved_review)
    intake = replayed.get("intake", {})
    reference = intake.get("reference")
    if (replayed.get("status") != "current" or replayed.get("catalogue_fingerprint") != fingerprint
            or intake.get("jurisdiction") != row["jurisdiction"] or not isinstance(reference, dict)
            or reference.get("id") != row["id"] or reference.get("ai_ng_day") != row["ai_ng_day"]):
        return _withheld_review("saved_review_stale_or_source_binding_unconfirmed")
    return replayed


def build_ndsri_comparison(query="", jurisdiction="all", *, current_package=None, limit=50):
    """Build bounded, source-current comparisons without changing a project.

    Each row is an authority reference, never a merged intake. Structural
    matrices are calculated locally. Saved review requests apply only to the
    current exact graph and agency after fresh policy/source replay.
    """
    snapshot = search_ndsri_catalogue(query, jurisdiction, True, limit)
    context = _package_context(current_package)
    result = {"schema": SCHEMA, "version": VERSION, "status": snapshot["status"],
        "catalogue_fingerprint": snapshot["catalogue_fingerprint"], "catalogue_version": snapshot["catalogue_version"],
        "snapshot_date": snapshot["snapshot_date"], "query": deepcopy(snapshot["query"]),
        "total_reference_count": snapshot["ndsri_reference_count"], "total_compound_count": snapshot["ndsri_compound_count"],
        "matched_count": snapshot["matched_count"], "displayed_count": 0, "displayed_compound_count": 0,
        "truncated": snapshot["truncated"], "records": [], "rule_catalogue": [],
        "current_review": {k: context[k] for k in ("status", "graph_fingerprint", "jurisdiction", "reason")},
        "scope": "NDSRI official-reference graphs, current rule matches and conditional evidence review; not risk rankings or safety decisions.",
        "limitations": list(LIMITATIONS)}
    if snapshot["status"] != "current":
        return result
    fingerprint = snapshot["catalogue_fingerprint"]
    relevant = False
    for raw in snapshot["items"]:
        row = deepcopy(raw)
        try:
            assessment = _assessment(row["canonical_smiles"], fingerprint)
            current = _assessment_is_current(assessment, row)
        except Exception:
            assessment, current = {}, False
        alerts = _alerts(assessment, current)
        if not result["rule_catalogue"] and current:
            result["rule_catalogue"] = [{k: deepcopy(r[k]) for k in ("id", "name", "label", "category_id", "category_label", "source_urls")} for r in alerts["rules"]]
        try:
            review = build_intake_classification_review(assessment, {"jurisdiction": row["jurisdiction"]}) if current else _withheld_review("current_structural_screen_unavailable")
            if review.get("catalogue_fingerprint") != fingerprint:
                review = _withheld_review("source_changed_or_unconfirmed_during_comparison")
        except Exception:
            review = _withheld_review("current_evidence_review_unavailable")
        state, source = ("not_reviewed", "default_unreviewed") if review.get("status") == "current" else ("withheld", "default_withheld")
        if context["graph_fingerprint"] == row["graph_fingerprint"] and context["jurisdiction"] == row["jurisdiction"]:
            relevant = True
            try:
                review = _package_review(context, row, fingerprint)
            except Exception:
                review = _withheld_review("saved_review_replay_unavailable")
            state = "current" if review.get("status") == "current" else "withheld"
            source = "current_package_attestation" if state == "current" else "current_package_withheld"
            result["current_review"].update(status=state, reason="fresh_replay" if state == "current" else review["classification"]["gaps"][0])
        allowed = row.get("selection_allowed") is True
        row.update(alerts=alerts, ich_m7=_review_view(review, state, source),
            source_ai_ng_day=row["ai_ng_day"], ai_ng_day=row["ai_ng_day"] if allowed else None,
            ai_reference_status="published_reference" if allowed else "withheld_ambiguous_reference",
            generic_ttc_withheld=(assessment.get("ttc_info") or {}).get("calculation_status") == "withheld_cohort_of_concern" if current else None,
            statistical_model_status="not_performed")
        result["records"].append(row)
    if context["status"] != "not_available" and not relevant:
        result["current_review"].update(status="not_in_filtered_scope" if context["graph_fingerprint"] and context["jurisdiction"] else "withheld",
            reason="no_matching_graph_and_authority_in_displayed_rows" if context["graph_fingerprint"] and context["jurisdiction"] else "saved_review_unbound")
    fresh = search_ndsri_catalogue(query, jurisdiction, True, limit)
    if fresh["status"] != "current" or fresh["catalogue_fingerprint"] != fingerprint:
        result.update(status="unavailable", records=[], rule_catalogue=[], displayed_count=0, displayed_compound_count=0,
            current_review={**result["current_review"], "status": "withheld", "reason": "catalogue_changed_during_comparison"})
        return result
    result.update(displayed_count=len(result["records"]), displayed_compound_count=len({r["graph_fingerprint"] for r in result["records"]}))
    return result
