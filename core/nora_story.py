"""Conservative, bilingual reading guide to exact-target source quotations.

This module does not translate medical free text or infer clinical properties.
The caller supplies the digest's validated source ledger; defensive checks here
also reject foreign targets, changed provider records and unbound study leaves.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any

from .genotoxicity import get_genotoxicity_evidence


SCHEMA = "nora-substance-story.v1"
_SECTIONS = {
    "uses": ("보고된 치료 용도", "Reported therapeutic uses"),
    "adverse_effects": ("부작용·경고 관련 자료", "Adverse-effect and warning records"),
    "synthesis": ("합성·제조 관련 자료", "Synthesis and manufacturing records"),
    "genotoxicity": ("조건별 유전독성 자료", "Genotoxicity by study conditions"),
}
_MISSING = {
    "uses": ("이 물질에 연결된 명시적 치료 용도 원문이 적재되지 않았습니다. 이름·작용기전만으로 적응증을 추정하지 않습니다.",
             "An explicit therapeutic-use quotation for this target is not loaded. A name or mechanism of action does not establish an indication."),
    "adverse_effects": ("이 물질에 연결된 임상 부작용·약물 경고 원문이 적재되지 않았습니다. GHS·동물 LD50·과량투여 자료로 통상 사용 시 부작용을 추정하지 않습니다.",
                        "An explicit clinical adverse-effect or drug-warning quotation for this target is not loaded. GHS hazards, animal LD50 and overdose data do not establish effects during ordinary use."),
    "synthesis": ("이 물질의 합성·제조 원문이 적재되지 않았습니다. 합성이 통상적이거나 특이하다는 결론, 불순물의 실제 생성은 확정할 수 없습니다.",
                  "A synthesis/manufacturing quotation for this target is not loaded. Whether synthesis is ordinary or unusual, and whether an impurity forms, remain undetermined."),
    "genotoxicity": ("정확한 참고 그래프에 연결된 시험 요약이 적재되지 않았습니다. 자료 미적재·규칙 일치 없음은 음성 결과가 아닙니다.",
                      "Study summaries bound to this exact reference graph are not loaded. Missing data or no rule matches are not negative findings."),
}
_SCOPE = {
    "uses": ("출처가 보고한 치료 용도입니다. 승인 적응증이나 가장 흔한·주된 용도의 순위를 확정하지 않습니다.",
             "The provider reports a therapeutic use. Approval status and the ranking or frequency of principal uses are not established."),
    "adverse_effects": ("출처에 기재된 약물 경고 정보입니다. 경고의 기재만으로 부작용 발생·빈도·인과관계를 확정하지 않습니다.",
                        "This is source-reported drug-warning information. A warning alone does not establish an adverse event, its frequency or causality."),
    "synthesis": ("출처의 제조법 설명입니다. 합성의 특이성·실행 적합성·고객 공정 사용이나 불순물의 실제 생성은 확인하지 않았습니다.",
                  "The provider describes manufacturing. Unusualness, practical suitability, customer-process use and actual impurity formation have not been established."),
    "genotoxicity": ("보고 결과는 시험 종말점·대사활성·용량·경로·시점에 한정됩니다. 결과를 합산하거나 전체 위험도·안전성 판정으로 바꾸지 않습니다.",
                      "Reported results apply to their endpoints, metabolic activation, doses, routes and times. Findings are not combined into an overall risk or safety verdict."),
}


def _bi(ko, en):
    return {"ko": ko, "en": en}


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _original_ref(source):
    refs = source.get("original_refs")
    return next((value for value in refs if isinstance(value, str) and value.startswith("originals#/")), None) if isinstance(refs, list) else None


def _provider_record_matches(record, substance):
    if (not isinstance(record, dict) or record.get("provider") != "PubChem"
            or record.get("kind") != "pubchem_annotation" or record.get("retrieval_status") != "loaded"
            or not isinstance(record.get("value"), str) or not record["value"].strip()
            or not isinstance(substance.get("target_fingerprint"), str) or not substance["target_fingerprint"]
            or record.get("target_fingerprint") != substance["target_fingerprint"]):
        return False
    try:
        payload = {key: value for key, value in record.items() if key != "record_id"}
        return record.get("record_id") == "substance-record-" + _hash(payload)[:24]
    except (ValueError, TypeError, OverflowError):
        return False


def _provider_item(section, source):
    record = source["record"]
    claim_scope = {"uses": "provider_reported_use", "adverse_effects": "provider_reported_drug_warning",
                   "synthesis": "provider_reported_manufacturing"}[section]
    partial = source.get("source_review_status") == "partial"
    qualifications = [_bi(*_SCOPE[section]), _bi(
        "제공기관 원문 인용이며 번역하지 않았습니다. 기초 원문·연구를 독립적으로 재검증하지 않았습니다.",
        "This is an untranslated provider quotation. Underlying original sources and studies have not been independently reviewed.")]
    if partial or record.get("value_truncated") or any(source.get("source_review_truncation", {}).values()):
        qualifications.append(_bi("부분 조회 또는 원문 축약이 포함되어 있습니다. 적재 범위와 원문 포인터를 함께 확인하세요.",
            "The review is partial or contains truncation; inspect retrieval scope and the original pointer."))
    return {"id": "story-item-" + _hash([section, source["id"], record["record_id"]])[:24],
        "text": _bi(*_SCOPE[section]), "quote": record["value"], "quote_language": "original_provider_text",
        "source_ids": [source["id"]], "original_ref": _original_ref(source),
        "qualifications": qualifications, "limitations": deepcopy(source.get("source_review_limitations", [])),
        "conditions": {}, "claim_scope": claim_scope,
        "field": record.get("field"), "heading": record.get("heading"),
        "source_section_path": deepcopy(record.get("source_section_path")), "requested_heading": record.get("requested_heading"),
        "underlying_references": deepcopy(record.get("underlying_references", [])),
        "value_truncated": record.get("value_truncated") is True,
        "original_value_length": record.get("original_value_length"),
        "source_review_status": source.get("source_review_status"),
        "source_review_truncation": deepcopy(source.get("source_review_truncation", {})),
        "original_source_reviewed": False, "scientific_validity_established": False}


def _study_item(source):
    study = source["record"]
    endpoint = study["endpoint"].replace("_", " ")
    result = study["reported_result"]
    conditions = {key: deepcopy(study.get(key)) for key in ("test_system", "species", "metabolic_activation",
        "route", "dose_text", "exposure_time", "study_date")}
    return {"id": "story-item-" + _hash(["genotoxicity", source["id"], study])[:24],
        "text": _bi(f"{study['assay']} · 보고 결과: {result}. 시험 조건과 보고자 한계를 함께 읽어야 합니다.",
                    f"{endpoint} · reported result: {result}. Read the conditions and reporter qualifications together."),
        "quote": study["result_summary"], "quote_language": "original_source_summary",
        "source_ids": [source["id"]], "original_ref": _original_ref(source),
        "qualifications": [_bi(*_SCOPE["genotoxicity"]), study.get("reporter_qualification")],
        "limitations": deepcopy(study.get("limitations", [])), "conditions": conditions,
        "reported_result": result, "endpoint": study["endpoint"],
        "reporter_qualification": study.get("reporter_qualification"), "source_group_id": study.get("source_group_id"),
        "underlying_references": deepcopy(study.get("source", {})), "value_truncated": False,
        "source_review_status": "curated_report_summary", "original_source_reviewed": False,
        "scientific_validity_established": False}


def _profile_item(section, source):
    profile = source["record"]
    key = "uses" if section == "uses" else "warnings"
    texts = profile[key]
    limitations = profile.get("limitations", {})
    paired_limits = [_bi(ko, en) for ko, en in zip(limitations.get("ko", []), limitations.get("en", []))]
    return {"id": "story-item-" + _hash([section, source["id"], profile])[:24],
        "text": _bi(" ".join(texts["ko"]), " ".join(texts["en"])),
        "quote": "", "quote_language": "authored_curated_bilingual_paraphrase",
        "source_ids": [source["id"]], "original_ref": _original_ref(source),
        "qualifications": [_bi("공개된 특정 미국 경구제 라벨을 사람이 작성한 한·영 참고 요약입니다. 현재 입력 제품·제형·고객 시료와 같다는 뜻이 아닙니다.",
            "This authored bilingual reference summary concerns a specific public US oral-product label. It does not identify the submitted product, dosage form or customer sample."),
            _bi(*_SCOPE[section])], "limitations": paired_limits,
        "conditions": deepcopy(profile["product_scope"]),
        "claim_scope": "curated_reference_label_use" if section == "uses" else "curated_reference_label_warning",
        "underlying_references": deepcopy(profile.get("sources", [])), "value_truncated": False,
        "source_review_status": "authored_public_label_reference", "original_source_reviewed": False,
        "scientific_validity_established": False,
        "provenance": deepcopy(profile.get("provenance", {}))}


def build_substance_story(substance, source_ledger) -> dict[str, Any]:
    """Return an offline reading guide, retaining original quotes and gaps.

    The ledger must come from ``build_nora_digest`` after source-review and
    exact-graph validation. A checksum is only an integrity check, not proof of
    provider truth, clinical validation, material identity or regulatory review.
    """
    from .substance_sources import classify_narrative_record
    from .clinical_profiles import get_clinical_profile

    substance = substance if isinstance(substance, dict) else {}
    entries = list(source_ledger.values()) if isinstance(source_ledger, dict) else source_ledger if isinstance(source_ledger, list) else []
    source_ids = substance.get("source_ids", [])
    source_ids = {value for value in source_ids if isinstance(value, str)} if isinstance(source_ids, list) else set()
    sources = [item for item in entries if isinstance(item, dict) and item.get("id") in source_ids
        and item.get("state") == "loaded" and item.get("loaded") is True and _original_ref(item)]
    sections: dict[str, dict[str, Any]] = {key: {"title": _bi(*title), "status": "not_loaded", "text": _bi(*_MISSING[key]), "items": []}
                for key, title in _SECTIONS.items()}
    structure = substance.get("structure")
    structure = structure if isinstance(structure, dict) else {}
    studies = substance.get("studies")
    studies = studies if isinstance(studies, list) else []
    expected = get_genotoxicity_evidence(structure["canonical_smiles"])["studies"] if (
        structure.get("status") == "available" and isinstance(structure.get("canonical_smiles"), str)) else []
    expected_profile = get_clinical_profile(structure["canonical_smiles"]) if (
        structure.get("status") == "available" and isinstance(structure.get("canonical_smiles"), str)) else None
    profile_used = None
    seen = set()
    for source in sources:
        record = source.get("record")
        if (structure.get("status") == "available" and source.get("source_kind") == "external_pubchem_annotation"
                and _provider_record_matches(record, substance)):
            section = classify_narrative_record(record)
            if section in {"uses", "adverse_effects", "synthesis"}:
                key = (section, record["record_id"])
                if key not in seen:
                    sections[section]["items"].append(_provider_item(section, source))
                    seen.add(key)
        elif (source.get("source_kind") == "reported_study_summary" and isinstance(record, dict)
                and record in studies and record in expected):
            key = ("genotoxicity", record["study_id"])
            if key not in seen:
                sections["genotoxicity"]["items"].append(_study_item(source))
                seen.add(key)
        elif (source.get("source_kind") == "curated_public_label_profile" and expected_profile is not None
                and record == expected_profile):
            profile_used = record
            for section in ("uses", "adverse_effects"):
                key = (section, source["id"])
                if key not in seen:
                    sections[section]["items"].insert(0, _profile_item(section, source))
                    seen.add(key)

    gaps = []
    for key, section in sections.items():
        if section["items"]:
            section.update(status="source_linked", text=_bi(*_SCOPE[key]))
        else:
            gaps.append({"kind": key + "_not_loaded", "section": key, "text": _bi(*_MISSING[key])})
    outcomes = {item["reported_result"] for item in sections["genotoxicity"]["items"]}
    if len(outcomes) > 1:
        sections["genotoxicity"]["text"] = _bi(
            "서로 다른 종말점·조건의 양성·음성 등 보고 결과가 함께 있습니다. 각 원문·S9·반복 여부를 따로 검토하며 전체 고위험·안전 판정을 내리지 않습니다.",
            "Different endpoints and conditions include differing reported outcomes. Review each quotation, S9 condition and repeat status separately; no overall high-risk or safety verdict is inferred.")
    related = substance.get("id") != "parent"
    predicted = substance.get("origin_kind") == "reaction_prediction"
    opening = (("이 성분은 실제 생성·검출이 확인되지 않은 예측 그래프입니다.",
                "This ingredient is represented by a predicted graph; actual formation and detection are not established.") if predicted else
               ("이 성분은 부모 약물과 구분되는 관련 물질 보기입니다.",
                "This ingredient is a related-substance view distinct from the parent drug.") if related else
               ("이 성분은 입력한 구조에 연결된 물질 보기입니다.",
                "This ingredient is represented by the submitted structure and its linked sources."))
    uses = (("적재된 출처의 치료 용도 원문을 아래에 제시합니다. 승인 적응증·주요 용도의 순위는 확정하지 않았습니다.",
             "Loaded sources report therapeutic use; their original wording appears below. Approval status and principal-use rankings are not established.") if sections["uses"]["items"] else
            ("명시적 치료 용도 자료가 적재되지 않아 어떤 용도로 주로 쓰이는지 확정할 수 없습니다.",
             "Explicit therapeutic-use evidence is not loaded, so its principal uses remain undetermined here."))
    inheritance = (("부모 약물의 적응증·용량이나 실제 불순물 존재를 이 항목에 옮기지 않습니다.",
                    "The parent drug's indications, dose and impurity presence are not inherited by this target.") if related else ("입력 이름은 사용자 표시명이며 고객 시료의 동일성은 확인하지 않았습니다.", "The input name is a user-supplied display label; customer-sample identity has not been verified."))
    if profile_used is not None:
        summary = profile_used["summary"]
        warnings = profile_used["warnings"]
        # Only authored, exact-reference bilingual wording enters a medical
        # lead. Dynamic provider medical text remains an original quotation.
        lead = _bi(" ".join(([opening[0]] if related else []) + [summary["ko"], warnings["ko"][0],
            "특정 미국 경구제 라벨의 참고 자료이며 현재 입력 제품·제형과 동일하다는 뜻이 아닙니다.", inheritance[0]]),
            " ".join(([opening[1]] if related else []) + [summary["en"], warnings["en"][0],
            "This reference concerns a specific US oral-product label; it does not establish the same submitted product or dosage form.", inheritance[1]]))
    else:
        lead = _bi(" ".join((opening[0], uses[0], inheritance[0])), " ".join((opening[1], uses[1], inheritance[1])))
    return {"schema": SCHEMA, "target_id": substance.get("target_id"),
        "target_fingerprint": substance.get("target_fingerprint"), "name": substance.get("name"),
        "reference_profile_name": deepcopy(profile_used.get("name")) if profile_used is not None else None,
        "lead": lead,
        "sections": sections, "gaps": gaps,
        "source_ids": list(dict.fromkeys(sid for section in sections.values() for item in section["items"] for sid in item["source_ids"])),
        "limitations": [_bi("외부 언어 모델 없이 정해진 문구와 출처 원문으로 구성했습니다. 의료 원문은 자동 번역하지 않습니다.",
            "Authored templates and source quotations are used without an external language model. Medical free text is not automatically translated."),
            _bi("자료는 적재 범위에 한정되며 안전성·위험 순위·ICH M7 분류·규제 수용을 확정하지 않습니다.",
                "This view is limited to loaded evidence; safety, risk ranking, ICH M7 classification and regulatory acceptance are not established.")],
        "external_language_model_used": False, "medical_free_text_translated": False,
        "scientific_validation_established": False}
