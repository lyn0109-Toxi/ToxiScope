"""Read-only, source-bound snapshots for graphical compound review reports.

Saved display summaries do not supply scientific findings. The limited rule
screen is replayed locally, saved QSAR packets use the established attachment
policy, and ICH M7 inputs are replayed as user attestations. Export never runs
or downloads a statistical model or adopts an intake or final class.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
from pathlib import Path

SCHEMA = "compound-report-snapshot.v1"
VERSION = "compound-report.2026-12-31.v1"
MAX_PACKAGE_BYTES = 8 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024
_BINDING_KEYS = {"project_id", "compound_name", "daily_dose_mg", "input_sha256", "graph_fingerprint"}
_ROOT = Path(__file__).resolve().parents[1]
_SOURCE_PATHS = (
    "core/qsar.py", "core/structure.py", "core/structural_alerts.py",
    "core/qsar_vega.py", "core/intake_review.py", "core/nitrosamine.py",
    "core/genotoxicity_sources.py", "core/data/nitrosamine_intake_sources.json",
    "scripts/vega/VegaAmesRunner.java", "presentation/genotox_dashboard.py",
)


class CompoundReportError(ValueError):
    """The requested current report cannot be verified."""


def _json(value, maximum=MAX_SNAPSHOT_BYTES):
    try:
        result = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                            separators=(",", ":"))
        size = len(result.encode("utf-8"))
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError) as exc:
        raise CompoundReportError("Report inputs must contain bounded, finite UTF-8 JSON values.") from exc
    if size > maximum:
        raise CompoundReportError("The report input exceeds its bounded size.")
    return result


def _digest(value):
    return sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def _policies():
    from .intake_review import VERSION as intake_version
    from .nitrosamine import NITROSAMINE_REVIEW_VERSION
    from .qsar import GENOTOX_REVIEW_VERSION, REFERENCE_REVIEW_VERSION, SCREENING_RULESET_VERSION, TTC_CALCULATION_VERSION
    from .qsar_vega import ADAPTER_VERSION, ENGINE_JAR_SHA256, ENGINE_VERSION, MODEL_ID, MODEL_VERSION
    from .structure import AUDIT_VERSION, PARSER_POLICY_VERSION
    return {"export": VERSION, "genotoxicity": GENOTOX_REVIEW_VERSION,
        "rule_screening": SCREENING_RULESET_VERSION, "reference_review": REFERENCE_REVIEW_VERSION,
        "structure_audit": AUDIT_VERSION, "parser": PARSER_POLICY_VERSION,
        "intake_review": intake_version, "nitrosamine": NITROSAMINE_REVIEW_VERSION,
        "ttc": TTC_CALCULATION_VERSION, "model_id": MODEL_ID, "model": MODEL_VERSION,
        "engine": ENGINE_VERSION, "adapter": ADAPTER_VERSION, "engine_jar_sha256": ENGINE_JAR_SHA256}


def _sources():
    rows = {}
    for relative in _SOURCE_PATHS:
        try:
            rows[relative] = _digest((_ROOT / relative).read_bytes())
        except OSError:
            rows[relative] = None
    from .intake_review import load_intake_catalogue
    catalogue = load_intake_catalogue()
    return {"files": rows, "catalogue_status": catalogue.get("status"),
            "catalogue_fingerprint": catalogue.get("fingerprint"),
            "catalogue_version": catalogue.get("version"), "snapshot_date": catalogue.get("snapshot_date"),
            "policies": _policies()}


@dataclass(frozen=True, slots=True)
class CompoundReportSnapshot:
    schema: str
    version: str
    request_json: str
    package_json: str = field(repr=False)
    data_json: str
    metadata_json: str
    fingerprint: str

    @property
    def metadata(self):
        return json.loads(self.metadata_json)


def _positive(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value > 0
    except (OverflowError, ValueError):
        return False


def _context(package, assessment, compound_name, project_id, expected):
    structure = assessment["structure_audit"]
    context = {"compound_name": compound_name, "project_id": project_id,
        "daily_dose_mg": assessment["ttc_info"]["daily_dose_mg"],
        "input_sha256": structure["input_sha256"], "graph_fingerprint": structure["graph_fingerprint"]}
    if expected is not None and (not isinstance(expected, Mapping) or set(expected) != _BINDING_KEYS
                                 or dict(expected) != context or not _positive(expected.get("daily_dose_mg"))):
        raise CompoundReportError("The current structure, name, project or dose differs from the report scope.")
    stored_context = package.get("structure_review")
    stored_context = stored_context.get("context") if isinstance(stored_context, Mapping) else None
    if isinstance(stored_context, Mapping) and any(stored_context.get(k) != context[k]
            for k in ("project_id", "compound_name", "daily_dose_mg") if k in stored_context):
        raise CompoundReportError("The saved structure-review context differs from the report scope.")
    manifests = [package.get("harness_manifest")]
    worker = package.get("worker_report")
    if isinstance(worker, Mapping):
        manifests.append(worker.get("harness"))
    if any(isinstance(m, Mapping) and isinstance(m.get("project_id"), str)
           and m["project_id"] != project_id for m in manifests):
        raise CompoundReportError("The saved package project differs from the report project.")
    reference = package.get("pharmacopoeial_review")
    reference_input = reference.get("input") if isinstance(reference, Mapping) else None
    if (isinstance(reference_input, Mapping) and isinstance(reference_input.get("compound_name"), str)
            and reference_input["compound_name"] != compound_name):
        raise CompoundReportError("The saved package compound label differs from the report compound label.")
    return context


def _current_assessment(parent, compound_name):
    if not isinstance(parent, dict) or parent.get("status") not in {"review", "alert"}:
        raise CompoundReportError("A successful current structural assessment is required.")
    raw_structure, ttc = parent.get("structure_audit"), parent.get("ttc_info")
    if not isinstance(raw_structure, dict) or not isinstance(ttc, dict) or not _positive(ttc.get("daily_dose_mg")):
        raise CompoundReportError("The stored raw structure or positive daily dose is unavailable.")
    from .qsar import assess_mutagenicity
    from .structure import audit_rule_atoms
    fresh = assess_mutagenicity(raw_structure.get("input_smiles"), daily_dose_mg=ttc["daily_dose_mg"],
                               compound_name=compound_name or "Submitted compound")
    if fresh.get("status") == "error" or fresh.get("structure_audit", {}).get("status") != "passed":
        raise CompoundReportError("The exact original structure is unsupported by the current parser.")
    for key in ("canonical_smiles", "structure_audit", "genotox_review_version", "reference_review_version",
                "screening_method", "screening_inventory", "expert_alerts"):
        if parent.get(key) != fresh.get(key):
            raise CompoundReportError("The structural screen is stale or differs from the current rules; reassess before exporting.")
    audit = audit_rule_atoms(parent)
    if audit.get("status") != "passed":
        raise CompoundReportError("The stored rule atoms cannot be verified against the original graph.")
    return fresh, audit


def build_compound_report_snapshot(current_package, *, compound_name="Submitted compound", project_id="",
                                   locale="ko", expected_binding=None):
    """Capture only a current source-bound review; no Java, HTTP or model work.

    UI callers pass all five expected-binding keys. Explicit labels describe
    the project and do not verify a sample's chemical identity. Absent study
    entries remain not reviewed; stale saved review entries are withheld.
    """
    if (locale not in ("ko", "en") or not isinstance(compound_name, str) or len(compound_name) > 2000
            or not isinstance(project_id, str) or len(project_id) > 200
            or not isinstance(current_package, Mapping)):
        raise CompoundReportError("Invalid compound report inputs.")
    package_json = _json(dict(current_package), MAX_PACKAGE_BYTES)
    package = json.loads(package_json)
    before = _sources()
    if any(value is None for path, value in before["files"].items()
           if path != "core/data/nitrosamine_intake_sources.json"):
        raise CompoundReportError("A required report policy source is unavailable.")
    assessment, atom_audit = _current_assessment(package.get("assessment"), compound_name)
    context = _context(package, assessment, compound_name, project_id, expected_binding)
    parent = package["assessment"]
    notices = [{"code": "rebuilt_derived_fields", "ko": "분류·요약·계산 표시는 현재 원자료에서 다시 구성했습니다.",
                "en": "Class, summary and calculation displays were rebuilt from current source inputs."}]
    from .qsar import attach_statistical_result
    saved_model = parent.get("statistical_model")
    if saved_model is not None:
        assessment = attach_statistical_result(assessment, saved_model)
        if assessment["statistical_model"] != saved_model:
            notices.append({"code": "model_packet_replayed", "ko": "저장된 모델 요약 대신 원 응답과 입력·모델 연결을 재해석했습니다.",
                            "en": "Saved model summaries were replaced by replay of the raw response and input/model binding."})
    else:
        notices.append({"code": "model_not_recorded", "ko": "저장된 통계 QSAR 실행 기록이 없어 미수행으로 표시합니다.",
                        "en": "No saved statistical QSAR execution record was supplied; it is shown as not performed."})
    from .intake_review import build_intake_classification_review, replay_intake_review
    saved_review = package.get("intake_classification_review")
    review = (replay_intake_review(assessment, saved_review) if saved_review is not None
              else build_intake_classification_review(assessment))
    review_state = "withheld" if review.get("status") != "current" else "current" if saved_review is not None else "default_unreviewed"
    if before["catalogue_status"] != "current":
        notices.append({"code": "intake_source_unavailable", "ko": "ICH M7·섭취량 참고자료의 현재 출처 연결을 확인하지 못해 해당 근거를 보류했습니다.",
                        "en": "The current ICH M7/intake-reference source linkage is unavailable; that evidence is withheld."})
    elif review_state == "withheld":
        notices.append({"code": "saved_review_withheld", "ko": "저장 검토의 구조·용량·출처 연결이 현재와 달라 검토 근거를 보류했습니다.",
                        "en": "The saved review differs in graph, dose or source binding; its evidence is withheld."})
    elif saved_review is not None and saved_review != review:
        notices.append({"code": "review_derived_fields_rebuilt", "ko": "ICH M7 후보·충족·누락 기준은 저장 입력으로 다시 검토했습니다.",
                        "en": "ICH M7 candidate and met/missing criteria were recomputed from saved review inputs."})
    context["review_state"] = review_state
    from presentation.genotox_dashboard import build_genotox_dashboard
    dashboard = build_genotox_dashboard(assessment, locale)
    request = {"compound_name": compound_name, "project_id": project_id, "locale": locale,
               "expected_binding": dict(expected_binding) if expected_binding is not None else None}
    data = {"assessment": assessment, "intake_review": review, "model": assessment["statistical_model"],
        "dashboard": dashboard, "atom_audit": atom_audit, "request": request, "context": context,
        "source_notices": notices}
    metadata = {"schema": SCHEMA, "version": VERSION, "compound_name": compound_name, "project_id": project_id,
        "locale": locale, "input_binding": {**{k: v for k, v in context.items() if k != "review_state"},
            "canonical_smiles": assessment["canonical_smiles"]}, "review_state": review_state,
        "source_binding": before, "policy_versions": before["policies"],
        "catalogue_fingerprint": before["catalogue_fingerprint"], "catalogue_version": before["catalogue_version"],
        "snapshot_date": before["snapshot_date"], "package_fingerprint": _digest(package_json),
        "source_fingerprint": _digest(_json(before)), "model_run_status": assessment["statistical_model"]["run_status"],
        "limited_rule_count": assessment["screening_inventory"]["rule_count"],
        "executed_rule_count": assessment["screening_inventory"]["executed_rule_count"],
        "scope": "Current input graph, limited structural rules, replayed saved QSAR record and user-attested ICH M7 criteria; not sample identity, original-study validation or a final regulatory decision."}
    request_json, data_json = _json(request), _json(data)
    fingerprint = _digest(_json([SCHEMA, VERSION, request_json, _digest(package_json), data_json, metadata]))
    metadata["snapshot_fingerprint"] = fingerprint
    if _sources() != before:
        raise CompoundReportError("Report sources or policies changed during preparation; refresh and retry.")
    return CompoundReportSnapshot(SCHEMA, VERSION, request_json, package_json, data_json,
                                  _json(metadata), fingerprint)


def validate_compound_report_snapshot(snapshot):
    """Return detached authoritative contents only after an exact current replay."""
    if not isinstance(snapshot, CompoundReportSnapshot) or snapshot.schema != SCHEMA or snapshot.version != VERSION:
        raise CompoundReportError("Unsupported compound report snapshot.")
    try:
        for field_name, maximum in (("request_json", MAX_SNAPSHOT_BYTES), ("package_json", MAX_PACKAGE_BYTES),
                                    ("data_json", MAX_SNAPSHOT_BYTES), ("metadata_json", MAX_SNAPSHOT_BYTES)):
            value = getattr(snapshot, field_name)
            if not isinstance(value, str) or len(value.encode("utf-8")) > maximum:
                raise CompoundReportError("The report snapshot is malformed or oversized.")
        request = json.loads(snapshot.request_json)
        fresh = build_compound_report_snapshot(json.loads(snapshot.package_json), compound_name=request["compound_name"],
            project_id=request["project_id"], locale=request["locale"], expected_binding=request["expected_binding"])
    except CompoundReportError:
        raise
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError, UnicodeError) as exc:
        raise CompoundReportError("Malformed compound report snapshot.") from exc
    if fresh != snapshot:
        raise CompoundReportError("The report snapshot is stale or contains unverified values; refresh and retry.")
    data = json.loads(fresh.data_json)
    data["metadata"] = json.loads(fresh.metadata_json)
    return data
