import math
from collections.abc import Mapping
from numbers import Integral, Real

from .qsar import REFERENCE_REVIEW_VERSION, TTC_CALCULATION_VERSION
from .structure import audit_rule_atoms


def _metadata_text(value, fallback="Not recorded"):
    if not isinstance(value, str) or not value:
        return fallback
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return fallback
    return value


def _finite_real(value):
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)
    except (TypeError, ValueError, OverflowError):
        return False


def _finite_positive(value):
    return _finite_real(value) and value > 0


def source_quality_narrative(result):
    """Keep excluded reference records visible without repeating invalid claims."""
    current = result.get("reference_review_version") == REFERENCE_REVIEW_VERSION
    issues = result.get("source_quality_issues", [])
    issues = issues if isinstance(issues, list) else []
    lines = [
        "Reference integrity review:",
        "- Reference review version: " + _metadata_text(result.get("reference_review_version")),
        "- Review state: " + ("Current exclusion policy applied." if current else "Missing or older exclusion policy; reassessment required."),
    ]
    for issue in issues:
        if not isinstance(issue, Mapping):
            continue
        lines.append("- Quarantined reference: " + _metadata_text(issue.get("recorded_name"))
                     + " | " + _metadata_text(issue.get("reason")))
        urls = issue.get("review_source_urls", [])
        if isinstance(urls, list):
            lines.extend("  Review source: " + url for url in urls if isinstance(url, str) and url.startswith("https://"))
    if issues:
        lines.append("Excluded legacy records are not assay evidence or an ICH M7 class. Their exclusion does not establish a negative result or safety.")
    else:
        lines.append("No known quarantined record is linked by this lookup; this does not establish complete source coverage or independently verified studies.")
    return "\n".join(lines)


def degradation_quality_narrative(audit):
    """Report withheld rules separately from accepted, unvalidated hypotheses."""
    if not isinstance(audit, Mapping):
        return "Degradation rule review: not recorded; rule coverage and product formation are not established."
    lines = ["Degradation rule integrity review:",
             "- Review version: " + _metadata_text(audit.get("version")),
             "- Chemical prediction validated: No. Formation established: No."]
    rules = audit.get("rules", [])
    for rule in rules if isinstance(rules, list) else []:
        if not isinstance(rule, Mapping):
            continue
        lines.append("- " + _metadata_text(rule.get("rule_name")) + ": "
                     + _metadata_text(rule.get("execution_status")))
        if rule.get("quarantine_reason"):
            lines.append("  Withheld: " + _metadata_text(rule.get("quarantine_reason")))
    lines.append("Atom/charge conservation is a necessary technical check, not chemical or experimental validation. Withheld rules and empty product lists do not establish stability or absence of impurities.")
    return "\n".join(lines)


def _ttc_narrative_context(ttc):
    """Expose only a coherent, versioned reference calculation from its snapshot."""
    version = ttc.get("calculation_version")
    current = version == TTC_CALCULATION_VERSION
    dose, days = ttc.get("daily_dose_mg"), ttc.get("duration_days")
    intake, ppm = ttc.get("limit_ug_day"), ttc.get("limit_ppm")
    valid = (
        current and ttc.get("calculation_status") == "calculated"
        and _finite_positive(dose) and _finite_positive(intake) and _finite_positive(ppm)
        and isinstance(days, Integral) and not isinstance(days, bool) and days > 0
        and math.isclose(ppm, intake * 1000 / dose, rel_tol=1e-12, abs_tol=0)
    )
    if not current:
        concentration = "Not shown; recalculation required (missing or legacy TTC calculation version)."
    elif not valid:
        concentration = "N/A; not calculated or inconsistent snapshot. Recalculation with valid inputs is required."
    else:
        concentration = f"{ppm:g} ppm"
    return {
        "intake": f"{intake:g} ug/day" if current and _finite_positive(intake) else "Not shown; recalculation required.",
        "dose": f"{dose:g} mg/day" if _finite_real(dose) else "Not available",
        "duration": f"{days} dosing days" if isinstance(days, Integral) and not isinstance(days, bool) and days > 0 else "Not available",
        "concentration": concentration,
        "formula": ttc.get("calculation_formula", "Not recorded") if current else "Not available; recalculation required.",
        "version": version or "Not recorded; recalculation required.",
    }


def generate_regulatory_narrative(result: dict, compound_name: str = "the submitted compound") -> str:
    ttc = result.get("ttc_info", {})
    ttc = ttc if isinstance(ttc, Mapping) else {}
    exposure = _ttc_narrative_context(ttc)
    qsar = result.get("qsar_summary", {})
    structure = result.get("structure_audit")
    structure = structure if isinstance(structure, Mapping) else {}
    fresh_atom_audit = audit_rule_atoms(result)
    audit_status = fresh_atom_audit["status"]
    current_rule_finding = audit_status == "passed"
    raw_hash = structure.get("input_sha256")
    raw_hash = raw_hash if isinstance(raw_hash, str) and len(raw_hash) == 64 and all(character in "0123456789abcdef" for character in raw_hash) else "Not available"
    rule_call = qsar.get("expert_call", "Not evaluated")
    alerts = result.get("alerts", [])
    if result.get("status") == "error":
        alert_text = "Not performed (screening was not completed)"
    else:
        alert_text = ", ".join(sorted({a.get("alert", "Unknown alert") for a in alerts}))
        alert_text = alert_text or qsar.get("expert_call", "Not performed (screening completion not established)")
    if not current_rule_finding:
        rule_call = "Stored snapshot only; reassessment required. Recorded call: " + _metadata_text(rule_call, "Not evaluated")
        alert_text = "Stored snapshot only; reassessment required. " + alert_text
    limitations = result.get("limitations", [])
    limitation_text = " ".join(limitations) if isinstance(limitations, list) else str(limitations)

    return f"""
A limited rule-based structural alert screen was requested for {compound_name}. This output supports evidence review; it does not establish an ICH M7 classification.
The application processes supplied molecular graphs and source records. It does not identify constituents in a physical sample, quantify assay/purity or related substances, or validate an HPLC/LC-MS/NMR analytical procedure.

Assessment result:
- Classification: {result.get('class', 'Not determined')}
- Status: {result.get('status', 'review')}
- Screening method: {result.get('screening_method', 'Rule-based structural alert screening')}
- Rule screening finding: {rule_call}
- Statistical model: Not performed (no statistical model implemented)
- Independent-model concordance: Not assessed (one rule-based screen; no independent model)
- Alert summary: {alert_text}

Technical audit (same-method processing; not identity or biological validation):
- Input processing status (snapshot): {_metadata_text(structure.get('status'))}
- Input parser policy (snapshot): {_metadata_text(structure.get('parser_policy_version'))}
- Raw input SHA-256 (snapshot): {raw_hash}
- Fresh stored-rule atom consistency: {audit_status}
- Review use: {'Technical consistency only; biological interpretation remains undetermined.' if current_rule_finding else 'Stored findings are not a fresh verified rule claim; reassessment is required.'}

{source_quality_narrative(result)}

Exposure calculation context (not a compound-specific acceptable intake or control decision):
- Generic TTC calculation: {exposure['intake']}
- Entered drug daily dose (snapshot): {exposure['dose']}
- Treatment duration (snapshot): {exposure['duration']}
- Calculated concentration at entered dose: {exposure['concentration']}
- Calculation formula: {exposure['formula']}
- Calculation version: {exposure['version']}
- Applicability: Not established; generic reference only, not a substance-specific acceptable intake or dosing recommendation.

Structural interpretation{' (stored snapshot only; reassessment required)' if not current_rule_finding else ''}:
{result.get('structural_explanation', 'No structural explanation available.')}

Limitations and review needs:
{limitation_text}
The implemented SMARTS rules have limited coverage and do not provide a trained statistical model or calibrated mutagenicity probabilities. No alert does not establish safety or a negative mutagenicity finding. A shared drug-substance alert does not establish control or ICH M7 Class 4. Local historical dossier assertions have not been independently verified. Final ICH M7 classification requires qualified review of source evidence, applicability, and any additional assessment or experimental evidence.
""".strip()
