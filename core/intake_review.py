"""Source-bound intake references and conditional ICH M7 review paths.

No network, potency prediction, adopted project AI or final classification.
Reviewer entries remain attestations, not independently verified studies.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
from functools import lru_cache
from urllib.parse import urlparse
from .structure import canonical_molecule_from_smiles, audit_rule_atoms
from .nitrosamine import review_nitrosamine_context
from .qsar import GENOTOX_REVIEW_VERSION, SCREENING_RULESET_VERSION

SCHEMA = "intake-classification-review.v1"
VERSION = "intake-classification-review.2026-12-31.v1"
CATALOGUE_PATH = Path(__file__).parent / "data" / "nitrosamine_intake_sources.json"
M7_URL = "https://www.fda.gov/media/170461/download"
FDA_AI_URL = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits"
RESULTS = ("not_reviewed", "not_available", "positive", "negative", "equivocal", "conflicting")
FLAGS = ("source_applicability_confirmed", "single_impurity_scope_confirmed", "human_review_confirmed", "bacterial_study_adequacy_confirmed", "carcinogenicity_study_adequacy_confirmed", "analogue_negative_adequacy_confirmed", "same_alert_environment_confirmed")
TEXT = ("reviewer", "notes", "bacterial_source_url", "carcinogenicity_source_url", "analogue_smiles", "analogue_source_url")
TITLES = {1: {"ko": "변이원성·발암성 근거", "en": "Mutagenicity and carcinogenicity evidence"}, 2: {"ko": "변이원성 · 발암성 자료 없음", "en": "Mutagenicity; carcinogenicity data unavailable"}, 3: {"ko": "구조 경고 · 변이원성 자료 없음", "en": "Structural alert; mutagenicity data unavailable"}, 4: {"ko": "동일 환경 경고 · 관련 물질 음성", "en": "Same alert environment; negative reference compound"}, 5: {"ko": "적절한 음성 근거", "en": "Adequate negative evidence"}}
CRITERIA = {1: ["bacterial_positive", "carcinogenicity_positive", "reviewer_attestation"], 2: ["bacterial_positive", "carcinogenicity_data_absence_reviewed", "reviewer_attestation"], 3: ["structural_alert", "bacterial_data_absence_reviewed", "carcinogenicity_data_absence_reviewed", "reviewer_attestation"], 4: ["structural_alert", "bacterial_data_absence_reviewed", "analogue_bacterial_negative", "same_alert_environment", "reviewer_attestation"], 5: ["bacterial_negative", "reviewer_attestation"]}


def _number(value, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if math.isfinite(value) and (value > 0 if positive else value >= 0) else None
    except (OverflowError, ValueError):
        return None


def _url(value):
    if not isinstance(value, str) or len(value) > 2000:
        return ""
    try:
        p = urlparse(value.strip())
        return value.strip() if p.scheme == "https" and p.hostname and not p.username and not p.password else ""
    except ValueError:
        return ""


def load_intake_catalogue():
    """Return a detached view; source bytes, not file dates, invalidate parsing."""
    try:
        return deepcopy(_parse_intake_catalogue(CATALOGUE_PATH.read_bytes()))
    except OSError:
        return {"status": "unavailable", "version": None, "snapshot_date": None, "fingerprint": None, "records": []}


@lru_cache(maxsize=2)
def _parse_intake_catalogue(payload):
    try:
        data = json.loads(payload)
        if data.get("schema") != "nitrosamine-intake-sources.v1" or not isinstance(data.get("records"), list):
            raise ValueError("Unsupported intake source snapshot")
        records, ids = [], set()
        for raw in data["records"]:
            row = deepcopy(raw); _, graph = canonical_molecule_from_smiles(row.get("smiles"))
            if (not isinstance(row.get("id"), str) or not row["id"] or row["id"] in ids or row.get("jurisdiction") not in {"FDA", "EMA"}
                    or _number(row.get("ai_ng_day"), positive=True) is None or graph.get("status") != "passed" or not _url(row.get("source_url"))
                    or not all(isinstance(row.get(k), str) and row[k].strip() for k in ("name", "cas", "source_section", "source_date", "retrieved_on", "basis"))):
                raise ValueError("Invalid intake reference")
            host = urlparse(row["source_url"]).hostname
            if not (host == "fda.gov" or host.endswith(".fda.gov") or host == "ema.europa.eu" or host.endswith(".ema.europa.eu")):
                raise ValueError("Unrecognised authority")
            row.update(canonical_smiles=graph["canonical_smiles"], graph_fingerprint=graph["graph_fingerprint"], ai_ng_day=float(row["ai_ng_day"]))
            ids.add(row["id"]); records.append(row)
        return {"status": "current", "version": data.get("version") or data["schema"], "snapshot_date": data.get("snapshot_date"), "fingerprint": hashlib.sha256(payload).hexdigest(), "records": records}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {"status": "unavailable", "version": None, "snapshot_date": None, "fingerprint": None, "records": []}


def _binding(assessment):
    _, graph = canonical_molecule_from_smiles(assessment.get("canonical_smiles")); saved = assessment.get("structure_audit")
    saved = saved if isinstance(saved, dict) else {}
    dose = assessment.get("ttc_info"); dose = dose if isinstance(dose, dict) else {}
    valid = bool(graph.get("status") == "passed" and assessment.get("genotox_review_version") == GENOTOX_REVIEW_VERSION and all(graph.get(k) and graph.get(k) == saved.get(k) for k in ("canonical_smiles", "graph_fingerprint")))
    return {"canonical_smiles": graph.get("canonical_smiles"), "graph_fingerprint": graph.get("graph_fingerprint"), "daily_dose_mg": _number(dose.get("daily_dose_mg"), positive=True)}, valid


def _request(value, binding):
    value = value if isinstance(value, dict) else {}; r = {k: value.get(k) is True for k in FLAGS}
    r.update({k: value.get(k, "").strip()[:2000] if isinstance(value.get(k, ""), str) else "" for k in TEXT})
    for k in ("bacterial_source_url", "carcinogenicity_source_url", "analogue_source_url"): r[k] = _url(r[k])
    for k in ("bacterial_result", "carcinogenicity_result"): r[k] = value.get(k) if value.get(k) in RESULTS else "not_reviewed"
    r.update(jurisdiction=value.get("jurisdiction") if value.get("jurisdiction") in ("FDA", "EMA") else "FDA", concentration_ppm=_number(value.get("concentration_ppm")), input_binding=deepcopy(value.get("input_binding", binding)))
    return r


def _withheld(binding, request, catalogue, reason):
    return {"schema": SCHEMA, "version": VERSION, "status": "withheld", "input_binding": binding, "catalogue_version": catalogue.get("version"), "catalogue_fingerprint": catalogue.get("fingerprint"), "snapshot_date": catalogue.get("snapshot_date"), "request": request,
            "intake": {"status": "withheld", "jurisdiction": request["jurisdiction"], "reference": None, "matched_references": [], "reference_limit_ppm": None, "exposure_ng_day": None, "ratio": None, "comparison_status": "withheld", "adopted_ai_ng_day": None, "decision": "expert_review_required"},
            "classification": {"candidate_class": None, "final_class": None, "status": "evidence_review_required", "matrix": [], "evidence": [], "gaps": [reason], "nitrosamine_scope": False}, "limitations": [reason], "source_urls": [M7_URL, FDA_AI_URL]}


def _qualification(request, endpoint):
    return bool(request[endpoint + "_source_url"] and request[endpoint + "_study_adequacy_confirmed"] and request["human_review_confirmed"] and request["reviewer"])


def build_intake_classification_review(assessment, request=None):
    assessment = assessment if isinstance(assessment, dict) else {}
    binding, valid = _binding(assessment); catalogue = load_intake_catalogue(); r = _request(request, binding)
    if not valid or r["input_binding"] != binding:
        return _withheld(binding, r, catalogue, "input_binding_unconfirmed")
    if catalogue["status"] != "current":
        return _withheld(binding, r, catalogue, "intake_catalogue_unavailable")
    result = _withheld(binding, r, catalogue, "evidence_not_reviewed"); result["status"] = "current"
    result["limitations"] = ["reference_not_project_adoption", "single_impurity_lifetime_reference_only", "no_automatic_ltl_adjustment", "no_automatic_cpca", "no_final_class_or_compliance", "user_evidence_not_independently_verified", "source_snapshot_requires_currency_review"]
    context = review_nitrosamine_context(binding["canonical_smiles"])
    nitroso, cohort = bool(context.get("n_nitroso_sites")), bool(context.get("generic_ttc_withheld"))
    from rdkit import Chem
    reviewed_molecule, _ = canonical_molecule_from_smiles(binding["canonical_smiles"])
    individual_graph = bool(reviewed_molecule is not None and len(Chem.GetMolFrags(reviewed_molecule)) == 1
                            and not any(atom.GetIsotope() for atom in reviewed_molecule.GetAtoms()))
    records = [deepcopy(row) for row in catalogue["records"] if all(row.get(k) == binding[k] for k in ("canonical_smiles", "graph_fingerprint"))]
    selected = [row for row in records if row["jurisdiction"] == r["jurisdiction"]]
    intake = result["intake"]
    intake.update(status="reference_identified" if len(selected) == 1 else "no_reference", matched_references=records, comparison_status="not_entered", reference=selected[0] if len(selected) == 1 else None)
    if len(selected) > 1:
        intake.update(status="withheld", comparison_status="withheld"); result["limitations"].append("ambiguous_authority_reference")
    reference, dose = intake["reference"], binding["daily_dose_mg"]
    if reference and dose:
        limit = reference["ai_ng_day"] / dose
        intake["reference_limit_ppm"] = limit if math.isfinite(limit) else None
    if r["concentration_ppm"] is not None:
        intake["comparison_status"] = "withheld"
        if reference and dose and r["source_applicability_confirmed"] and r["single_impurity_scope_confirmed"]:
            exposure = r["concentration_ppm"] * dose; ratio = exposure / reference["ai_ng_day"]
            if math.isfinite(exposure) and math.isfinite(ratio):
                intake.update(exposure_ng_day=exposure, ratio=ratio, comparison_status="below_reference" if ratio < 1 else "above_reference" if ratio > 1 else "at_reference")
    inventory = assessment.get("screening_inventory"); inventory = inventory if isinstance(inventory, dict) else {}
    audit = audit_rule_atoms(assessment)
    rule_current = inventory.get("ruleset_version") == SCREENING_RULESET_VERSION and inventory.get("execution_status") == "completed" and audit.get("status") == "passed"
    matched = [row for row in inventory.get("rules", []) if isinstance(row, dict) and type(row.get("match_count")) is int and row["match_count"] > 0] if rule_current else []
    bq, cq = _qualification(r, "bacterial"), _qualification(r, "carcinogenicity")
    attested = bool(r["human_review_confirmed"] and r["reviewer"])
    analogue, analogue_audit = canonical_molecule_from_smiles(r["analogue_smiles"]); shared_queries = False
    if analogue is not None and analogue_audit["canonical_smiles"] != binding["canonical_smiles"] and matched:
        try:
            from rdkit import Chem
            shared_queries = all(analogue.HasSubstructMatch(Chem.MolFromSmarts(row["smarts"])) for row in matched)
        except Exception:
            shared_queries = False
    criteria = {"reviewer_attestation": attested, "structural_alert": bool(matched),
        "bacterial_positive": bq and r["bacterial_result"] == "positive", "bacterial_negative": bq and r["bacterial_result"] == "negative",
        "bacterial_data_absence_reviewed": bq and r["bacterial_result"] == "not_available", "carcinogenicity_positive": cq and r["carcinogenicity_result"] == "positive",
        "carcinogenicity_data_absence_reviewed": cq and r["carcinogenicity_result"] == "not_available",
        "analogue_bacterial_negative": bool(attested and r["analogue_source_url"] and r["analogue_negative_adequacy_confirmed"] and shared_queries),
        "same_alert_environment": bool(attested and r["same_alert_environment_confirmed"] and shared_queries)}
    conflicting = (r["bacterial_result"] in {"conflicting", "equivocal"} or r["carcinogenicity_result"] in {"conflicting", "equivocal"}
                   or (bq and cq and {r["bacterial_result"], r["carcinogenicity_result"]} == {"positive", "negative"}))
    matrix = []
    for cls, required in CRITERIA.items():
        met = [key for key in required if criteria[key]]
        status = "supported_review_path" if len(met) == len(required) else "evidence_missing"
        if not individual_graph: status = "blocked_scope"
        elif conflicting: status = "conflicting"
        elif cls in {4, 5} and (cohort or context.get("status") == "not_performed"): status = "blocked_scope"
        elif cls == 5 and r["carcinogenicity_result"] == "positive": status = "blocked_scope"
        matrix.append({"class": cls, "title": deepcopy(TITLES[cls]), "required": list(required), "met": met, "missing": [key for key in required if key not in met], "status": status})
    supported = [row["class"] for row in matrix if row["status"] == "supported_review_path"]
    candidate = next((cls for cls in (1, 2, 5, 4, 3) if cls in supported), None)
    gaps = []
    if not attested: gaps.append("reviewer_attestation_missing")
    if not individual_graph: gaps.append("individual_impurity_graph_unconfirmed")
    if not rule_current: gaps.append("rule_snapshot_unconfirmed")
    if not bq: gaps.append("bacterial_evidence_not_qualified")
    if not cq: gaps.append("carcinogenicity_evidence_not_qualified")
    if cohort: gaps.append("nitrosamine_specific_followup_needed")
    if conflicting: gaps.append("conflicting_or_equivocal_evidence")
    if cq and r["carcinogenicity_result"] == "negative" and candidate != 5: gaps.append("carcinogenicity_negative_specialist_path_not_automated")
    if (assessment.get("statistical_model") or {}).get("run_status") == "completed": gaps.append("local_qsar_not_experimental_or_complementarity_evidence")
    result["classification"] = {"candidate_class": candidate, "final_class": None,
        "status": "conflicting_evidence" if conflicting else "conditional_candidate" if candidate else "scope_review_required" if cohort else "evidence_review_required",
        "matrix": matrix, "evidence": [{"endpoint": endpoint, "result": r[endpoint + "_result"], "source_url": r[endpoint + "_source_url"], "qualified": qualified, "provenance": "user_attested_not_independently_verified"} for endpoint, qualified in (("bacterial", bq), ("carcinogenicity", cq))],
        "gaps": gaps, "nitrosamine_scope": nitroso, "high_potency_scope": cohort, "automated_complementary_qsar_class5": False}
    result["source_urls"] = list(dict.fromkeys([M7_URL, FDA_AI_URL, *[row["source_url"] for row in records]]))
    return result


def replay_intake_review(assessment, snapshot):
    binding, _ = _binding(assessment if isinstance(assessment, dict) else {}); catalogue = load_intake_catalogue()
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "current" or snapshot.get("schema") != SCHEMA or snapshot.get("version") != VERSION
            or snapshot.get("input_binding") != binding or snapshot.get("catalogue_fingerprint") != catalogue["fingerprint"] or not isinstance(snapshot.get("request"), dict)):
        return _withheld(binding, _request({}, binding), catalogue, "saved_review_stale_or_unbound")
    return build_intake_classification_review(assessment, snapshot["request"])


def intake_review_text(assessment, snapshot):
    review = replay_intake_review(assessment, snapshot); i, c = review["intake"], review["classification"]
    lines = ["Nitrosamine intake / ICH M7 evidence review:", "- Review state: " + review["status"], "- Source snapshot: " + str(review.get("snapshot_date")), "- Jurisdiction: " + i["jurisdiction"],
             "- ICH M7 conditional review candidate: " + ("Class " + str(c["candidate_class"]) if c["candidate_class"] else "Not established"), "- Final ICH M7 class / adopted project AI / compliance: Not assigned."]
    if i["reference"]:
        row = i["reference"]
        lines += [f"- Official-table reference: {row['name']} | CAS {row['cas']} | {row['ai_ng_day']:g} ng/day | {row['basis']}.", "- Source: " + row["source_url"] + " | " + row["source_section"] + " | " + row["source_date"], "- Exact graph match does not verify customer-sample identity or project applicability."]
    if i["reference_limit_ppm"] is not None: lines.append(f"- Reference conversion only: {i['reference_limit_ppm']:.8g} ppm at recorded daily dose; not an adopted specification.")
    if i["exposure_ng_day"] is not None: lines.append(f"- Entered concentration scenario: {i['exposure_ng_day']:.8g} ng/day; reference ratio={i['ratio']:.8g}; {i['comparison_status']}; not a safety or compliance verdict.")
    for e in c["evidence"]: lines.append(f"- User-recorded {e['endpoint']}: {e['result']} | adequacy attestation={e['qualified']} | {e['source_url'] or 'No source'}; not independently verified.")
    lines += ["- Reviewer: " + review["request"].get("reviewer", ""), "- Review notes: " + review["request"].get("notes", ""), "- Review gaps: " + ", ".join(c["gaps"]), "- No automated CPCA, less-than-lifetime adjustment, multiple-nitrosamine aggregation or Class 5 from local QSAR is performed.", "- Nitrosamine/cohort Class 4/5 paths require specialist review outside this automated candidate workflow; a negative Ames alone does not set AI=1500 ng/day."]
    return "\n".join(lines)
