"""Deterministic, source-linked compression; no language model or risk verdict.

The display layer receives bilingual authored templates and unchanged quotations.
Original JSON snapshots and pointers remain available when display text is capped.
Checksums identify processing context; they do not authenticate scientific claims.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import unicodedata
from typing import Any

from .genotoxicity import get_genotoxicity_evidence
from .impurities import build_impurity_inventory
from .pharmacopoeia import build_pharmacopoeial_review
from .qsar import REFERENCE_REVIEW_VERSION, _run_expert_rule_screen, _source_quality_issues
from .structure import audit_rule_atoms, canonical_molecule_from_smiles


SCHEMA = "nora-evidence-digest.v1"
METHOD_VERSION = "deterministic-extractive-digest.v1"
MAX_SUBSTANCES = 25
MAX_STUDY_SUMMARIES = 8
MAX_EXTERNAL_FACTS = 6
MAX_POINT_CHARS = 280
_LIMITS = (
    ("정해진 틀로 적재 자료를 줄인 요약입니다. 외부 언어 모델·학습 AI를 사용하지 않습니다.", "This deterministic extractive digest uses authored templates, without an external language model or trained AI."),
    ("출처 기록 수는 독립 연구·재현·검증 횟수나 위험 점수가 아닙니다.", "Source-record counts are not counts of independent studies, replications or validation, and are not risk scores."),
    ("참고·후보·예측 구조의 연결이며 실제 생성·검출·고객 시료 동일성을 확정하지 않습니다.", "Reference, candidate and predicted graphs do not establish formation, detection or customer-sample identity."),
    ("시험 결과는 각 조건에 한정합니다. 결과를 투표하거나 안전성·ICH M7 분류·허용섭취량·임상 BE·규제 수용으로 합치지 않습니다.", "Reported findings retain their conditions; they are not voted into safety, ICH M7 classification, acceptable intake, clinical BE or regulatory acceptance."),
    ("자료 미적재·조회 실패·검색 링크는 음성 결과나 부재의 증거가 아닙니다.", "Unloaded data, lookup failures and discovery links are not negative findings or evidence of absence."),
    ("부모 약물 용량은 불순물 노출이나 물질별 허용한도로 사용하지 않습니다.", "The parent drug dose is not an impurity exposure or a substance-specific acceptable limit."),
)

# Exact authored translations of the currently curated source-summary wording.
# Unrecognized/changed wording is retained as an explicitly original quotation.
_STUDY_SUMMARIES_EN = {
    '해당 균주·조건에서 복귀돌연변이 증가가 보고되지 않았습니다.': 'No increase in reverse mutations was reported for the tested strains and conditions.',
    '−S9에서 구조적 염색체 이상 증가; +S9 결과는 용량 의존성이 없어 요약상 불명확합니다.': 'Structural chromosomal aberrations increased without S9; the summary describes the findings with S9 as unclear because they were not dose-dependent.',
    '돌연변이 빈도 증가; 작은 집락의 증가는 염색체 손상 가능성을 시사했습니다.': 'Mutation frequency increased; the increase in small colonies suggested possible chromosomal damage.',
    '골수 소핵 적혈구 증가가 보고되었습니다.': 'An increase in micronucleated bone-marrow erythrocytes was reported.',
    '시험한 반복투여 조건에서 소핵 적혈구 증가가 보고되지 않았습니다.': 'No increase in micronucleated erythrocytes was reported under the tested repeated-dose conditions.',
    '해당 시험에서 복귀돌연변이 증가는 보고되지 않았습니다.': 'No increase in reverse mutations was reported in this assay.',
    '농도 관련 Rec 반응이 보고되었습니다.': 'A concentration-related Rec response was reported.',
    'SCCS는 세포독성·평행배양 결과를 고려하여 전체적으로 음성으로 해석했습니다.': 'SCCS interpreted this assay as negative overall, considering cytotoxicity and the parallel-culture findings.',
    '신청자가 양성으로 보고한 결과이며 SCCS가 원논문으로 확인한 결과는 아닙니다.': 'The applicant reported a positive finding; SCCS did not verify it against the original publication.',
    'SCCS는 살리실산의 해당 생체 내 CA/SCE 결과를 음성으로 해석했습니다.': 'SCCS interpreted these in-vivo chromosomal-aberration/SCE findings for salicylic acid as negative.',
    '해당 균주·조건에서 돌연변이 반응은 음성으로 보고되었습니다.': 'The mutagenicity response was reported as negative for the tested strains and conditions.',
    '−S9 조건에서만 자매염색분체 교환 양성이 보고되었습니다.': 'A positive sister-chromatid-exchange finding was reported only without S9.',
    '±S9에서 염색체 이상 시험은 음성으로 보고되었습니다.': 'The chromosomal-aberration assay was reported as negative with and without S9.',
    '23 h 채취에서 양성이 보고되었으나 반복되지 않아 미확인 상태입니다.': 'A positive finding was reported at 23 h sampling, but remains unconfirmed because it was not repeated.',
    '표준 및 연장 노출 프로토콜의 염색체 이상 시험은 음성으로 보고되었습니다.': 'The chromosomal-aberration assays under standard and extended-exposure protocols were reported as negative.',
    '14주 사료·경구위관 투여 연구 모두 유의한 소핵 증가가 보고되지 않았습니다.': 'No significant increase in micronuclei was reported in either the 14-week feed or oral-gavage studies.',
}


def _bi(ko: str, en: str) -> dict[str, str]:
    return {"ko": ko, "en": en}


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()


def _snapshot(value: Any) -> tuple[Any, bool]:
    """Detach JSON without executing arbitrary repr/str or following cycles."""
    seen: set[int] = set()
    valid = True

    def visit(item, depth=0):
        nonlocal valid
        if depth > 32:
            valid = False
            return {"unavailable_original": "depth_limit"}
        if item is None or type(item) in (bool, int):
            return item
        if type(item) is float:
            if math.isfinite(item):
                return item
        elif type(item) is str and len(item) <= 2_000_000:
            try:
                item.encode("utf-8")
                return item
            except UnicodeError:
                pass
        elif type(item) in (dict, list):
            if id(item) in seen or len(item) > 10000:
                valid = False
                return {"unavailable_original": "cycle_or_item_limit"}
            seen.add(id(item))
            if type(item) is list:
                result = [visit(child, depth + 1) for child in item]
            else:
                result = {}
                for key, child in item.items():
                    if type(key) is not str:
                        valid = False
                        continue
                    result[key] = visit(child, depth + 1)
            seen.remove(id(item))
            return result
        valid = False
        return {"unavailable_original": "unsupported_or_nonfinite_value"}

    return visit(value), valid


def _profile(profile):
    # The app may hold a transient RDKit handle beside its JSON descriptors.
    return {key: value for key, value in profile.items() if key != "mol"} if type(profile) is dict else profile


def input_context_fingerprint(compound_name, assessment, inventory, *, structure_profile=None, context_label=None) -> str:
    """Stable analysis snapshot; source retrieval and UI locale are excluded."""
    snapshot, _ = _snapshot({"compound_name": compound_name, "assessment": assessment,
        "inventory": inventory, "structure_profile": _profile(structure_profile), "context_label": context_label})
    return _hash(snapshot)


def _name(value):
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold() if isinstance(value, str) else ""


def _fresh_parent(assessment):
    if not isinstance(assessment, dict):
        return None
    stored = assessment.get("structure_audit")
    if (not isinstance(stored, dict) or not isinstance(stored.get("input_smiles"), str)
            or len(stored["input_smiles"]) > 20000 or audit_rule_atoms(assessment).get("status") != "passed"):
        return None
    _, audit = canonical_molecule_from_smiles(stored.get("input_smiles"))
    if audit.get("status") != "passed" or audit.get("canonical_smiles") != assessment.get("canonical_smiles"):
        return None
    alerts, rules = _run_expert_rule_screen(audit["canonical_smiles"])
    if rules != assessment.get("screening_inventory") or alerts != assessment.get("expert_alerts"):
        return None
    return audit


def _row_shape(row):
    identities = {"official_reference": {"reference_name_linked", "unresolved_source_item"},
        "official_identity_candidate": {"source_linked_candidate"},
        "legacy_local_reference": {"legacy_unverified", "identity_conflict"},
        "reaction_prediction": {"predicted_graph"}, "unclassified_reference": {"unclassified"}}
    return bool(isinstance(row, dict)
        and all(isinstance(row.get(key), str) for key in ("row_id", "name", "name_ko", "origin_kind", "identity_status", "record_kind"))
        and row["identity_status"] in identities.get(row["origin_kind"], set())
        and isinstance(row.get("structure"), dict) and isinstance(row.get("genotoxicity"), dict)
        and isinstance(row.get("source_assertions"), list)
        and all(isinstance(item, dict) for item in row["source_assertions"])
        and row.get("formation_status") == "not_established" and row.get("customer_sample_status") == "not_assessed"
        and row.get("impurity_exposure") is None)


def _qualified_model_review(assessment):
    """Replay only the saved packet, without Java/HTTP or an assay conclusion."""
    raw = assessment.get("statistical_model")
    if not isinstance(raw, dict) or raw.get("run_status") in (None, "not_performed"):
        return None
    from .qsar import attach_statistical_result

    try:
        verified = attach_statistical_result(deepcopy(assessment), deepcopy(raw))["statistical_model"]
    except Exception:
        verified = {"run_status": "failed", "error_code": "model_review_unavailable"}
    completed = verified.get("run_status") == "completed" and verified.get("graph_processing_verification") is True
    applicability = verified.get("applicability") if isinstance(verified.get("applicability"), dict) else {}
    usable = bool(completed and applicability.get("status") == "in_domain"
                  and verified.get("prediction") in {"positive", "negative", "equivocal"})
    comparison = ("run_status", "prediction", "reported_prediction", "reported_prediction_category",
                  "applicability", "model_version", "graph_processing_verification")
    return {
        "schema": "nora-qualified-model-review.v1", "source_kind": "local_qsar_model",
        "verification_status": "bound_report" if completed else "withheld",
        "model_id": verified.get("model_id"), "model_version": verified.get("model_version"),
        "endpoint": verified.get("endpoint"), "method_kind": verified.get("method_kind"),
        "run_status": verified.get("run_status"), "error_code": verified.get("error_code"),
        "reported_prediction": verified.get("reported_prediction") if completed else None,
        "usable_prediction": verified.get("prediction") if usable else None,
        "applicability": deepcopy(applicability) if completed else {},
        "stored_summary_recomputed": completed and any(raw.get(k) != verified.get(k) for k in comparison),
        "is_assay_evidence": False, "is_original_study": False,
        "customer_sample_observation_established": False,
        "overall_genotoxicity_conclusion": None, "ich_m7_class": None, "acceptable_intake": None,
        "model_executed_by_digest": False,
        "original_ref": "originals#/assessment/statistical_model",
        "verified_snapshot": deepcopy(verified) if completed else None,
    }


def build_nora_digest(compound_name, assessment, inventory, *, structure_profile=None,
                      context_label=None, source_reviews=None) -> dict[str, Any]:
    """Compress only validated context/leaf records, retaining every original.

    No operation in this function performs network I/O. Source reviews must pass
    the source module's pure target/CID/graph validator before contributing facts.
    """
    from .substance_sources import make_source_targets, validate_inventory_context, validate_source_review
    from .clinical_profiles import get_clinical_profile
    from .nora_story import build_substance_story

    originals, json_ok = _snapshot({"assessment": assessment, "inventory": inventory,
        "structure_profile": _profile(structure_profile)})
    review_snapshot, reviews_json_ok = _snapshot([] if source_reviews is None else source_reviews)
    originals["source_reviews"] = review_snapshot
    originals["curated_clinical_profiles"] = {}
    label, label_ok = _snapshot({"compound_name": compound_name, "context_label": context_label})
    assessment = originals["assessment"] if isinstance(originals["assessment"], dict) else {}
    inventory = originals["inventory"] if isinstance(originals["inventory"], dict) else {}
    source_reviews = originals["source_reviews"]
    name = compound_name if isinstance(compound_name, str) and label_ok else ""
    report: dict[str, Any] = {
        "schema": SCHEMA, "context": {"compound_name": name, "label": label["context_label"], "status": "unavailable",
            "name_role": "user_supplied_display_label", "material_identity_verified": False},
        "method": {"id": METHOD_VERSION, "name": _bi("출처 연결 규칙형 압축", "Source-linked deterministic compression"),
            "external_language_model_used": False, "trained_model_used": False, "automatic_external_lookup": False,
            "scientific_validation_established": False},
        "summary_points": [], "substances": [], "sources": [], "review_queue": [],
        "counts": {"substances_total": 0, "substances_displayed": 0, "study_records": 0,
            "study_record_occurrences": 0, "study_source_groups": 0, "external_records": 0,
            "metadata_occurrences": 0, "discovery_links": 0, "rejected_source_reviews": 0},
        "compression": {"substances_omitted": 0, "study_summaries_omitted": 0,
            "external_fact_summaries_omitted": 0, "text_fields_truncated": 0, "omitted_ranges": [],
            "originals_preserved": json_ok and label_ok and reviews_json_ok,
            "policy": _bi("표시만 줄이며 원문·조건·출처 포인터를 보존합니다.", "Only display summaries are capped; originals, conditions and source pointers are retained.")},
        "limitations": [_bi(*pair) for pair in _LIMITS], "originals": originals,
        "input_context_fingerprint": input_context_fingerprint(name, originals["assessment"], originals["inventory"],
            structure_profile=originals["structure_profile"], context_label=label["context_label"]),
    }
    report["context"]["fingerprint"] = report["input_context_fingerprint"]
    ledger: dict[str, dict[str, Any]] = {}

    def source(kind, record, ref, *, state="loaded", identity=None):
        identifier = "src-" + _hash([kind, identity if identity is not None else record])[:24]
        if identifier not in ledger:
            provider_source = record.get("source", {}) if isinstance(record.get("source"), dict) else {}
            ledger[identifier] = {"id": identifier, "source_kind": kind, "state": state, "loaded": state == "loaded",
                "title": record.get("title") or provider_source.get("title") or record.get("study_id") or kind,
                "label": record.get("title") or record.get("study_id") or kind,
                "url": record.get("source_url") or record.get("url") or provider_source.get("url"),
                "access_kind": record.get("access_kind") or provider_source.get("access_kind") or "local_processing_record",
                "source_checked_on": record.get("source_checked_on") or record.get("fetched_at_utc"),
                "original_refs": [], "record": deepcopy(record)}
        if ref not in ledger[identifier]["original_refs"]:
            ledger[identifier]["original_refs"].append(ref)
        return identifier

    processing_source = source("local_digest_processing", {"title": "Deterministic context and gap checks",
        "method_version": METHOD_VERSION, "input_context_fingerprint": report["input_context_fingerprint"]},
        "input_context_fingerprint")

    def fact(kind, ko, en, source_ids, ref, **fields):
        texts = {"ko": ko, "en": en}
        truncated = {"ko": False, "en": False}
        for locale, text in texts.items():
            if len(text) > MAX_POINT_CHARS:
                texts[locale] = text[:MAX_POINT_CHARS - 1] + "…"
                truncated[locale] = True
                report["compression"]["text_fields_truncated"] += 1
        notice = _bi("표시 문장을 줄였습니다. 원문·조건·한계를 함께 확인하세요.",
            "Display text was shortened; read the original, conditions and limitations together.") if any(truncated.values()) else None
        qualifications = list(fields.pop("qualifications", []))
        if notice:
            qualifications.append(notice)
        return {"id": "fact-" + _hash([kind, ko, en, source_ids, ref])[:24], "kind": kind,
            "text": texts, "source_ids": list(source_ids or [processing_source]), "original_ref": ref,
            "qualifications": qualifications, "limitations": [], "text_truncated": truncated,
            "truncation_notice": notice, **fields}

    def review(kind, ko, en, ids=None, ref=None, **fields):
        item = fact(kind, ko, en, ids or [], ref, **fields)
        report["review_queue"].append(item)
        return item

    parent = _fresh_parent(assessment) if json_ok and label_ok else None
    if not parent:
        review("current_assessment_unavailable", "현재 구조·규칙 기록을 확인하지 못했습니다. 다시 분석해야 합니다.",
               "The current structure/rule snapshot is unconfirmed; reassessment is required.", ref="originals#/assessment")
        report["context"]["status"] = "invalid" if not json_ok or not label_ok else "unavailable"
        raw_model = assessment.get("statistical_model")
        if isinstance(raw_model, dict) and raw_model.get("run_status") not in (None, "not_performed"):
            review("local_qsar_parent_context_unconfirmed", "부모 구조·규칙 연결이 미확인이라 저장된 계산모델 보고도 해석하지 않습니다. 원본은 보존합니다.",
                   "The saved model report is not interpreted because the parent graph/rule context is unconfirmed. Originals are retained.",
                   ref="originals#/assessment/statistical_model")
        report["fingerprint"] = _hash(report)
        return report

    report["context"].update(status="bound", canonical_smiles=parent["canonical_smiles"],
        graph_fingerprint=parent["graph_fingerprint"], input_sha256=parent["input_sha256"])
    parent_source = source("local_structure_processing", {"title": "RDKit submitted-graph processing", **parent}, "originals#/assessment/structure_audit")
    rule_source = source("local_rule_screen", {"title": "Current limited SMARTS screen",
        "inventory": assessment["screening_inventory"], "expert_alerts": assessment["expert_alerts"],
        "limitations": assessment.get("limitations", [])}, "originals#/assessment")
    rules = assessment["screening_inventory"]
    executed = rules.get("executed_rule_count", 0)
    matched = len(assessment["expert_alerts"])
    report["summary_points"].append(fact("limited_rule_screen",
        f"실행 규칙 {executed}개 · 일치 {matched}개. 변이원성·안전성은 미확정입니다.",
        f"{matched} rule matches among {executed} executed rules; mutagenicity and safety remain undetermined.",
        [rule_source], "originals#/assessment/screening_inventory", limitations=deepcopy(assessment.get("limitations", []))))
    formula, weight = parent["summary"]["formula"], parent["summary"]["molecular_weight"]
    parent_fact = fact("computed_structure_descriptor", f"입력 그래프 계산값: {formula}, 분자량 {weight:.3f} g/mol.",
        f"Calculated from the submitted graph: {formula}, molecular weight {weight:.3f} g/mol.", [parent_source],
        "originals#/assessment/structure_audit", qualifications=["RDKit graph calculation; not an experimentally measured material property."])
    model_review = _qualified_model_review(assessment)
    if model_review is not None:
        originals["local_qsar_review"] = deepcopy(model_review)
        bound_model = model_review["verification_status"] == "bound_report"
        verified_model = model_review["verified_snapshot"] or {}
        model_provenance = verified_model.get("provenance") or {}
        model_ref = "originals#/local_qsar_review"
        sid = source("local_qsar_model", {
            "title": _bi("로컬 QSAR 계산모델 보고 · 시험 관찰 아님", "Local QSAR model report · not an assay observation"),
            "access_kind": "saved_local_model_packet_review", "verification_status": model_review["verification_status"],
            "model_id": model_review["model_id"], "model_version": model_review["model_version"],
            "endpoint": model_review["endpoint"], "run_status": model_review["run_status"],
            "source_url": model_provenance.get("qmrf_url"),
            "is_assay_evidence": False, "is_original_study": False, "model_executed_by_digest": False,
        }, model_ref, state="model_reported" if bound_model else "model_withheld")
        model_review["source_ids"] = [sid]
        report["model_reviews"] = [model_review]
        report["method"]["local_model_reports_reviewed"] = 1
        report["method"]["model_executed_by_digest"] = False
        if bound_model:
            model_review["display_point"] = fact("local_qsar_model_report",
                "저장된 QSAR 모델 보고를 같은 입력 구조·현재 어댑터와 연결해 확인했습니다. 모델 예측이며 시험 관찰이나 최종 유전독성 결론이 아닙니다.",
                "A saved QSAR report was checked against the same input graph and current adapter. It is a model prediction, not an assay observation or overall genotoxicity conclusion.",
                [sid], model_ref, is_assay_evidence=False, is_original_study=False)
            review("local_qsar_expert_review", "모델 보고는 실제 시험 근거와 별도로 검토해야 합니다. 적용영역·상보성·원시험 및 니트로사민별 적합성은 추가 전문가 확인이 필요합니다.",
                   "Review the model report separately from assay evidence. Applicability, complementarity, original studies and nitrosamine-specific suitability require expert assessment.",
                   [sid], model_ref, is_assay_evidence=False)
            if model_review["usable_prediction"] is None:
                review("local_qsar_prediction_withheld", "적용범위 지원 또는 해석 가능한 모델 신호가 확인되지 않아 예측 해석을 보류했습니다. 음성 결과가 아닙니다.",
                       "Prediction interpretation is withheld because domain support or an interpretable model signal is unconfirmed. This is not a negative finding.", [sid], model_ref)
            if matched and model_review["usable_prediction"] == "negative":
                review("local_qsar_rule_match_with_model_negative", "구조 규칙의 모티프 일치와 모델의 음성 예측이 함께 있습니다. 규칙 일치는 양성 시험을 뜻하지 않고 모델 예측은 규칙 신호를 취소하지 않습니다. 방법별 범위를 전문가가 검토해야 합니다.",
                       "A structural-rule motif match and a model-negative prediction are both present. A match is not a positive assay, and the prediction does not cancel the rule signal. Expert review of each method's scope is required.",
                       [rule_source, sid], model_ref, is_assay_evidence=False)
            if model_review["stored_summary_recomputed"]:
                review("local_qsar_summary_replayed", "저장된 요약 필드 대신 현재 어댑터로 재검증한 원본 엔진 패킷의 보고값을 사용합니다. 저장 원본은 그대로 보존합니다.",
                       "Reported values come from replaying the saved engine packet through the current adapter, rather than trusting stored summary fields. The saved original is unchanged.", [sid], model_ref)
        else:
            review("local_qsar_model_withheld", "모델의 입력·버전·원본 엔진 패킷 연결을 확인하지 못해 보고값 해석을 보류했습니다. 원본은 감사용으로 보존하며 시험 결과로 사용하지 않습니다.",
                   "Model input, version or saved engine-packet binding could not be confirmed; the report is withheld. Originals remain for audit and are not used as assay results.", [sid], model_ref)
    # Rebuild exclusion metadata from the current graph and quarantine policy.
    # Rejected assay/class assertions remain only in the immutable assessment;
    # neither a stale snapshot nor extra supplied fields can promote them here.
    quality_issues = _source_quality_issues(parent["canonical_smiles"])
    if assessment.get("source_quality_issues", []) != quality_issues:
        review("source_quality_snapshot_unconfirmed", "저장된 출처 격리 기록이 현재 정책과 달라 현재 그래프의 격리 메타데이터만 사용했습니다.",
               "The stored source-quality snapshot differs from the current policy; only current graph-linked exclusion metadata is used.",
               ref="originals#/assessment")
    if quality_issues:
        originals["source_quality_review"] = {"review_version": REFERENCE_REVIEW_VERSION,
            "canonical_smiles": parent["canonical_smiles"], "graph_fingerprint": parent["graph_fingerprint"],
            "issues": deepcopy(quality_issues)}
        for index, issue in enumerate(quality_issues):
            ref = f"originals#/source_quality_review/issues/{index}"
            sid = source("quarantined_source_metadata", {
                "title": "Quarantined local source/identity record: " + issue["record_id"],
                "access_kind": "local_source_quality_review_metadata", "source_checked_on": issue["reviewed_on"],
                "review_version": REFERENCE_REVIEW_VERSION, **deepcopy(issue)}, ref, state="quarantined")
            review("quarantined_source_record",
                f"격리된 출처·동일성 기록: {issue['record_id']} (기록명: {issue['recorded_name']}). 시험 근거·독성 판정·ICH M7 분류에서 제외했습니다.",
                f"Quarantined source/identity record: {issue['record_id']} (recorded label: {issue['recorded_name']}). Excluded from assay evidence, toxicity conclusions and ICH M7 classification.",
                [sid], ref, quarantine_metadata=deepcopy(issue),
                qualifications=[_bi("격리 검토 메타데이터만 보존합니다. 원래 시험 결과나 음성 결과로 해석하지 않습니다.",
                                     "Only exclusion-review metadata is retained here; it is not an assay outcome or a negative finding.")])
    if assessment.get("historical_evidence") and not quality_issues:
        sid = source("legacy_local_dossier", {"title": "Unverified local dossier", "records": assessment["historical_evidence"]},
                     "originals#/assessment/historical_evidence", state="local_unverified")
        review("local_dossier_unverified", "로컬 독성 기록은 원문·동일성 검토가 필요합니다.",
               "Local toxicology dossier leads require source and identity review.", [sid], "originals#/assessment/historical_evidence")

    inventory_ok = validate_inventory_context(assessment, inventory)
    fresh_report = build_pharmacopoeial_review(name, parent["canonical_smiles"],
        dosage_form=(inventory.get("parent_context", {}).get("input", {}) or {}).get("dosage_form")) if inventory_ok else None
    fresh_rows = {row["row_id"]: row for row in build_impurity_inventory(fresh_report)["rows"]} if fresh_report else {}
    if fresh_report is None:
        inventory_ok = False
    if inventory_ok and fresh_report is not None:
        submitted = inventory["parent_context"]["input"]
        inventory_ok = bool(_name(submitted.get("compound_name")) == _name(name)
            and inventory["parent_context"].get("parent_binding") == fresh_report["parent_binding"]
            and type(inventory.get("official_sources_bound")) is bool
            and inventory["official_sources_bound"] == bool(fresh_report["records"])
            and inventory.get("parent_dose_is_impurity_exposure") is False
            and inventory.get("customer_sample_status") == "not_assessed"
            and inventory.get("completeness") == "not_established")
    report["context"]["inventory_status"] = "bound" if inventory_ok else "withheld"
    if not inventory_ok:
        review("inventory_context_unbound", "불순물 목록의 부모 구조·이름·출처 연결을 확인하지 못해 관련 항목을 보류했습니다.",
               "Related rows are withheld because the inventory parent/name/source context is unconfirmed.", ref="originals#/inventory")

    targets = make_source_targets(name, assessment, inventory if inventory_ok else None)
    rows = inventory.get("rows", []) if inventory_ok else []
    by_row = {row["row_id"]: (index, row) for index, row in enumerate(rows)}
    report["counts"]["substances_total"] = len(targets)
    report["compression"]["substances_omitted"] = max(0, len(targets) - MAX_SUBSTANCES)
    if len(targets) > MAX_SUBSTANCES:
        report["compression"]["omitted_ranges"].append({"input_ref": "originals#/inventory/rows", "start": MAX_SUBSTANCES - 1, "count": len(targets) - MAX_SUBSTANCES})
    reviews = source_reviews if reviews_json_ok and isinstance(source_reviews, list) else []
    if not reviews_json_ok or not isinstance(source_reviews, list):
        review("source_reviews_malformed", "외부 조회 기록 형식이 올바르지 않아 보류했습니다.", "Malformed source-review input was withheld.", ref="originals#/source_reviews")
    accepted: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    target_map = {target["target_id"]: target for target in targets}
    for index, envelope in enumerate(reviews):
        target_id = envelope.get("target", {}).get("target_id") if isinstance(envelope, dict) and isinstance(envelope.get("target"), dict) else None
        target = target_map.get(target_id) if isinstance(target_id, str) else None
        if not isinstance(envelope, dict) or not isinstance(target_id, str) or not target or not validate_source_review(envelope, target):
            report["counts"]["rejected_source_reviews"] += 1
            review("source_review_unbound", "대상·구조가 맞지 않거나 무결성이 미확인인 외부 기록은 요약에서 제외했습니다.",
                   "A foreign, stale or unconfirmed source-review envelope was excluded from factual summaries.", ref=f"originals#/source_reviews/{index}")
        else:
            accepted.setdefault(target_id, []).append((index, envelope))

    study_ids, study_groups = set(), set()
    for target_index, target in enumerate(targets):
        target_id = target["target_id"]
        row_index, row = by_row.get(target_id, (None, None))
        ref = f"originals#/inventory/rows/{row_index}" if row is not None else "originals#/assessment"
        substance = {"id": target_id, "target_id": target_id, "row_id": target.get("row_id"),
            "target_fingerprint": target["target_fingerprint"], "name": target["name"],
            "name_ko": row.get("name_ko", target["name"]) if row else target["name"],
            "origin_kind": target["kind"], "identity_status": target["identity_status"],
            "structure": {"status": "available" if target["queryable"] else "unavailable",
                "canonical_smiles": target["canonical_smiles"], "graph_fingerprint": target["graph_fingerprint"]},
            "summary_points": [parent_fact] if row is None else [], "studies": [], "external_facts": [],
            "source_ids": [parent_source, rule_source] if row is None else [], "gaps": [], "original_ref": ref,
            "formation_status": "not_established", "customer_sample_status": "not_assessed", "impurity_exposure": None}
        row_ok = row is None or _row_shape(row)
        if row_ok and row is not None and row.get("origin_kind") in {"official_reference", "official_identity_candidate"}:
            row_ok = row == fresh_rows.get(target_id)
        if not row_ok:
            substance["identity_status"] = "unconfirmed_snapshot"
            substance["structure"].update(status="withheld", canonical_smiles=None, graph_fingerprint=None)
            substance["gaps"].append(review("source_row_unconfirmed", "항목의 출처 내용·형식을 확인하지 못해 보류했습니다.",
                "The row's source content or format could not be confirmed and was withheld.", ref=ref))
        elif row is None:
            # Parent evidence follows the current exact graph, never its label
            # or historical dossier. Preserve this freshly loaded reference
            # dataset beside the submitted originals so every pointer resolves.
            expected = get_genotoxicity_evidence(target["canonical_smiles"])
            originals["parent_genotoxicity"] = deepcopy(expected)
            substance["studies"] = deepcopy(expected["studies"])
            for index, study in enumerate(expected["studies"]):
                study_ref = f"originals#/parent_genotoxicity/studies/{index}"
                sid = source("reported_study_summary", study, study_ref,
                    identity=[expected["dataset_fingerprint"], study["study_id"]])
                substance["source_ids"].append(sid)
                study_ids.add(sid)
                study_groups.add(study["source_group_id"])
                report["counts"]["study_record_occurrences"] += 1
                if index < MAX_STUDY_SUMMARIES:
                    substance["summary_points"].append(fact("reported_study",
                        f"{study['assay']} · 보고 결과 {study['reported_result']}: {study['result_summary']}",
                        f"{study['endpoint'].replace('_', ' ')} · reported {study['reported_result']}: " + _STUDY_SUMMARIES_EN.get(study['result_summary'], 'Original source summary: ' + study['result_summary']),
                        [sid], study_ref,
                        conditions={key: deepcopy(study.get(key)) for key in ("test_system", "species", "metabolic_activation", "route", "dose_text", "exposure_time", "study_date")},
                        qualifications=[study.get("reporter_qualification")], limitations=deepcopy(study["limitations"]),
                        reported_result=study["reported_result"], endpoint=study["endpoint"], source_group_id=study["source_group_id"],
                        quoted_summary=study["result_summary"], reporter_qualification=study.get("reporter_qualification")))
                else:
                    report["compression"]["study_summaries_omitted"] += 1
            if len({study["reported_result"] for study in expected["studies"]}) > 1:
                substance["gaps"].append(review("different_reported_results", "서로 다른 결과·조건을 개별 기록별로 비교해야 합니다.",
                    "Different reported endpoints/results require record-level comparison; no overall verdict is inferred.", substance["source_ids"], "originals#/parent_genotoxicity"))
            if not substance["studies"]:
                substance["gaps"].append(review("studies_not_loaded", "검증된 연결의 시험 요약 미적재 · 음성 결과가 아닙니다.",
                    "Bound study summaries are not loaded; this is not a negative finding.", ref="originals#/parent_genotoxicity"))
        elif row is not None:
            for index, assertion in enumerate(row.get("source_assertions", [])):
                state = "loaded" if row.get("origin_kind") in {"official_reference", "official_identity_candidate"} else "local_unverified"
                sid = source(row["origin_kind"], assertion, ref + f"/source_assertions/{index}", state=state)
                substance["source_ids"].append(sid)
                report["counts"]["metadata_occurrences"] += 1
            if row.get("origin_kind") not in {"official_reference", "official_identity_candidate"}:
                substance["gaps"].append(review("unverified_origin", "로컬 참고·반응 가설이며 실제 생성·검출은 미확인입니다.",
                    "This local reference or reaction hypothesis does not establish formation or detection.", substance["source_ids"], ref))
            row_screen = row.get("rule_assessment")
            if target["queryable"] and isinstance(row_screen, dict):
                current_alerts, current_rules = _run_expert_rule_screen(target["canonical_smiles"])
                if (audit_rule_atoms(row_screen).get("status") == "passed"
                        and row_screen.get("expert_alerts") == current_alerts and row_screen.get("screening_inventory") == current_rules):
                    sid = source("local_related_rule_screen", row_screen, ref + "/rule_assessment")
                    substance["source_ids"].append(sid)
                    substance["summary_points"].append(fact("limited_rule_screen",
                        f"참고 그래프 규칙 일치 {len(current_alerts)}개 · 시험 결과가 아닙니다.",
                        f"{len(current_alerts)} limited-rule matches on this reference graph; not an experimental result.",
                        [sid], ref + "/rule_assessment", limitations=deepcopy(row_screen.get("limitations", []))))
                else:
                    substance["gaps"].append(review("rule_snapshot_unconfirmed", "관련 구조의 규칙 기록이 현재 구현과 달라 보류했습니다.",
                        "The related-graph rule snapshot differs from the current implementation and was withheld.", ref=ref + "/rule_assessment"))
            evidence = row.get("genotoxicity")
            expected = get_genotoxicity_evidence(target["canonical_smiles"]) if target["queryable"] else None
            if expected is not None and evidence == expected:
                substance["studies"] = deepcopy(expected["studies"])
                for index, study in enumerate(expected["studies"]):
                    sid = source("reported_study_summary", study, ref + f"/genotoxicity/studies/{index}", identity=[expected["dataset_fingerprint"], study["study_id"]])
                    substance["source_ids"].append(sid)
                    study_ids.add(sid)
                    study_groups.add(study["source_group_id"])
                    report["counts"]["study_record_occurrences"] += 1
                    if index < MAX_STUDY_SUMMARIES:
                        substance["summary_points"].append(fact("reported_study", f"{study['assay']} · 보고 결과 {study['reported_result']}: {study['result_summary']}",
                            f"{study['endpoint'].replace('_', ' ')} · reported {study['reported_result']}: " + _STUDY_SUMMARIES_EN.get(study['result_summary'], 'Original source summary: ' + study['result_summary']), [sid], ref + f"/genotoxicity/studies/{index}",
                            conditions={key: deepcopy(study.get(key)) for key in ("test_system", "species", "metabolic_activation", "route", "dose_text", "exposure_time", "study_date")},
                            qualifications=[study.get("reporter_qualification")], limitations=deepcopy(study["limitations"]),
                            reported_result=study["reported_result"], endpoint=study["endpoint"], source_group_id=study["source_group_id"],
                            quoted_summary=study["result_summary"], reporter_qualification=study.get("reporter_qualification")))
                    else:
                        report["compression"]["study_summaries_omitted"] += 1
                outcomes = sorted({study["reported_result"] for study in expected["studies"]})
                if len(outcomes) > 1:
                    substance["gaps"].append(review("different_reported_results", "서로 다른 결과·조건을 개별 기록별로 비교해야 합니다.",
                        "Different reported endpoints/results require record-level comparison; no overall verdict is inferred.", substance["source_ids"], ref))
            elif evidence and target["queryable"]:
                substance["gaps"].append(review("study_snapshot_unconfirmed", "시험 기록이 현재의 정확한 참고 그래프 자료와 달라 보류했습니다.",
                    "Study contents differ from the current exact-graph reference dataset and were withheld.", ref=ref + "/genotoxicity"))
            if not substance["studies"]:
                substance["gaps"].append(review("studies_not_loaded", "검증된 연결의 시험 요약 미적재 · 음성 결과가 아닙니다.",
                    "Bound study summaries are not loaded; this is not a negative finding.", ref=ref))

        for review_index, envelope in accepted.get(target_id, []):
            if not row_ok:
                continue
            review_ref = f"originals#/source_reviews/{review_index}"
            for link_index, link in enumerate(envelope.get("discovery_links", [])):
                link = link if isinstance(link, dict) else {"title": "Discovery link", "url": link}
                sid = source("discovery_link", link, review_ref + f"/discovery_links/{link_index}", state="discovery_link")
                substance["source_ids"].append(sid)
                report["counts"]["discovery_links"] += 1
            records = envelope.get("records", [])
            categories = [[index for index, record in enumerate(records) if record.get("kind") == category]
                          for category in ("pubchem_annotation", "computed_property")]
            balanced = [index for offset in range(max((len(group) for group in categories), default=0))
                        for group in categories if offset < len(group) for index in [group[offset]]]
            chosen = set(balanced[:max(0, MAX_EXTERNAL_FACTS - len(substance["external_facts"]))])
            for record_index, record in enumerate(records):
                sid = source("external_" + record["kind"], record, review_ref + f"/records/{record_index}")
                ledger[sid].update(source_review_status=envelope.get("status"),
                    source_review_truncation=deepcopy(envelope.get("truncation", {})),
                    source_review_limitations=deepcopy(envelope.get("limitations", [])))
                substance["source_ids"].append(sid)
                report["counts"]["external_records"] += 1
                if record_index in chosen:
                    value = json.dumps(record["value"], ensure_ascii=False) if not isinstance(record["value"], str) else record["value"]
                    substance["external_facts"].append(fact("provider_record", f"{record['provider']} {record['field']}: {value}",
                        f"{record['provider']} {record['field']}: {value}", [sid], review_ref + f"/records/{record_index}",
                        qualifications=[record.get("scope"), "Provider summary/computation; underlying sources not independently reviewed."],
                        limitations=deepcopy(envelope.get("limitations", [])), field=record["field"], value=deepcopy(record["value"]), units=record.get("units")))
                else:
                    report["compression"]["external_fact_summaries_omitted"] += 1
            if not records:
                substance["gaps"].append(review("external_records_not_loaded", "외부 기록 미적재 · 검색 링크나 조회 실패는 음성 결과가 아닙니다.",
                    "External records are not loaded; discovery links or lookup failures are not negative findings.", ref=review_ref))
        if row_ok and target["queryable"]:
            profile = get_clinical_profile(target["canonical_smiles"])
            if profile is not None:
                originals["curated_clinical_profiles"][target_id] = deepcopy(profile)
                # JSON Pointer escaping retains arbitrary target row IDs.
                profile_key = target_id.replace("~", "~0").replace("/", "~1")
                sid = source("curated_public_label_profile", profile,
                    "originals#/curated_clinical_profiles/" + profile_key)
                profile_sources = profile.get("sources", [])
                if profile_sources:
                    ledger[sid].update(url=profile_sources[0].get("url"),
                        access_kind="authored_curated_public_label_summary",
                        source_checked_on=profile_sources[0].get("checked_at_utc"))
                substance["source_ids"].append(sid)
        substance["source_ids"] = list(dict.fromkeys(substance["source_ids"]))
        substance["narrative"] = build_substance_story(substance, ledger)
        if target_index < MAX_SUBSTANCES:
            report["substances"].append(substance)
        else:
            report["compression"]["study_summaries_omitted"] += sum(
                point["kind"] == "reported_study" for point in substance["summary_points"])
            report["compression"]["external_fact_summaries_omitted"] += len(substance["external_facts"])
            review("substance_display_omitted", "물질 표시 한도로 이 항목을 접었습니다. 원문·조건과 출처 기록은 보존했습니다.",
                "This substance view was omitted by the display cap; originals, conditions and source records remain available.",
                substance["source_ids"], ref)

    report["sources"] = list(ledger.values())
    report["narrative"] = deepcopy(next((item["narrative"] for item in report["substances"] if item["id"] == "parent"), None))
    report["counts"].update(substances_displayed=len(report["substances"]), study_records=len(study_ids), study_source_groups=len(study_groups))
    report["summary_points"].append(fact("loaded_record_scope", f"물질 보기 {len(report['substances'])}개 · 출처 시험 기록 {len(study_ids)}개. 독립 검증 횟수가 아닙니다.",
        f"{len(report['substances'])} substance views and {len(study_ids)} loaded study records; these are not independent replications.",
        sorted(study_ids), "originals#/inventory"))
    report["fingerprint"] = _hash(report)
    return report
