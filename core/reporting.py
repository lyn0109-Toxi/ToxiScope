import math
from collections.abc import Mapping
from numbers import Integral, Real

from .qsar import REFERENCE_REVIEW_VERSION, TTC_CALCULATION_VERSION, attach_statistical_result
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


def nitrosamine_quality_narrative(result):
    review, structure = result.get("nitrosamine_review"), result.get("structure_audit")
    if not isinstance(review, Mapping) or not isinstance(structure, Mapping):
        return "N-nitroso/process review: not recorded; absence is not established."
    binding = review.get("input_binding")
    if not isinstance(binding, Mapping) or not all(binding.get(key) == structure.get(key) and structure.get(key)
                                                  for key in ("canonical_smiles", "graph_fingerprint")):
        return "N-nitroso/process review: input linkage unconfirmed; no finding is interpreted."
    sites, precursors = review.get("n_nitroso_sites"), review.get("precursor_sites")
    sites = sites if isinstance(sites, list) else []
    precursors = precursors if isinstance(precursors, list) else []
    lines = ["N-nitroso and process context:", "- Review version: " + _metadata_text(review.get("version")),
             "- Execution state: " + _metadata_text(review.get("status")),
             f"- Recorded N-nitroso sites: {len(sites)}; amine/nitrite precursor context sites: {len(precursors)}."]
    for site in sites:
        if isinstance(site, Mapping):
            lines.append("- Alpha-carbon hydrogen counts (graph descriptors only): " + str(site.get("alpha_hydrogen_counts", "Not recorded")))
    lines.append("Precursor context is not a mutagenicity finding or evidence of formation. No automated CPCA category, acceptable intake or enhanced Ames result is assigned. Unavailable context execution is not a complete zero-site finding.")
    if review.get("generic_ttc_withheld"):
        lines.append("Generic TTC intake/concentration is withheld for high-potency cohort review; compound-specific and authority-specific review is required.")
    for url in review.get("source_urls", []):
        if isinstance(url, str) and url.startswith("https://"):
            lines.append("Review source: " + url)
    return "\n".join(lines)


def statistical_model_narrative(result):
    """Recheck a stored engine packet before describing any model result.

    A stored prediction/summary is not execution evidence. The core attachment
    policy replays the raw packet, its graph binding and pinned adapter identity.
    This function performs no model execution, download or network request.
    """
    checked = attach_statistical_result(result, result.get("statistical_model"))
    model = checked["statistical_model"]
    state = model["run_status"]
    states = {
        "not_performed": "Not performed (optional local VEGA Ames read-across kNN model has not run).",
        "unavailable": "Unavailable; no model prediction is interpreted.",
        "unsupported_input": "Unsupported input; no model prediction is interpreted.",
        "failed": "Failed or unverified; no model prediction is interpreted.",
        "completed": "Completed local model execution; interpretation remains limited by applicability and evidence review.",
    }
    applicability = model.get("applicability") or {}
    binding = model.get("input_binding") or {}
    provenance = model.get("provenance") or {}
    adi = applicability.get("adi")
    adi_text = f"{adi:g}" if _finite_real(adi) else "Not available"
    lines = [
        "Local statistical model review (separate from expert rules and assays):",
        "- Statistical model: " + states.get(state, "Unrecognized state; no prediction is interpreted."),
        "- Execution state: " + _metadata_text(state),
        "- Model: " + _metadata_text(model.get("model_id")) + " | version " + _metadata_text(model.get("model_version")),
        "- Engine version: " + _metadata_text(model.get("engine_version")),
        "- Adapter version: " + _metadata_text(model.get("adapter_version")),
        "- Method: statistical read-across kNN; not an independently established complementary method.",
        "- Endpoint: " + _metadata_text(model.get("endpoint")),
        "- Raw model-reported class: " + _metadata_text(model.get("reported_prediction"), "Not reported"),
        "- Applicability-qualified model signal: " + _metadata_text(model.get("prediction"), "undetermined"),
        "- Applicability domain: " + _metadata_text(applicability.get("status")),
        "- ADI: " + adi_text + "; this index is not a mutagenicity or safety probability.",
        "- Applicability definition: " + _metadata_text(applicability.get("definition")),
        "- Replayed input canonical SMILES: " + _metadata_text(binding.get("canonical_smiles")),
        "- Replayed input graph fingerprint: " + _metadata_text(binding.get("graph_fingerprint")),
        "- Engine-processed graph verification: " + ("Matched submitted graph (technical check only)." if model.get("graph_processing_verification") is True else "Not established; no processed-graph claim is made."),
        "- Completed at UTC: " + _metadata_text(model.get("completed_at_utc")),
        "- Engine JAR SHA-256: " + _metadata_text(provenance.get("jar_sha256")),
        "- Official download SHA-256: " + _metadata_text(provenance.get("download_sha256")),
        "- Model licence: " + _metadata_text(provenance.get("model_license")),
        "- Independent-model concordance: Not assessed as a validated complementary-method conclusion; rule motifs and kNN output remain separate evidence.",
        "- App-specific external predictive validation: Not established. Final ICH M7 class: Not assigned.",
    ]
    if model.get("message"):
        lines.append("- Execution note: " + _metadata_text(model.get("message")))
    if model.get("error_code"):
        lines.append("- Execution/audit code: " + _metadata_text(model.get("error_code")))
    observation = model.get("reported_training_observation")
    if isinstance(observation, Mapping):
        lines.append("- Bundled reference-data observation (separate from model prediction): "
                     + _metadata_text(observation.get("reported_value"))
                     + "; original study not independently reviewed; not a customer-sample observation.")
    else:
        lines.append("- Bundled reference-data observation: Not reported; no assay conclusion is inferred.")
    urls = list(provenance.get("source_urls") or [])
    urls.extend(provenance.get(key) for key in ("qmrf_url", "download_url", "vendor_source_contact_url"))
    lines.extend("Model source: " + url for url in dict.fromkeys(urls)
                 if isinstance(url, str) and url.startswith("https://"))
    for limitation in model.get("limitations") or []:
        if isinstance(limitation, str):
            lines.append("Model limitation: " + _metadata_text(limitation))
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
    withheld = current and ttc.get("calculation_status") == "withheld_cohort_of_concern" and ttc.get("cohort_exclusion_applied") is True
    if withheld:
        concentration = "Withheld for high-potency cohort review; no concentration limit is assigned."
    elif not current:
        concentration = "Not shown; recalculation required (missing or legacy TTC calculation version)."
    elif not valid:
        concentration = "N/A; not calculated or inconsistent snapshot. Recalculation with valid inputs is required."
    else:
        concentration = f"{ppm:g} ppm"
    return {
        "intake": "Withheld for high-potency cohort review; no acceptable intake is assigned." if withheld else f"{intake:g} ug/day" if current and _finite_positive(intake) else "Not shown; recalculation required.",
        "dose": f"{dose:g} mg/day" if _finite_real(dose) else "Not available",
        "duration": f"{days} dosing days" if isinstance(days, Integral) and not isinstance(days, bool) and days > 0 else "Not available",
        "concentration": concentration,
        "formula": "Not applied to this cohort." if withheld else ttc.get("calculation_formula", "Not recorded") if current else "Not available; recalculation required.",
        "version": version or "Not recorded; recalculation required.",
    }


def generate_regulatory_narrative(result: dict, compound_name: str = "the submitted compound") -> str:
    checked = attach_statistical_result(result, result.get("statistical_model"))
    structure = result.get("structure_audit")
    structure = structure if isinstance(structure, Mapping) else {}
    model_binding = checked["statistical_model"]["input_binding"]
    current_graph_binding = structure.get("status") == "passed" and all(
        model_binding.get(key) == structure.get(key) and structure.get(key)
        for key in ("canonical_smiles", "graph_fingerprint")
    )
    # Preserve bare/legacy exposure snapshots. For a current bound structure,
    # replay the high-potency guard even if stored context or model calls changed.
    exposure_result = checked if current_graph_binding else result
    ttc = exposure_result.get("ttc_info", {})
    ttc = ttc if isinstance(ttc, Mapping) else {}
    exposure = _ttc_narrative_context(ttc)
    applicability = _metadata_text(ttc.get("applicability_status"), "Not established")
    if applicability == "Not established":
        applicability += "; generic reference only"
    qsar = result.get("qsar_summary", {})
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
A structural alert and optional local statistical model review was requested for {compound_name}. This output supports evidence review; it does not establish an ICH M7 classification.
The application processes supplied molecular graphs and source records. It does not identify constituents in a physical sample, quantify assay/purity or related substances, or validate an HPLC/LC-MS/NMR analytical procedure.

Assessment result:
- Classification: {checked.get('class', 'Not determined')}
- Status: {result.get('status', 'review')}
- Screening method: {result.get('screening_method', 'Rule-based structural alert screening')}
- Rule screening finding: {rule_call}
- Alert summary: {alert_text}

{statistical_model_narrative(result)}

Technical audit (same-method processing; not identity or biological validation):
- Input processing status (snapshot): {_metadata_text(structure.get('status'))}
- Input parser policy (snapshot): {_metadata_text(structure.get('parser_policy_version'))}
- Raw input SHA-256 (snapshot): {raw_hash}
- Fresh stored-rule atom consistency: {audit_status}
- Review use: {'Technical consistency only; biological interpretation remains undetermined.' if current_rule_finding else 'Stored findings are not a fresh verified rule claim; reassessment is required.'}

{source_quality_narrative(result)}

{nitrosamine_quality_narrative(exposure_result)}

Exposure calculation context (not a compound-specific acceptable intake or control decision):
- Generic TTC calculation: {exposure['intake']}
- Entered drug daily dose (snapshot): {exposure['dose']}
- Treatment duration (snapshot): {exposure['duration']}
- Calculated concentration at entered dose: {exposure['concentration']}
- Calculation formula: {exposure['formula']}
- Calculation version: {exposure['version']}
- Applicability: {applicability}; not a substance-specific acceptable intake or dosing recommendation.

Structural interpretation{' (stored snapshot only; reassessment required)' if not current_rule_finding else ''}:
{result.get('structural_explanation', 'No structural explanation available.')}

Limitations and review needs:
{limitation_text}
The implemented SMARTS rules have limited coverage. Optional VEGA read-across kNN output is a separate model-reported signal; app-specific predictive validation and independent complementarity are not established. No calibrated mutagenicity probabilities are provided. No alert does not establish safety or a negative mutagenicity finding. A shared drug-substance alert does not establish control or ICH M7 Class 4. Local historical dossier assertions have not been independently verified. Final ICH M7 classification requires qualified review of source evidence, applicability, and any additional assessment or experimental evidence.
""".strip()
