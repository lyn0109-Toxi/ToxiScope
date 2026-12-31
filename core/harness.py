from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import platform
from typing import Any

from .qsar import REFERENCE_REVIEW_VERSION, attach_statistical_result


HARNESS_VERSION = "v4.7.0"
ENGINE = "Antigravity v2.5"
POLICY_RANGE = "R01-R13"


POLICY_RULES = [
    {"id": "R01", "name": "Think Before Coding", "check": "Assessment states purpose and scope."},
    {"id": "R02", "name": "Simplicity First", "check": "Output keeps screening logic direct and explainable."},
    {"id": "R03", "name": "Surgical Changes", "check": "Only requested toxicology evidence workflow is affected."},
    {"id": "R04", "name": "Plan Work Review", "check": "Result contains validation gates and worker-report."},
    {"id": "R05", "name": "Regulatory Sync", "check": "Assessment maps to ICH M7 and Q3A/Q3B where relevant."},
    {"id": "R06", "name": "RDKit Availability", "check": "RDKit import status is recorded."},
    {"id": "R07", "name": "Evidence Required", "check": "Every decision has structured evidence objects."},
    {"id": "R08", "name": "Screening Transparency", "check": "Output labels expert rules, optional local read-across kNN execution state, applicability and remaining validation gaps separately."},
    {"id": "R09", "name": "Source Tiering", "check": "Sources are tiered by guideline, compendial, identity, experimental, screening, or inference."},
    {"id": "R10", "name": "Structural Explanation", "check": "Alerting substructure and mechanism are explained."},
    {"id": "R11", "name": "Degradation Link", "check": "Local reference candidates and reaction hypotheses retain provenance and review limitations when available."},
    {"id": "R12", "name": "CTD Readiness", "check": "Narrative links decision to submission language."},
    {"id": "R13", "name": "Human Review", "check": "Final result remains decision support pending expert review."},
]


@dataclass
class HarnessGate:
    gate: str
    status: str
    detail: str


def get_harness_manifest(project_id: str = "TXS-2026-001", analyst: str = "Lee Young-nam") -> dict[str, Any]:
    runtime_versions = {"python": platform.python_version()}
    for package in ("rdkit", "streamlit", "numpy", "pandas"):
        try:
            runtime_versions[package] = version(package)
        except PackageNotFoundError:
            runtime_versions[package] = None
    return {
        "status": "Harness Active",
        "version": HARNESS_VERSION,
        "engine": ENGINE,
        "policy": POLICY_RANGE,
        "project_id": project_id,
        "analyst": analyst,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runtime_versions": runtime_versions,
        "rules": POLICY_RULES,
        "scope": "Software workflow and output completeness checks only; not scientific validation or regulatory acceptance.",
    }


def rdkit_status() -> HarnessGate:
    try:
        from rdkit import rdBase

        return HarnessGate("RDKit", "pass", f"RDKit available: {rdBase.rdkitVersion}")
    except Exception as exc:
        return HarnessGate("RDKit", "fail", f"RDKit unavailable: {exc}")


def validate_assessment(result: dict[str, Any]) -> list[dict[str, Any]]:
    evidence = result.get("evidence_objects", [])
    checked = attach_statistical_result(result, result.get("statistical_model"))
    model = checked["statistical_model"]
    source = result.get("statistical_model")
    source = source if isinstance(source, dict) else {}
    source_binding = source.get("input_binding")
    source_binding = source_binding if isinstance(source_binding, dict) else {}
    provenance = source.get("provenance")
    provenance = provenance if isinstance(provenance, dict) else {}
    metadata_current = (
        model.get("error_code") != "assessment_binding_mismatch"
        and source.get("run_status") == model["run_status"]
        and all(source.get(key) == model.get(key) and model.get(key)
                for key in ("schema", "adapter_version", "model_id", "model_version", "engine_version", "method_kind", "endpoint"))
        and all(source_binding.get(key) == model["input_binding"].get(key) and source_binding.get(key)
                for key in ("canonical_smiles", "graph_fingerprint"))
        and all(provenance.get(key) == model["provenance"].get(key) and provenance.get(key)
                for key in ("jar_sha256", "download_sha256", "qmrf_url", "model_license"))
    )
    if model["run_status"] == "completed":
        metadata_current = metadata_current and (
            source.get("graph_processing_verification") is True
            and model.get("graph_processing_verification") is True
            and isinstance(source.get("reported_engine_output"), dict)
            and isinstance(source.get("completed_at_utc"), str) and bool(source["completed_at_utc"])
        )
    model_detail = (
        f"Local read-across kNN state={model['run_status']}; model={model['model_id']} {model['model_version']}; "
        f"engine={model['engine_version']}; applicability={model['applicability']['status']}; "
        f"usable model signal={model['prediction']}. ADI is not a probability. "
    )
    alerts = result.get("alerts", [])
    structural = result.get("structural_explanation")

    gates = [
        rdkit_status(),
        HarnessGate(
            "Structure Input",
            "fail" if result.get("status") == "error" else "pass" if (result.get("structure_audit") or {}).get("status") == "passed" else "review",
            "Supplied-graph processing only; chemical identity is not verified. "
            + str((result.get("structure_audit") or {}).get("status", "Not recorded")),
        ),
        HarnessGate(
            "Evidence Object",
            "pass" if evidence else "review",
            f"{len(evidence)} structured evidence item(s) attached.",
        ),
        HarnessGate(
            "Screening Transparency",
            "pass" if result.get("screening_method") and result.get("limitations") and metadata_current else "review",
            f"Method={result.get('screening_method', 'Not recorded')}; " + model_detail
            + "This checks execution disclosure and current metadata, not predictive validity.",
        ),
        HarnessGate(
            "Local QSAR Traceability",
            "pass" if metadata_current else "review",
            model_detail + ("Current adapter, artifact and input-binding metadata recorded. " if metadata_current else "Missing, inconsistent or unverifiable execution metadata; reassessment is required. ")
            + "A workflow pass does not validate training data, source studies, model accuracy or regulatory acceptance.",
        ),
        HarnessGate(
            "QSAR Scientific Validation",
            "review",
            "The app has not reproduced independent external predictive validation for the local Ames read-across kNN model. Technical execution probes and metadata checks do not establish sensitivity, specificity or nitrosamine-wide applicability.",
        ),
        HarnessGate(
            "Independent Method Complementarity",
            "review",
            "Independent validated complementarity between expert rules and read-across kNN is not established. Matching outputs are not a final concordance or ICH M7 conclusion; disagreements require qualified review.",
        ),
        HarnessGate(
            "Structural Explanation",
            "pass" if structural else "review",
            structural or "No structural explanation generated.",
        ),
        HarnessGate(
            "ICH M7 Classification",
            "review",
            "No final ICH M7 class is established by expert rules or the optional read-across kNN model. Qualified evidence review is required.",
        ),
        HarnessGate(
            "Reference Integrity",
            "pass" if result.get("reference_review_version") == REFERENCE_REVIEW_VERSION and not result.get("source_quality_issues") else "review",
            f"Reference exclusion policy={result.get('reference_review_version', 'Not recorded')}; "
            f"{len(result.get('source_quality_issues') or [])} known quarantined record(s) excluded. "
            "This checks current exclusion metadata, not independent study validation or complete coverage.",
        ),
        HarnessGate(
            "Alert Traceability",
            "pass" if not alerts or all(a.get("alert") and a.get("method") for a in alerts) else "review",
            f"{len(alerts)} alert(s) with method labels.",
        ),
        HarnessGate(
            "Human Review",
            "review",
            "Decision-support output; final regulatory position requires qualified expert review.",
        ),
    ]
    return [asdict(gate) for gate in gates]


def validate_package(package: dict[str, Any]) -> list[dict[str, Any]]:
    gates = validate_assessment(package.get("assessment", {}))
    known = package.get("known_impurity_matches", [])
    degradants = package.get("degradation_products", [])
    narrative = package.get("narrative", "")
    rule_audit = package.get("degradation_rule_audit") or {}
    quarantine_count = rule_audit.get("quarantined_rule_count", "Not recorded") if isinstance(rule_audit, dict) else "Not recorded"
    gates.extend(
        [
            asdict(
                HarnessGate(
                    "Known Impurity Search",
                    "review",
                    f"{len(known)} local reference candidate(s) recorded. Count and metadata trace software output only; source verification, identity, pharmacopoeial coverage and sample occurrence require qualified review. An empty result does not establish absence or complete coverage.",
                )
            ),
            asdict(
                HarnessGate(
                    "Degradation Assessment",
                    "review",
                    f"{len(degradants)} local reference candidate(s) or reaction-rule hypothesis row(s) recorded; quarantined rule count={quarantine_count}. Count traces software output only; formation, mechanism and impurity relevance are not validated and require qualified review. An empty result does not establish stability or absence of degradants.",
                )
            ),
            asdict(
                HarnessGate(
                    "Regulatory Narrative",
                    "pass" if len(narrative) > 80 else "review",
                    "Draft narrative generated for expert review." if narrative else "Narrative missing.",
                )
            ),
        ]
    )
    if "intake_classification_review" in package:
        from .intake_review import replay_intake_review
        reviewed = replay_intake_review(package.get("assessment", {}), package["intake_classification_review"])
        gates.append(asdict(HarnessGate("Intake / ICH M7 Evidence Review", "pass" if reviewed["status"] == "current" else "review",
            "Input/source snapshot checked; reference AI and reviewer-recorded conditional class are not an adopted specification, independently verified studies or final ICH classification.")))
    return gates


def build_worker_report(
    package: dict[str, Any],
    project_id: str = "TXS-2026-001",
    analyst: str = "Lee Young-nam",
) -> dict[str, Any]:
    raw_assessment = package.get("assessment", {})
    assessment = attach_statistical_result(raw_assessment, raw_assessment.get("statistical_model"))
    gates = validate_package(package)
    passed = len([g for g in gates if g["status"] == "pass"])
    review = len([g for g in gates if g["status"] == "review"])
    failed = len([g for g in gates if g["status"] == "fail"])

    report = {
        "schema": "worker-report.v1",
        "harness": get_harness_manifest(project_id=project_id, analyst=analyst),
        "summary": {
            "classification": assessment.get("class"),
            "status": assessment.get("status"),
            "qsar_concordance": assessment.get("qsar_summary", {}).get("concordance"),
            "screening_method": assessment.get("screening_method"),
            "limitations": assessment.get("limitations", []),
            "statistical_model": {
                key: assessment["statistical_model"].get(key)
                for key in ("run_status", "model_id", "model_version", "engine_version", "method_kind", "prediction", "reported_prediction", "applicability", "independent_complementarity_established", "scientific_validation_status")
            },
            "evidence_count": len(assessment.get("evidence_objects", [])),
            "known_impurity_count": len(package.get("known_impurity_matches", [])),
            "degradation_product_count": len(package.get("degradation_products", [])),
        },
        "validation": {
            "scope": "Software workflow and output completeness checks only; not scientific validation or regulatory acceptance.",
            "passed": passed,
            "review": review,
            "failed": failed,
            "gates": gates,
        },
        "decision": {
            "use": "decision support",
            "limitation": "Expert structural alerts and optional local VEGA Ames statistical read-across kNN output support evidence review. App-specific external predictive validation, independently validated method complementarity, calibrated mutagenicity probabilities and final ICH M7 classification are not established. Model applicability is endpoint-specific and is not a safety probability. No-alert, shared-alert and negative model findings require review. Local historical dossier assertions require source verification. Workflow checks do not establish scientific validity or regulatory acceptance.",
        },
    }
    if "intake_classification_review" in package:
        from .intake_review import replay_intake_review
        reviewed = replay_intake_review(raw_assessment, package["intake_classification_review"])
        report["intake_classification_review"] = reviewed
    return report
