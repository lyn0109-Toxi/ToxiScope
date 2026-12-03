from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from numbers import Integral, Real
from typing import Any

from .evidence import make_evidence, sort_evidence, summarize_concordance


SCREENING_METHOD = "Rule-based structural alert screening"
UNASSIGNED_CLASS = "Not assigned (expert review required)"
TTC_CALCULATION_VERSION = "ttc-mass-fraction.v2"
SCREENING_RULESET_VERSION = "limited-smarts.v1"
TTC_REFERENCE_SOURCE_URL = "https://www.fda.gov/media/170461/download"
SCREENING_LIMITATIONS = [
    "Limited hand-coded SMARTS screen; no trained statistical model or independent second model is implemented.",
    "No calibrated mutagenicity probabilities, performance validation or validated applicability domain are available.",
    "Absence of a matched rule does not establish a negative mutagenicity result or safety.",
    "A shared rule motif with the drug substance does not establish equivalent reactivity, safety or impurity control.",
    "ICH M7 classification requires qualified review and supporting evidence; this screen does not assign a class.",
    "Local historical dossier entries and their citations have not been independently verified.",
]


ASHBY_ALERTS: dict[str, dict[str, Any]] = {
    "Aromatic Amine": {
        "smarts": "[NX3;H2,H1;!$(NC=O)]-c1ccccc1",
        "likelihood": "Not estimated (rule match only)",
        "mechanism": "Potential metabolic activation to DNA-reactive nitrenium ions; relevance requires expert review.",
        "reference": "ICH M7(R2); Ashby & Tennant structural alert framework",
        "priority": "Critical",
        "expert_comment": "Primary aromatic amines/anilines are key structural alerts for bacterial mutagenicity.",
    },
    "Fused-Ring Aromatic Amine": {
        "smarts": "[NX3;H2,H1;!$(NC=O)]-c1ccc2ccccc2c1",
        "likelihood": "Not estimated (rule match only)",
        "mechanism": "Planar fused rings may enhance DNA interaction; amine activation can form DNA-reactive species.",
        "reference": "IARC monograph context; ICH M7 expert review principle",
        "priority": "Critical",
        "expert_comment": "Naphthylamine-like fused systems warrant conservative expert review.",
    },
    "Nitro Group": {
        "smarts": "[N+](=O)[O-]",
        "likelihood": "Not estimated (rule match only)",
        "mechanism": "Reductive metabolism can form hydroxylamine/nitrenium-like DNA-reactive intermediates.",
        "reference": "ICH M7(R2); Kazius et al. structural alert literature",
        "priority": "High",
        "expert_comment": "Aromatic nitro groups require context-specific review and often confirmatory Ames evidence.",
    },
    "Epoxide / Aziridine": {
        "smarts": "C1[O,N]C1",
        "likelihood": "Not estimated (rule match only)",
        "mechanism": "Strained three-membered rings can directly alkylate nucleophilic DNA sites via ring opening.",
        "reference": "ICH M7(R2) DNA-reactive alert principle; Miller & Miller electrophile framework",
        "priority": "Critical",
        "expert_comment": "Epoxides and aziridines are direct electrophile alerts unless deactivated by local structure.",
    },
    "Alkyl Halide / Acyl Halide": {
        "smarts": "[CX4,CX3][Cl,Br,I]",
        "likelihood": "Not estimated (rule match only)",
        "mechanism": "Electrophilic carbon-halogen centers can alkylate biological nucleophiles depending on stability and exposure.",
        "reference": "ICH M7(R2) expert review principle",
        "priority": "High",
        "expert_comment": "Assess reactivity, purge, and exposure before assigning final class.",
    },
}


EXPERIMENTAL_DB = {
    "Nc1ccccc1": {
        "name": "Aniline",
        "verification_status": "unverified",
        "source_verified": False,
        "assay_data": [
            {"test": "Ames (TA98)", "result": "Positive", "condition": "+S9 activation", "source": "NTP TR-211"},
            {"test": "Ames (TA100)", "result": "Positive", "condition": "+S9 activation", "source": "NTP TR-211"},
            {"test": "In vitro micronucleus", "result": "Positive", "condition": "Human lymphocytes", "source": "IARC Vol. 77"},
        ],
        "overall_conclusion": "The local dossier reports mutagenicity under metabolic activation. Its assay assertions and citations have not been independently verified.",
    }
}


KNOWN_MUTAGENS = {
    "Nc1ccccc1": {
        "class": 2,
        "name": "Aniline",
        "evidence": "Local dossier reports positive Ames evidence and cites NTP; not independently verified",
        "verification_status": "unverified",
        "source_verified": False,
    },
    "c1ccc2c(c1)ccc3c2ccc4c3ccc5c4cccc5": {
        "class": 1,
        "name": "Benzo[a]pyrene",
        "evidence": "Local dossier labels this structure as a carcinogen/mutagen; identity and source assertions not independently verified",
        "verification_status": "unverified",
        "source_verified": False,
    },
}


def canonicalize_smiles(smiles: str | None) -> str | None:
    if not smiles:
        return None
    try:
        from rdkit import Chem

        mol = Chem.MolFromSmiles(smiles)
        if not mol:
            return None
        return Chem.MolToSmiles(mol, isomericSmiles=True)
    except Exception:
        return smiles


def calculate_ttc_limit(daily_dose_mg: float, duration_days: int = 3650) -> dict[str, Any]:
    """Convert a generic reference intake into a mass fraction, not a substance AI.

    ppm = (micrograms/day) / (milligrams/day) * 1000 = micrograms/gram.
    Legacy keys remain, but pre-v2 ppm values omitted the factor of 1000 and
    must not be reused. The existing day cutoffs approximate the source table's
    month/year categories; this function does not establish their applicability.
    """
    if isinstance(duration_days, bool) or not isinstance(duration_days, Integral) or duration_days <= 0:
        raise ValueError("duration_days must be a positive integer number of dosing days.")
    duration_days = int(duration_days)
    if duration_days <= 30:
        limit_ug = 120
    elif duration_days <= 365:
        limit_ug = 20
    elif duration_days <= 3650:
        limit_ug = 10
    else:
        limit_ug = 1.5

    try:
        dose = float(daily_dose_mg) if isinstance(daily_dose_mg, Real) and not isinstance(daily_dose_mg, bool) else None
    except (ValueError, OverflowError):
        dose = None
    dose_valid = dose is not None and math.isfinite(dose) and dose > 0
    ppm = limit_ug * 1000 / dose if dose_valid else None
    calculated = ppm is not None and math.isfinite(ppm) and ppm > 0
    return {
        "limit_ug_day": limit_ug,
        "limit_ppm": ppm if calculated else "N/A",
        "limit_ppm_unrounded": ppm if calculated else None,
        "duration_days": duration_days,
        "daily_dose_mg": dose if dose is not None and math.isfinite(dose) else None,
        "calculation_version": TTC_CALCULATION_VERSION,
        "calculation_status": "calculated" if calculated else "not_calculated",
        "input_error": None if calculated else "A finite positive daily dose in the supported numeric range is required; no ppm value was calculated.",
        "input_units": {"daily_dose_mg": "mg/day", "duration_days": "dosing days"},
        "output_units": {"limit_ug_day": "ug/day", "limit_ppm": "ppm (ug/g, mass fraction)"},
        "calculation_formula": "limit_ppm = limit_ug_day * 1000 / daily_dose_mg",
        "reference_kind": "Generic individual-impurity intake table; applicability not established",
        "reference_source_url": TTC_REFERENCE_SOURCE_URL,
        "reference_source_location": "ICH M7(R2), section 7.3, Table 2",
        "dose_basis": "User-entered drug daily dose; product/impurity and mass basis are not independently verified",
        "applicability_status": "Not established",
        "substance_specific_ai_established": False,
        "limitations": [
            "Generic reference calculation only; not a substance-specific acceptable intake, product specification, control decision or dosing recommendation.",
            "The existing 30/365/3650-day cutoffs approximate month/year treatment categories; the entered duration and intended dosing schedule require qualified review.",
            "ICH M7 scope, impurity identity, compound-specific evidence and high-potency exceptions are not established by this limited structural screen.",
            "Concentration is expressed relative to the entered drug-dose mass basis. No measured impurity concentration or actual exposure has been supplied.",
            "Values from an earlier or missing calculation_version must be recalculated; the legacy ppm conversion omitted a factor of 1000.",
        ],
    }


def _matched_atoms(mol: Any, pattern: Any) -> list[list[int]]:
    return [list(match) for match in mol.GetSubstructMatches(pattern)]


def _rule_inventory(smiles: str | None = None) -> dict[str, Any]:
    rules = []
    for name, data in ASHBY_ALERTS.items():
        identity = json.dumps([name, data.get("smarts")], ensure_ascii=False, separators=(",", ":"))
        rules.append({
            "rule_id": "rule-" + hashlib.sha256(identity.encode()).hexdigest()[:16],
            "rule_name": name, "smarts": data.get("smarts"),
            "execution_status": "not_performed", "match_count": None,
            "matched_atoms": None, "error": None,
        })
    identity = json.dumps([[rule["rule_name"], rule["smarts"]] for rule in rules], ensure_ascii=False, separators=(",", ":"))
    return {
        "schema": "structural-rule-execution.v1", "ruleset_version": SCREENING_RULESET_VERSION,
        "ruleset_fingerprint": hashlib.sha256(identity.encode()).hexdigest(),
        "canonical_smiles": smiles, "execution_status": "unavailable",
        "rule_count": len(rules), "executed_rule_count": 0, "rules": rules,
        "limitations": ["Execution of the listed SMARTS rules only; not validated coverage of mutagenicity, a negative result or a safety conclusion."],
    }


def _run_expert_rule_screen(smiles: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    inventory = _rule_inventory()
    try:
        from rdkit import Chem
    except ImportError:
        return [], inventory
    mol = Chem.MolFromSmiles(smiles)
    if not mol:
        return [], inventory
    inventory["canonical_smiles"] = Chem.MolToSmiles(mol, isomericSmiles=True)
    results = []
    for row in inventory["rules"]:
        name, data = row["rule_name"], ASHBY_ALERTS[row["rule_name"]]
        try:
            pattern = Chem.MolFromSmarts(row["smarts"])
            if pattern is None:
                raise ValueError("SMARTS pattern could not be compiled")
            atoms = _matched_atoms(mol, pattern)
            row.update(execution_status="completed", match_count=len(atoms), matched_atoms=atoms)
        except Exception as exc:
            row.update(execution_status="failed", error=f"{type(exc).__name__}: rule compilation or matching failed")
            continue
        if atoms:
            results.append({
                "method": SCREENING_METHOD, "alert": name, "likelihood": data["likelihood"],
                "mechanism": data["mechanism"], "reference": data["reference"],
                "priority": data["priority"], "expert_comment": data["expert_comment"],
                "matched_atoms": deepcopy(atoms),
                "reasoning": f"{name} SMARTS matched atom index set(s): {atoms}. {data['expert_comment']}",
            })
    completed = sum(row["execution_status"] == "completed" for row in inventory["rules"])
    inventory["executed_rule_count"] = completed
    inventory["execution_status"] = "completed" if completed and completed == len(inventory["rules"]) else "partial" if completed else "unavailable"
    return results, inventory


def get_expert_rule_assessment(smiles: str) -> list[dict[str, Any]]:
    """Return matched hand-coded rules, not a mutagenicity prediction.

    An empty list is only a list of matches. It does not establish a negative
    result; use assess_mutagenicity for input/dependency errors and limitations.
    """
    return _run_expert_rule_screen(smiles)[0]


def get_statistical_assessment(smiles: str) -> list[dict[str, Any]]:
    """Deprecated compatibility API: no statistical model is implemented.

    Always returns an empty list, meaning no statistical assessment was
    performed, never a negative prediction. Rule matches are available from
    get_expert_rule_assessment; assessment metadata states the missing method.
    """
    return []


def get_experimental_detail(smiles: str | None) -> dict[str, Any] | None:
    can_smiles = canonicalize_smiles(smiles)
    if not can_smiles:
        return None
    record = EXPERIMENTAL_DB.get(can_smiles) or EXPERIMENTAL_DB.get(smiles or "")
    return deepcopy(record) if record else None


def _experimental_evidence(smiles: str, compound: str) -> list[dict[str, Any]]:
    exp = get_experimental_detail(smiles)
    if not exp:
        return []
    evidence = []
    for assay in exp["assay_data"]:
        evidence.append(
            make_evidence(
                compound=exp["name"],
                smiles=smiles,
                evidence_type="unverified local assay assertion",
                endpoint=assay["test"],
                result=f"Local dossier reports {assay['result']} (unverified)",
                source_tier="inference",
                source_name=f"Unverified local dossier citation: {assay['source']}",
                reasoning=f"The local dossier reports {assay['test']}: {assay['result']} under {assay['condition']}. The source and assay assertion have not been independently verified.",
                confidence="Low",
                regulatory_mapping=["Source verification required before ICH M7 interpretation"],
                details={**assay, "verification_status": "unverified", "source_verified": False},
            )
        )
    return evidence


def _screening_summary(expert_alerts: list[dict[str, Any]]) -> dict[str, str]:
    return {
        "expert_call": "Alert identified" if expert_alerts else "No alert identified in implemented rules",
        "statistical_call": "Not performed (no statistical model implemented)",
        "concordance": summarize_concordance(expert_alerts, []),
        "applicability_domain": "Limited SMARTS rule coverage; applicability domain and predictive performance have not been validated.",
    }


def _screening_error(message: str) -> dict[str, Any]:
    summary = _screening_summary([])
    summary["expert_call"] = "Not performed (screening error)"
    return {
        "status": "error",
        "message": message,
        "class": UNASSIGNED_CLASS,
        "screening_method": SCREENING_METHOD,
        "alerts": [],
        "expert_alerts": [],
        "statistical_alerts": [],
        "historical_evidence": [],
        "shared_alerts": [],
        "screening_inventory": _rule_inventory(),
        "qsar_summary": summary,
        "evidence_objects": [],
        "limitations": list(SCREENING_LIMITATIONS),
        "note": "Screening was not completed. Expert review is required.",
    }


def assess_mutagenicity(
    smiles: str,
    drug_substance_smiles: str | None = None,
    daily_dose_mg: float = 10,
    compound_name: str = "Submitted compound",
) -> dict[str, Any]:
    """Screen limited structural rules without predicting safety or an ICH class.

    Legacy statistical/qsar keys remain for callers, with an explicit missing
    statistical method. Local dossier assertions are unverified source leads.
    """
    try:
        from rdkit import Chem
    except ImportError:
        return _screening_error("RDKit not installed")

    if not isinstance(smiles, str) or not smiles.strip():
        return _screening_error("Invalid SMILES")
    mol = Chem.MolFromSmiles(smiles)
    if not mol:
        return _screening_error("Invalid SMILES")

    can_smiles = Chem.MolToSmiles(mol, isomericSmiles=True)
    expert_alerts, screening_inventory = _run_expert_rule_screen(can_smiles)
    evidence = []
    for alert in expert_alerts:
        evidence.append(
            make_evidence(
                compound=compound_name,
                smiles=can_smiles,
                evidence_type="structural rule match",
                endpoint="bacterial mutagenicity screening",
                result="Rule matched; mutagenicity not determined",
                source_tier="qsar",
                source_name=SCREENING_METHOD,
                reasoning=alert["reasoning"],
                confidence="Low",
                method=SCREENING_METHOD,
                alert=alert["alert"],
                mechanism=alert["mechanism"],
                regulatory_mapping=["Expert review required; no ICH M7 class assigned"],
                details=alert,
            )
        )

    shared_alerts = []
    ds_note = ""
    if drug_substance_smiles:
        ds_mol = Chem.MolFromSmiles(drug_substance_smiles)
        if ds_mol:
            for alert in expert_alerts:
                pattern = Chem.MolFromSmarts(ASHBY_ALERTS[alert["alert"]]["smarts"])
                if pattern and ds_mol.HasSubstructMatch(pattern):
                    shared_alerts.append(alert["alert"])
            if shared_alerts:
                ds_note = (
                    " Shared rule motif(s) with the drug substance: " + ", ".join(shared_alerts)
                    + ". Motif overlap alone does not establish equivalent reactivity, a negative drug-substance result or impurity control; expert review remains required."
                )
        else:
            ds_note = " Drug-substance SMILES was invalid; shared-motif comparison was not performed."

    historical_evidence = []
    # Keep local assertions as source leads, including their original class hint.
    # Neither the cited assays nor the dossier's identity/class claims are verified.
    known = next(
        (record for key, record in KNOWN_MUTAGENS.items() if canonicalize_smiles(key) == can_smiles),
        None,
    )
    if known:
        historical = {
            "method": "Unverified local dossier",
            "alert": "Local historical record (unverified)",
            "name": known["name"],
            "evidence": known["evidence"],
            "reference": known["evidence"],
            "reported_ich_m7_class": known["class"],
            "verification_status": "unverified",
            "source_verified": False,
            "reasoning": "A local dossier entry matches the submitted structure. Its identity, toxicology and class assertions have not been independently verified; source review is required.",
        }
        historical_evidence.append(historical)
        evidence.append(
            make_evidence(
                compound=known["name"],
                smiles=can_smiles,
                evidence_type="unverified local historical assertion",
                endpoint="reported mutagenicity / carcinogenicity",
                result="Local dossier assertion; unverified",
                source_tier="inference",
                source_name="Unverified local historical dossier",
                reasoning=historical["reasoning"],
                confidence="Low",
                method=historical["method"],
                alert=historical["alert"],
                regulatory_mapping=["Source verification required; no ICH M7 class assigned"],
                details=historical,
            )
        )
    evidence.extend(_experimental_evidence(can_smiles, compound_name))

    if expert_alerts:
        note = "Structural rule match(es) require expert review. Mutagenicity is undetermined and no ICH M7 class is assigned."
        structural_explanation = " | ".join(f"{a['alert']}: {a['mechanism']}" for a in expert_alerts)
    else:
        note = "No alert identified in the completed limited rules. Mutagenicity remains undetermined; this is not a negative result or a safety conclusion."
        structural_explanation = "No alert identified in completed SMARTS rules; rule coverage is limited and has not been validated."
        if screening_inventory["execution_status"] != "completed":
            note = "Structural rule screening is incomplete; rule execution failed or was unavailable. Mutagenicity is undetermined and expert review is required."
            structural_explanation = "Rule execution was incomplete; a complete no-alert finding is unavailable."
        evidence.append(
            make_evidence(
                compound=compound_name,
                smiles=can_smiles,
                evidence_type="structural screening observation",
                endpoint="bacterial mutagenicity screening",
                result="No rule matched; mutagenicity undetermined" if screening_inventory["execution_status"] == "completed" else "Rule execution incomplete; a complete finding is unavailable",
                source_tier="qsar",
                source_name=SCREENING_METHOD,
                reasoning=note,
                confidence="Low",
                method=SCREENING_METHOD,
                regulatory_mapping=["Expert review required; no ICH M7 class assigned"],
                details={"limitations": list(SCREENING_LIMITATIONS)},
            )
        )
    if historical_evidence:
        note += " A local historical dossier entry also requires source verification before use."
    summary = _screening_summary(expert_alerts)
    if screening_inventory["execution_status"] != "completed":
        summary["expert_call"] = "Incomplete rule execution; only completed-rule findings are available"
        if expert_alerts:
            note += " Some rule executions failed or were unavailable; this is not a completed screen."

    return {
        "status": "review" if historical_evidence or not expert_alerts else "alert",
        "class": UNASSIGNED_CLASS,
        "screening_method": SCREENING_METHOD,
        "alerts": expert_alerts + historical_evidence,
        "expert_alerts": expert_alerts,
        "statistical_alerts": [],
        "historical_evidence": historical_evidence,
        "shared_alerts": shared_alerts,
        "screening_inventory": screening_inventory,
        "qsar_summary": summary,
        "structural_explanation": structural_explanation,
        "evidence_objects": sort_evidence(evidence),
        "ttc_info": calculate_ttc_limit(daily_dose_mg),
        "canonical_smiles": can_smiles,
        "limitations": list(SCREENING_LIMITATIONS),
        "note": note + ds_note,
    }
