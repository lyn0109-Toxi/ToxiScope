"""Small authored, bilingual summaries of particular public US product labels.

These offline reference profiles are not provider API responses, a complete
clinical review, approval determinations, or verified customer product data.
They describe only the cited product's label at the recorded check time. Uses
and warnings do not establish synthesis history or genotoxicity outcomes.

``get_clinical_profile`` accepts only a strictly parsed, exact full graph. It
does not select a parent fragment, neutralize, discard isotopes/stereochemistry,
or transfer an active ingredient's profile to a related impurity. Returned
records are detached JSON-safe copies suitable for retaining in provenance.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .structure import canonical_molecule_from_smiles


SCHEMA = "clinical-public-label-profile.v1"
DATASET_VERSION = "curated-public-label-profiles.2026-12-07.v1"
SOURCE_CHECKED_AT_UTC = "2026-12-07T06:52:27Z"

_IDENTITY_SCOPE = {
    "method": "exact_full_graph",
    "canonicalization": "strict_isomeric_smiles",
    "fragment_policy": "preserve_all; no parent_fragment_selection",
    "charge_policy": "preserve; no neutralization",
    "isotope_policy": "preserve",
    "stereochemistry_policy": "preserve; no configuration_inference",
    "related_structure_inheritance": False,
    "material_identity_verified": False,
}
_PROVENANCE = {
    "method": "authored_curated_public_label_summary",
    "content_kind": "bilingual_paraphrase",
    "source_type": "public_US_product_label",
    "raw_provider_response": False,
    "original_clinical_studies_reviewed": False,
    "independent_validation_performed": False,
    "customer_product_verified": False,
    "approval_status": "not_assessed",
    "clinical_validation_established": False,
    "completeness": "not_established",
    "live_retrieval_performed": False,
}
_LIMITATIONS = {
    "ko": [
        "특정 미국 제품의 공개 라벨을 사람이 요약한 오프라인 참고정보입니다. "
        "전체 적응증·경고 목록이나 현재 고객 제품의 허가·효능·안전성 확인을 뜻하지 않습니다.",
        "발생률 자료가 아니며, 합성 경로·불순물 존재·유전독성·전체 안전성은 이 요약에서 평가하지 않았습니다.",
    ],
    "en": [
        "An authored offline reference to one US product label; the complete indications, warnings, "
        "current labeling and customer product authorization, efficacy or safety are not established here.",
        "This is not incidence data. Synthesis, impurity presence, genotoxicity and overall safety are not assessed.",
    ],
}


def _profile(profile_id: str, smiles: str, name: dict[str, str], *,
             summary: dict[str, str], uses: dict[str, list[str]],
             warnings: dict[str, list[str]], product_scope: dict[str, Any],
             source: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "dataset_version": DATASET_VERSION,
        "profile_id": profile_id,
        "canonical_smiles": smiles,
        "name": name,
        "summary": summary,
        "uses": uses,
        "warnings": warnings,
        "product_scope": product_scope,
        "sources": [{
            **source,
            "publisher": "US National Library of Medicine / DailyMed",
            "sections": ["Active ingredient", "Purpose", "Uses", "Warnings", "Directions"],
            "checked_at_utc": SOURCE_CHECKED_AT_UTC,
            "access_kind": "public_product_label",
            "summary_method": "authored_curated_bilingual_paraphrase",
            "verbatim_excerpt": None,
        }],
        "identity_scope": deepcopy(_IDENTITY_SCOPE),
        "provenance": deepcopy(_PROVENANCE),
        "knowledge_gaps": {"synthesis": "not_assessed", "genotoxicity": "not_assessed"},
        "limitations": deepcopy(_LIMITATIONS),
    }


_PROFILES = {
    "Cn1c(=O)c2c(ncn2C)n(C)c1=O": _profile(
        "caffeine-base-us-oral-tablet-label", "Cn1c(=O)c2c(ncn2C)n(C)c1=O",
        {"ko": "카페인", "en": "Caffeine"},
        summary={
            "ko": "이 성분은 미국 공개 제품 라벨(카페인 200 mg 경구 정제)에서 "
                  "피로·졸림 때 일시적으로 각성을 돕는 용도로 기재된 성분입니다.",
            "en": "This ingredient is listed in a public US label for caffeine 200 mg oral tablets "
                  "to help alertness during fatigue or drowsiness.",
        },
        uses={
            "ko": ["해당 제품은 가끔 사용하는 각성 보조제로 기재되어 있습니다."],
            "en": ["The referenced product is an alertness aid for occasional use."],
        },
        warnings={
            "ko": [
                "카페인을 과량 섭취하면 신경과민·짜증·불면과 때때로 빠른 심박이 "
                "생길 수 있다는 경고입니다. 다른 카페인 섭취도 제한하도록 합니다.",
                "이 제품은 수면을 대신하거나 12세 미만에게 사용하지 않도록 라벨에 기재되어 있습니다.",
            ],
            "en": [
                "Excess caffeine may cause nervousness, irritability, insomnia and sometimes a fast heartbeat; "
                "the label advises limiting other caffeine sources.",
                "This product must not replace sleep or be used in children younger than 12.",
            ],
        },
        product_scope={
            "country": "US", "route": "oral", "ingredient_form": "caffeine base",
            "form": {"ko": "경구 정제", "en": "oral tablet"},
            "strength": "200 mg per tablet",
            "population": {"ko": "성인 및 12세 이상: 해당 제품 라벨 범위",
                           "en": "Adults and ages 12 years and older: referenced product label scope"},
            "labeler": "LEADER / Cardinal Health 110, Inc.",
        },
        source={
            "source_id": "dailymed-7c4d61f7-9c6a-61ac-e053-2991aa0a9533-v6",
            "title": "DailyMed — CAFFEINE tablet",
            "url": "https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?"
                   "setid=7c4d61f7-9c6a-61ac-e053-2991aa0a9533&version=6",
            "label_updated_on": "2026-01-28", "label_version": 6,
        },
    ),
    "CC(=O)Nc1ccc(O)cc1": _profile(
        "acetaminophen-us-oral-gelcap-label", "CC(=O)Nc1ccc(O)cc1",
        {"ko": "아세트아미노펜", "en": "Acetaminophen"},
        summary={
            "ko": "이 성분은 미국 공개 제품 라벨(아세트아미노펜 500 mg 경구 겔캡)에서 "
                  "가벼운 통증의 일시적 완화와 해열 용도로 기재된 성분입니다.",
            "en": "This ingredient is listed in a public US label for acetaminophen 500 mg oral gelcaps "
                  "for temporary relief of minor pain and fever.",
        },
        uses={
            "ko": ["해당 제품 라벨은 두통·치통·근육통 등 가벼운 통증과 발열의 일시적 완화를 설명합니다."],
            "en": ["Examples on this product label include headache, toothache and muscle aches."],
        },
        warnings={
            "ko": [
                "과량 복용, 아세트아미노펜 함유 의약품의 중복 복용 또는 사용 중 매일 술 3잔 이상 음주 시 "
                "심한 간손상이 생길 수 있다는 조건부 경고가 있습니다.",
                "중증 피부반응 경고도 있으며 발생 빈도는 제시하지 않습니다. "
                "피부반응이 생기면 사용을 중단하고 즉시 진료받도록 합니다.",
            ],
            "en": [
                "Severe liver injury is warned of with excessive intake, concurrent acetaminophen-containing "
                "medicines, or three or more alcoholic drinks daily during use.",
                "A severe skin-reaction warning gives no frequency estimate; stop use and seek medical help "
                "immediately if a skin reaction occurs.",
            ],
        },
        product_scope={
            "country": "US", "route": "oral", "ingredient_form": "acetaminophen",
            "form": {"ko": "경구 겔캡(코팅 정제)", "en": "oral gelcap (coated tablet)"},
            "strength": "500 mg per gelcap",
            "population": {"ko": "성인 및 12세 이상; 12세 미만은 의사에게 문의: 해당 제품 라벨 범위",
                           "en": "Adults and ages 12 years and older; under 12, ask a doctor: referenced label scope"},
            "labeler": "Rugby Laboratories",
        },
        source={
            "source_id": "dailymed-632198fe-82d6-4353-9e73-ede6d43eba7d-v11",
            "title": "DailyMed — ACETAMINOPHEN tablet, coated",
            "url": "https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?"
                   "setid=632198fe-82d6-4353-9e73-ede6d43eba7d",
            "label_updated_on": "2026-09-11", "label_version": 11,
        },
    ),
}


def get_clinical_profile(canonical_smiles: Any) -> dict[str, Any] | None:
    """Return a detached reference profile only for an exact preserved graph.

    An equivalent atom ordering is allowed after strict canonicalization. Names,
    salts, isotopologues, altered charges, and related structures never inherit
    a profile. A missing profile means no curated entry, not no clinical use or
    no risk. This function performs no network access and no live label check.
    """
    try:
        from rdkit import rdBase
    except ImportError:
        return None
    with rdBase.BlockLogs():
        _molecule, audit = canonical_molecule_from_smiles(canonical_smiles)
    if audit["status"] != "passed":
        return None
    profile = _PROFILES.get(audit["canonical_smiles"])
    return deepcopy(profile) if profile is not None else None
