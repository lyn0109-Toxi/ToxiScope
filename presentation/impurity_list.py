"""Read-only impurity references, graph depictions and sourced assay summaries.

The list does not establish an impurity's identity, occurrence, formation,
exposure, safety or pharmacopoeial compliance. It never updates parent inputs.
"""
from __future__ import annotations

from presentation.i18n import selectbox as localized_selectbox
from collections.abc import Mapping
import base64
import hashlib
import json
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st

from presentation.impurity_graphics import assay_tiles_html, definition_list_html, impurity_cards_html
from presentation.impurity_charts import render_linkage_chart, render_study_charts
from presentation.i18n import language, t
from presentation.impurity_translations import curated_text, source_text, study_text


_SCHEMA = "impurity-evidence-inventory.v1"
_ALL = "__all_impurity_origins__"
_ORIGINS = {
    "official_reference": "공식 자료의 명칭 연결",
    "official_identity_candidate": "공식 표기 연결 후보",
    "legacy_local_reference": "기존 로컬 참고 기록",
    "reaction_prediction": "반응 규칙 예측",
    "unclassified_reference": "출처 항목 · 동일성 미확정",
}
_IDENTITIES = {
    "reference_name_linked": "참고 명칭 연결 · 동일성 미확인",
    "source_linked_candidate": "명칭·CAS 연결 후보 · 표준품 동일성 미확인",
    "unresolved_source_item": "출처 표기만 확인 · 화학적 동일성 미확정",
    "legacy_unverified": "로컬 기록 · 동일성 미검증",
    "identity_conflict": "동일성 충돌 · 구조·시험 연결 보류",
    "predicted_graph": "예측 구조 · 생성·검출 미확인",
    "unclassified": "동일성 분류 미확인",
}
_STRUCTURES = {
    "available_reference": "명칭 연결 참고 구조",
    "candidate_reference": "동일성 후보의 참고 구조",
    "unverified_stored_graph": "미검증 로컬 저장 구조",
    "predicted_graph": "반응 규칙의 예측 구조",
    "unavailable": "구조 미확인",
    "withheld_identity_conflict": "동일성 충돌로 구조 보류",
}
_STRUCTURE_IDENTITIES = {
    "available_reference": {"reference_name_linked"},
    "candidate_reference": {"source_linked_candidate"},
    "unverified_stored_graph": {"legacy_unverified", "unclassified"},
    "predicted_graph": {"predicted_graph"},
}
_COVERAGE = {
    "source_records_loaded": "출처 시험 요약 적재",
    "not_loaded": "시험 자료 미적재 · 음성 의미 아님",
    "structure_unavailable": "구조·시험 연결 미확인",
    "identity_conflict": "동일성 충돌로 시험 연결 보류",
}
_RESULTS = {"positive": "보고상 양성", "negative": "보고상 음성", "equivocal": "보고상 불명확"}
_STUDY_TYPES = {"in_vitro": "시험관 내", "in_vivo": "생체 내"}
_QUALIFICATION_DISPLAY = {
    "positive_only_without_S9": "S9 미첨가 조건에서만 양성",
    "unconfirmed; not_repeated": "미확인 · 반복시험 미실시",
    "standard_and_extended_protocols": "표준·연장 노출 프로토콜",
    "summary_of_multiple_feed_and_gavage_variants": "사료·경구위관 투여 변형의 요약",
}
_CONDITION_DISPLAY = {
    "with_and_without_S9": "S9 첨가·미첨가",
    "without_S9": "S9 미첨가",
    "with_S9": "S9 첨가",
    "single_oral_dose": "단회 경구 투여",
    "oral_gavage": "경구위관 투여",
    "feed_and_oral_gavage": "사료·경구위관 투여",
}
_LABEL_EN = {
    "공식 자료의 명칭 연결": "Name linked in an official source",
    "공식 표기 연결 후보": "Official-designation identity candidate",
    "기존 로컬 참고 기록": "Legacy local reference",
    "반응 규칙 예측": "Reaction-rule prediction",
    "출처 항목 · 동일성 미확정": "Source item · identity unresolved",
    "참고 명칭 연결 · 동일성 미확인": "Reference name linked · identity not verified",
    "명칭·CAS 연결 후보 · 표준품 동일성 미확인": "Name/CAS-linked candidate · reference-standard identity not verified",
    "출처 표기만 확인 · 화학적 동일성 미확정": "Source designation only · chemical identity unresolved",
    "로컬 기록 · 동일성 미검증": "Local record · identity unverified",
    "동일성 충돌 · 구조·시험 연결 보류": "Identity conflict · structure and study linkage withheld",
    "예측 구조 · 생성·검출 미확인": "Predicted graph · formation and detection not verified",
    "동일성 분류 미확인": "Identity category unknown",
    "명칭 연결 참고 구조": "Name-linked reference graph",
    "동일성 후보의 참고 구조": "Candidate reference graph",
    "미검증 로컬 저장 구조": "Unverified locally stored graph",
    "반응 규칙의 예측 구조": "Reaction-rule predicted graph",
    "구조 미확인": "Structure unknown",
    "동일성 충돌로 구조 보류": "Structure withheld due to identity conflict",
    "구조 표시 보류 · 저장 그래프 연결 미확인": "Structure withheld · stored-graph linkage not confirmed",
    "구조 범위 미확인": "Structure scope unknown",
    "출처 시험 요약 적재": "Source study summaries loaded",
    "시험 자료 미적재 · 음성 의미 아님": "Study records not loaded · not a negative result",
    "구조·시험 연결 미확인": "Structure/study linkage not confirmed",
    "동일성 충돌로 시험 연결 보류": "Study linkage withheld due to identity conflict",
    "시험 자료 범위 미확인": "Study coverage unknown",
    "유효한 출처 시험 요약 미확인": "Valid source-linked study summaries not confirmed",
    "보고상 양성": "Reported positive", "보고상 음성": "Reported negative", "보고상 불명확": "Reported equivocal",
    "시험관 내": "In vitro", "생체 내": "In vivo", "미기록": "Not recorded",
    "자료 구분 미확인": "Source type unknown", "동일성 범위 미확인": "Identity scope unknown",
}
_CONDITION_EN = {
    "with_and_without_S9": "With and without S9", "without_S9": "Without S9", "with_S9": "With S9",
    "single_oral_dose": "Single oral dose", "oral_gavage": "Oral gavage", "feed_and_oral_gavage": "Feed and oral gavage",
}
_QUALIFICATION_EN = {
    "positive_only_without_S9": "Positive only without S9",
    "unconfirmed; not_repeated": "Unconfirmed · not repeated",
    "standard_and_extended_protocols": "Standard and extended-exposure protocols",
    "summary_of_multiple_feed_and_gavage_variants": "Summary of feed and oral-gavage variants",
}


def _label(value: str) -> str:
    return t(value, _LABEL_EN.get(value, value))


def _text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    return value


def _value(value: Any) -> str:
    text = _text(value).strip()
    return text or "미기록"


def _display_value(value: Any) -> str:
    return _text(value).strip() or t("미기록", "Not recorded")


def _strings(value: Any) -> list[str]:
    return [_text(item) for item in value if _text(item).strip()] if isinstance(value, list) else []


def _safe_url(value: Any) -> str | None:
    text = _text(value)
    if not text or any(character.isspace() or ord(character) < 32 for character in text):
        return None
    try:
        parts = urlsplit(text)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
            return None
    except (ValueError, UnicodeError):
        return None
    return text


def _json(value: Any) -> str | None:
    try:
        return json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
    except (TypeError, ValueError):
        return None


def _digest(value: Any) -> str:
    encoded = _json(value)
    return hashlib.sha256((encoded or "unserializable-context").encode()).hexdigest()[:20]


def _raw_name(row: Mapping[str, Any]) -> str:
    english, korean = _text(row.get("name")), _text(row.get("name_ko"))
    return f"{korean} · {english}" if korean and english and korean != english else korean or english or "이름 미확정"


def _name(row: Mapping[str, Any]) -> str:
    if language() == "en":
        return _text(row.get("name")) or _text(row.get("name_ko")) or t("이름 미확정", "Name unresolved")
    return _raw_name(row)


def _validate(report: Any) -> list[Mapping[str, Any]] | None:
    if not isinstance(report, Mapping) or _text(report.get("schema")) != _SCHEMA:
        return None
    rows = report.get("rows")
    if not isinstance(rows, list):
        return None
    identifiers = []
    for row in rows:
        if (not isinstance(row, Mapping) or not _text(row.get("row_id")).strip()
                or not (_text(row.get("name")).strip() or _text(row.get("name_ko")).strip())):
            return None
        identifiers.append(row["row_id"])
    if len(identifiers) != len(set(identifiers)):
        return None
    return rows


def _source_assertions(row: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    value = row.get("source_assertions")
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def _coverage(row: Mapping[str, Any]) -> str:
    if _text(row.get("identity_status")) == "identity_conflict":
        return _COVERAGE["identity_conflict"]
    data = row.get("genotoxicity")
    if not isinstance(data, Mapping):
        return "시험 자료 범위 미확인"
    status = _text(data.get("coverage_status"))
    if status == "source_records_loaded":
        studies = _studies(row)
        return f"출처 시험 요약 {len(studies)}건" if studies else "유효한 출처 시험 요약 미확인"
    return _COVERAGE.get(status, "시험 자료 범위 미확인")


def _coverage_display(row: Mapping[str, Any]) -> str:
    data = row.get("genotoxicity")
    if isinstance(data, Mapping) and data.get("coverage_status") == "source_records_loaded" and _studies(row):
        return t("출처 시험 요약 {count}건", "{count} source study summaries", count=len(_studies(row)))
    return _label(_coverage(row))


def _studies(row: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    data = row.get("genotoxicity")
    if (not isinstance(data, Mapping) or _text(data.get("coverage_status")) != "source_records_loaded"
            or _text(row.get("identity_status")) == "identity_conflict"):
        return []
    structure = row.get("structure")
    if (not isinstance(structure, Mapping) or _text(data.get("schema")) != "source-linked-genotoxicity.v1"
            or not _text(data.get("canonical_smiles"))
            or data.get("canonical_smiles") != structure.get("canonical_smiles")
            or data.get("graph_fingerprint") != structure.get("graph_fingerprint")
            or _bound_molecule(row) is None):
        return []
    reference = data.get("chemical_reference")
    if (not isinstance(reference, Mapping) or not _text(reference.get("chemical_id")).strip()
            or not _text(reference.get("cas")).strip() or not _text(reference.get("smiles")).strip()):
        return []
    try:
        from core.structure import canonical_molecule_from_smiles
        _, reference_audit = canonical_molecule_from_smiles(reference["smiles"])
        if (reference_audit.get("status") != "passed"
                or reference_audit.get("canonical_smiles") != structure.get("canonical_smiles")
                or reference_audit.get("graph_fingerprint") != structure.get("graph_fingerprint")):
            return []
    except (ImportError, AttributeError, TypeError, ValueError):
        return []
    studies = data.get("studies")
    if not isinstance(studies, list):
        return []
    accepted = []
    for study in studies:
        if not isinstance(study, Mapping):
            continue
        source = study.get("source")
        article = study.get("test_article")
        if (not isinstance(source, Mapping) or not isinstance(article, Mapping)
                or not _text(study.get("study_id")).strip() or not _text(study.get("assay")).strip()
                or _text(study.get("reported_result")) not in _RESULTS
                or _text(study.get("study_type")) not in _STUDY_TYPES
                or study.get("chemical_id") != reference["chemical_id"]
                or article.get("cas") != reference["cas"]
                or not _safe_url(source.get("url")) or not _text(source.get("title")).strip()
                or source.get("original_study_reviewed") is not False):
            continue
        accepted.append(study)
    return accepted


def _bound_molecule(row: Mapping[str, Any]):
    """Check the stored, technically audited graph; never infer from a name."""
    structure = row.get("structure")
    if not isinstance(structure, Mapping):
        return None
    status = _text(structure.get("status"))
    required_identity = _STRUCTURE_IDENTITIES.get(status)
    if not required_identity or _text(row.get("identity_status")) not in required_identity:
        return None
    smiles, fingerprint = _text(structure.get("canonical_smiles")), _text(structure.get("graph_fingerprint"))
    audit = structure.get("audit")
    if (not smiles or not fingerprint or not isinstance(audit, Mapping) or _text(audit.get("status")) != "passed"
            or _text(audit.get("canonical_smiles")) != smiles
            or _text(audit.get("graph_fingerprint")) != fingerprint):
        return None
    try:
        from core.structure import canonical_molecule_from_smiles
        molecule, fresh = canonical_molecule_from_smiles(smiles)
        if (molecule is None or fresh.get("status") != "passed" or fresh.get("canonical_smiles") != smiles
                or fresh.get("graph_fingerprint") != fingerprint):
            return None
        return molecule
    except (ImportError, AttributeError, TypeError, ValueError):
        return None


def _depiction(row: Mapping[str, Any], *, width: int, height: int) -> str | None:
    molecule = _bound_molecule(row)
    if molecule is None:
        return None
    try:
        from presentation.molecule import render_molecule_svg
        return render_molecule_svg(molecule, width=width, height=height)
    except ImportError:
        return None


def _structure_label(row: Mapping[str, Any], depicted: bool) -> str:
    structure = row.get("structure")
    status = _text(structure.get("status")) if isinstance(structure, Mapping) else ""
    if status in _STRUCTURE_IDENTITIES and not depicted:
        return "구조 표시 보류 · 저장 그래프 연결 미확인"
    return _STRUCTURES.get(status, "구조 범위 미확인")


def _list_frame(rows: list[Mapping[str, Any]]) -> pd.DataFrame:
    records = []
    for index, row in enumerate(rows, start=1):
        svg = _depiction(row, width=280, height=150)
        image = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode() if svg else None
        records.append({
            "번호": f"{index:02d}",
            "구조": image,
            "이름·출처 표기": _raw_name(row),
            "출처의 원래 표기": " · ".join(dict.fromkeys(_strings(row.get("raw_designations")))) or "미기록",
            "자료 구분": _ORIGINS.get(_text(row.get("origin_kind")), "자료 구분 미확인"),
            "동일성 범위": _IDENTITIES.get(_text(row.get("identity_status")), "동일성 범위 미확인"),
            "구조 범위": _structure_label(row, bool(svg)),
            "출처 기록": len(_source_assertions(row)),
            "유전독성 자료": _coverage(row),
        })
    return pd.DataFrame(records, columns=["번호", "구조", "이름·출처 표기", "출처의 원래 표기", "자료 구분", "동일성 범위", "구조 범위", "출처 기록", "유전독성 자료"])


def _card_facts(rows: list[Mapping[str, Any]], frame: pd.DataFrame) -> list[dict[str, Any]]:
    cards = []
    for row, display in zip(rows, frame.to_dict("records")):
        structure = row.get("structure")
        identity = _text(row.get("identity_status"))
        source_first = identity in {"source_linked_candidate", "unresolved_source_item"} and display["출처의 원래 표기"] != "미기록"
        authorities = list(dict.fromkeys(_text(item.get("pharmacopoeia")) for item in _source_assertions(row)
                                        if _text(item.get("pharmacopoeia"))))
        cards.append({
            "row_id": row["row_id"], "number": display["번호"], "name": _name(row),
            "headline": display["출처의 원래 표기"] if source_first else _name(row),
            "subheading": _name(row) if source_first else _label(display["출처의 원래 표기"]),
            "image_uri": display["구조"],
            "image_alt": t("{name}의 {scope}. 표준품 동일성·고객 시료 검출 확인이 아닙니다.", "{scope} for {name}. Reference-standard identity and detection in customer samples are not verified.", name=_name(row), scope=_label(display["구조 범위"])),
            "identity_status": identity, "structure_status": _text(structure.get("status")) if isinstance(structure, Mapping) else "",
            "identity_label": _label(display["동일성 범위"]), "structure_label": _label(display["구조 범위"]),
            "origin_label": _label(display["자료 구분"]), "coverage_label": _coverage_display(row),
            "source_label": t("출처 기록 {count}건", "{count} source records", count=display['출처 기록']) + (" · " + " · ".join(authorities) if authorities else ""),
            "has_studies": bool(_studies(row)),
        })
    return cards


def _linkage_facts(rows: list[Mapping[str, Any]], frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Adapt only already-displayed graphs and already-linked assay records."""
    facts = []
    for row, display in zip(rows, frame.to_dict("records")):
        studies = _studies(row)
        raw_sources = row.get("source_assertions")
        source_count = len(raw_sources) if isinstance(raw_sources, list) and all(isinstance(item, Mapping) for item in raw_sources) else None
        facts.append({
            "row_id": row["row_id"], "name": _name(row),
            "structure_available": _text(display["구조"]).startswith("data:image/svg+xml;base64,"),
            "structure_label": _label(display["구조 범위"]), "identity_label": _label(display["동일성 범위"]),
            "coverage_label": _coverage_display(row), "source_records": source_count,
            # Withheld/unloaded study records are unknown, never a fabricated 0.
            "study_records": len(studies) if studies else None,
            "linkage_withheld": row.get("identity_status") == "identity_conflict" or
                display["구조 범위"] in {"구조 표시 보류 · 저장 그래프 연결 미확인", "동일성 충돌로 구조 보류"},
            "source_details": "\n".join(" · ".join(_display_value(source_text(item, "title") if field == "title" else item.get(field))
                for field in ("title", "record_id", "designation", "url")) for item in _source_assertions(row)),
            "study_ids": "\n".join(study["study_id"] + " · " + _display_value(study.get("source_group_id")) for study in studies),
        })
    return facts


def _assay_context(study: Mapping[str, Any]) -> str:
    values = [study_text(study, field) for field in ("metabolic_activation", "species", "route", "dose_text", "exposure_time")]
    labels = _CONDITION_EN if language() == "en" else _CONDITION_DISPLAY
    return " · ".join(labels.get(value, value) for value in values if value) or t("조건 세부기록 미확인", "Detailed conditions not recorded")


def _qualification(study: Mapping[str, Any]) -> str:
    raw = _text(study.get("reporter_qualification"))
    if language() == "en":
        return _QUALIFICATION_EN.get(raw, study_text(study, "reporter_qualification"))
    return _QUALIFICATION_DISPLAY.get(raw, raw)


def _render_sources(row: Mapping[str, Any]):
    assertions = _source_assertions(row)
    if not assertions:
        st.caption(t('연결된 출처 기록 미확인', 'Linked source records not confirmed'))
        return
    with st.expander(t("출처·표기 연결 {count}건", "Source/designation links · {count}", count=len(assertions)), expanded=False, icon=":material/link:"):
        st.caption(t('출처 기록 수이며, 독립 연구 수나 필수 불순물 수가 아닙니다.', 'Counts describe source records, not independent studies or required impurities.'))
        st.dataframe(pd.DataFrame([{
            t('출처 표기', 'Source designation'): _display_value(item.get("designation")), t('자료 제목', 'Source title'): _display_value(source_text(item, "title")),
            t('약전', 'Pharmacopoeia'): _display_value(item.get("pharmacopoeia")), t('판 표기', 'Edition label'): _display_value(source_text(item, "edition_label")),
            t('확인일 기록', 'Recorded check date'): _display_value(item.get("source_checked_on")), t('역할', 'Role'): _display_value(item.get("role")),
            t('기록 ID', 'Record ID'): _display_value(item.get("record_id")), t('연결 ID', 'Occurrence ID'): _display_value(item.get("occurrence_id")),
        } for item in assertions]), hide_index=True, width="stretch",
            alt=t('선택한 불순물 항목의 출처별 표기와 자료 범위. 고객 시료에서의 검출 증거가 아닙니다.', 'Source designations and scope for the selected impurity entry. These are not evidence of detection in a customer sample.'))
        for index, item in enumerate(assertions, start=1):
            url = _safe_url(item.get("url"))
            if url:
                st.link_button(t("출처 {index} · {title}", "Source {index} · {title}", index=index, title=_display_value(source_text(item, 'title'))), url, icon=":material/open_in_new:")
            scope = item.get("scope")
            if isinstance(scope, Mapping):
                st.caption(t('자료 범위: ', 'Source scope: ') + "; ".join(f"{_display_value(k)}: {source_text(item, 'scope.' + str(k), v)}" for k, v in scope.items()))
            elif _text(scope):
                st.caption(t('자료 범위: ', 'Source scope: ') + _text(scope))


def _render_identity_candidate(row: Mapping[str, Any]):
    candidate = row.get("identity_candidate")
    if not isinstance(candidate, Mapping):
        return
    with st.expander(t('이름·CAS 후보 연결 범위', 'Name/CAS candidate-link scope'), expanded=False, icon=":material/link:"):
        st.caption(t('공식 검색 색인 표기와 별도 참고 구조의 연결 후보 · 표준품 동일성·전체 원문·COA 미확인', 'Candidate link between official search-index metadata and a separate reference graph · reference-standard identity, full source and COA not verified'))
        source = candidate.get("identity_source")
        source = source if isinstance(source, Mapping) else {}
        st.html(definition_list_html({t('후보 명칭', 'Candidate name'): _display_value(candidate.get("name")), t('CAS 기록', 'CAS record'): _display_value(candidate.get("cas")),
            t('공식 표기', 'Official designation'): _display_value(candidate.get("designation")), t('공식 표기 접근 범위', 'Access scope for the official designation'): _display_value(source.get("access_scope")),
            t('출처 확인일 기록', 'Recorded source-check date'): _display_value(source.get("checked_on")),
            t('전체 출처·COA 검토', 'Full-source and COA review'): t('미확인 · 색인 메타데이터 연결', 'Not verified · index-metadata link only'), t('표준품 동일성', 'Reference-standard identity'): t('미확인', 'Not verified')},
            label=t('선택된 불순물 후보의 이름·CAS와 공식 색인 자료 접근 범위. 표준품 동일성 확인이 아닙니다.', 'Name, CAS and access scope for the selected impurity candidate. Reference-standard identity is not verified.')))
        url = _safe_url(source.get("url"))
        if url:
            st.link_button(t('후보의 공식 표기 출처', 'Official designation source for this candidate'), url, icon=":material/open_in_new:")
        for limitation in _strings(candidate.get("limitations")):
            st.caption(limitation)


def _study_frame(studies: list[Mapping[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame([{
        "시험 구분": _STUDY_TYPES[_text(study.get("study_type"))], "시험": study["assay"],
        "보고 결과": _RESULTS[_text(study.get("reported_result"))],
        "보고 요약": _value(study.get("result_summary")),
        "보고자의 조건·평가": _value(study.get("reporter_qualification")),
        "시험계": _value(study.get("test_system")), "대사활성화": _value(study.get("metabolic_activation")),
        "동물종": _value(study.get("species")), "투여 경로": _value(study.get("route")),
        "용량·농도 기록": _value(study.get("dose_text")), "노출·채취 기록": _value(study.get("exposure_time")),
        "출처": _value(study["source"].get("title")), "원문 위치": _value(study["source"].get("locator")),
        "출처 그룹 ID": _value(study.get("source_group_id")), "시험 기록 ID": study["study_id"],
    } for study in studies])


def _render_studies(row: Mapping[str, Any], *, key_prefix: str, context: Any):
    st.markdown(t('**유전독성 · 출처별 시험 기록**', '**Genotoxicity · source-linked assay records**'))
    st.caption(t('시험별 보고와 조건을 표시합니다. 원시험 독립 검토·종합 독성 판정은 수행하지 않았습니다.', 'Each reported assay and its conditions are shown separately. Original studies were not independently reviewed and no overall toxicity conclusion was made.'))
    studies = _studies(row)
    if not studies:
        st.info(_coverage_display(row) + t(' · 자료 공백을 음성 또는 안전으로 해석하지 않습니다.', ' · Missing evidence does not mean a negative result or safety.'))
    else:
        study_facts = [{
            "study_id": study["study_id"], "source_group_id": _display_value(study.get("source_group_id")),
            "reported_result": study["reported_result"], "result_label": _label(_RESULTS[study["reported_result"]]),
            "type_label": _label(_STUDY_TYPES[study["study_type"]]), "assay": study_text(study, "assay"),
            "summary": _display_value(study_text(study, "result_summary")),
            "qualification": _qualification(study),
            "qualification_raw": _text(study.get("reporter_qualification")), "endpoint": _text(study.get("endpoint")),
            "limitations": [study_text(study, "limitations", limit) for limit in _strings(study.get("limitations"))],
            "system": _display_value(study.get("test_system")),
            "context": _assay_context(study), "source_label": _display_value(study["source"].get("publisher")),
            "source_title": _display_value(study["source"].get("title")),
            "source_locator": _display_value(study["source"].get("locator")), "source_url": study["source"]["url"],
            "source_reference": _display_value(study.get("study_reference")),
            "article": " · ".join(_display_value(study["test_article"].get(field)) for field in ("name", "cas", "form")),
            "scope_limits": t("원시험 독립 검토 미수행", "Original study not independently reviewed") + " · " +
                " · ".join(curated_text(item) for item in _strings(row.get("genotoxicity", {}).get("limitations"))),
        } for study in studies]
        with st.expander(t("개별 시험 보고 그래프 · 종말점별", "Individual assay graph · separated endpoints"), expanded=True):
            render_study_charts(study_facts, language(), key="impurity-assays:" + _digest([key_prefix, context, row["row_id"]]))
        st.html(assay_tiles_html(study_facts))
        with st.expander(t('시험 기록 전체 표 · 조건·원문 위치', 'Original study table · conditions and source locators'), expanded=False, icon=":material/table_view:"):
            st.dataframe(_study_frame(studies), hide_index=True, width="stretch",
                alt=t('선택한 불순물의 개별 유전독성 시험 보고 결과, 조건, 출처와 보고자의 한정 사항. 종합 안전 판정이 아닙니다.', 'Individual reported genotoxicity results, conditions, sources and qualifications for the selected impurity. This is not an overall safety conclusion.'))
        study_by_id = {study["study_id"]: study for study in studies}
        study_labels = {identifier: study_text(item, "assay") + " · " + identifier for identifier, item in study_by_id.items()}
        selected = localized_selectbox(t('시험 출처·한계 보기', 'Select study source and limitations'), list(study_by_id),
            format_func=lambda identifier: study_labels[identifier],
            key="impurity_study:" + key_prefix + ":" + _digest([context, row["row_id"], list(study_by_id)]))
        study = study_by_id[selected]
        source, article = study["source"], study["test_article"]
        with st.expander(t('선택 시험의 근거·조건·한계', 'Selected study · evidence, conditions and limitations'), expanded=False, icon=":material/description:"):
            st.write(_display_value(study_text(study, "result_summary")))
            st.html(definition_list_html({t('시험물질', 'Test article'): _display_value(article.get("name")), "CAS": _display_value(article.get("cas")),
                t('시험물질 형태', 'Test-article form'): _display_value(article.get("form")), t('종말점', 'Endpoint'): _display_value(study.get("endpoint")),
                t('보고자의 조건·평가', 'Reporter qualifications'): _display_value(_qualification(study)),
                t('발행처', 'Publisher'): _display_value(source.get("publisher")), t('자료 날짜', 'Source date'): _display_value(source.get("date")),
                t('원문 위치', 'Source locator'): _display_value(source.get("locator")), t('접근 범위', 'Access scope'): _display_value(source.get("access_kind")),
                t('출처 확인일 기록', 'Recorded source-check date'): _display_value(study.get("source_checked_on")),
                t('원시험 독립 검토', 'Independent review of original study'): t('미수행', 'Not performed'), t('출처 그룹 ID', 'Source-group ID'): _display_value(study.get("source_group_id"))},
                label=t('선택된 시험의 시험물질, 원문 위치, 접근 범위와 검토 한계', 'Test article, source locator, access scope and review limitations for the selected study')))
            for limitation in _strings(study.get("limitations")):
                st.caption(study_text(study, "limitations", limitation))
            st.link_button(t('시험 요약 출처 열기', 'Open study-summary source'), source["url"], icon=":material/open_in_new:")
    data = row.get("genotoxicity")
    if isinstance(data, Mapping):
        raw = data.get("studies")
        if isinstance(raw, list) and len(raw) > len(studies):
            st.caption(t('일부 시험 항목은 출처·형식·동일성 연결을 확인하지 못해 시험 표에서 보류했습니다. 원자료에서 확인하세요.', 'Some studies were withheld because their source, format or identity linkage could not be confirmed. Consult the original data.'))
        limitations = _strings(data.get("limitations"))
        if limitations:
            with st.expander(t('유전독성 자료의 범위', 'Scope of genotoxicity records'), expanded=False):
                for limitation in limitations:
                    st.caption(curated_text(limitation))


def _render_rules(row: Mapping[str, Any]):
    with st.expander(t('별도 규칙 스크리닝 · 방법과 한계', 'Separate rule screening · method and limitations'), expanded=False, icon=":material/search:"):
        st.caption(t('제한된 구조 규칙의 실행 결과이며 위 시험 기록과 별개입니다. 음성·안전·ICH 등급 또는 노출 한도를 정하지 않습니다.', 'This limited structural rule screen is separate from the study records above. It does not establish a negative result, safety, an ICH class or an exposure limit.'))
        assessment = row.get("rule_assessment")
        if not isinstance(assessment, Mapping):
            st.caption(t('불순물 구조의 규칙 스크리닝 기록 미확인', 'No rule-screening record confirmed for this impurity graph'))
            return
        structure, atom_audit = row.get("structure"), assessment.get("rule_atom_audit")
        if (_bound_molecule(row) is None or not isinstance(structure, Mapping) or not isinstance(atom_audit, Mapping)
                or assessment.get("canonical_smiles") != structure.get("canonical_smiles")
                or atom_audit.get("status") != "passed"
                or atom_audit.get("canonical_smiles") != structure.get("canonical_smiles")
                or atom_audit.get("graph_fingerprint") != structure.get("graph_fingerprint")):
            st.caption(t('참고 구조·규칙 실행 기록의 연결 미확인 · 규칙 결과 표시 보류', 'Reference-graph and rule-execution linkage not confirmed · rule results withheld'))
            return
        alerts = assessment.get("expert_alerts")
        if not isinstance(alerts, list):
            alerts = []
        matches = [item for item in alerts if isinstance(item, Mapping)]
        if matches:
            st.dataframe(pd.DataFrame([{t('규칙', 'Rule'): _display_value(item.get("alert")), t('방법', 'Method'): t('구조 규칙 스크리닝', 'Structural rule screening'),
                t('규칙 설명', 'Rule description'): _display_value(item.get("description"))} for item in matches]),
                hide_index=True, width="stretch", alt=t('불순물 참고 구조에 대한 제한된 구조 규칙 일치 기록. 시험 결과나 독성 확률이 아닙니다.', 'Limited structural rule matches on the impurity reference graph. These are not experimental results or toxicity probabilities.'))
        else:
            st.caption(t('표시할 규칙 일치 기록 미확인 · 실행 범위는 원자료에서 확인하며 음성으로 표시하지 않음', 'No rule-match record confirmed for display · check execution scope in the original data; this is not a negative conclusion'))
        for limitation in _strings(assessment.get("limitations")):
            st.caption(limitation)


def _render_detail(row: Mapping[str, Any], *, key_prefix: str, context: Any):
    st.markdown("### " + _name(row))
    svg = _depiction(row, width=400, height=210)
    structure = row.get("structure")
    picture, facts = st.columns([1, 1.35], gap="medium", vertical_alignment="center")
    with picture:
        if svg:
            st.image(svg, width="stretch", alt=t("{name}의 {scope}. 고객 시료 검출·표준품 동일성 확인이 아닙니다.", "{scope} for {name}. Customer-sample detection and reference-standard identity are not verified.", name=_name(row), scope=_label(_structure_label(row, True))))
        else:
            st.info(_label(_structure_label(row, False)) + t(' · 출처의 문자·이름만으로 구조를 추정하지 않습니다.', ' · Structures are not inferred from source codes or names alone.'))
    with facts:
        st.caption(_label(_IDENTITIES.get(_text(row.get("identity_status")), "동일성 범위 미확인")))
        st.html(definition_list_html({
            t('구조 범위', 'Structure scope'): _label(_structure_label(row, bool(svg))),
            t('자료에 기재된 표기', 'Original source designations'): " · ".join(dict.fromkeys(_strings(row.get("raw_designations")))) or t('미기록', 'Not recorded'),
            t('유전독성 자료', 'Genotoxicity coverage'): _coverage_display(row),
            t('생성·고객 시료 검출·노출량', 'Formation, detection in customer samples and exposure'): t('미확정', 'Not established'),
        }, label=t('선택한 불순물의 구조·출처·시험 자료 범위', 'Structure, source and study coverage for the selected impurity')))
        if isinstance(structure, Mapping):
            source_url = _safe_url(structure.get("source_url"))
            if source_url:
                st.link_button(t('참고 구조 출처', 'Reference-structure source'), source_url, icon=":material/open_in_new:")
    _render_identity_candidate(row)
    _render_sources(row)
    _render_studies(row, key_prefix=key_prefix, context=context)
    _render_rules(row)
    with st.expander(t('동일성·연결 기록과 원자료', 'Identity, linkage records and original data'), expanded=False):
        st.caption(t('고객 시료의 불순물 존재·생성·노출량, 약전 적합성과 종합 유전독성 등급은 미확정입니다.', 'Impurity presence, formation and exposure in a customer sample, pharmacopoeial compliance and an overall genotoxicity classification are not established.'))
        for note in _strings(row.get("notes")):
            st.caption(curated_text(note))
        candidate = row.get("identity_candidate")
        if isinstance(candidate, Mapping):
            st.caption(t('후보 연결 자료 · 표준품 인증서나 전체 원문 확인을 대체하지 않음', 'Candidate-link records · not a substitute for a reference-standard certificate or full-source review'))
        payload = _json(row)
        if payload:
            st.code(payload, language="json")
        else:
            st.caption(t('원자료가 JSON 형식으로 직렬화되지 않아 표시하지 못했습니다.', 'The original data could not be serialized as JSON for display.'))


def render_impurity_inventory(report: Any, *, key_prefix: str = "impurities", filter_key_prefix: str | None = None) -> None:
    """Render local source records without mutating parent analysis or inputs."""
    st.markdown(t('### 불순물 · 이름·구조·근거', '### Impurities · names, structures and evidence'))
    st.caption(t('참고·후보·예측을 구분한 자료 목록 · 고객 시료 검출·생성·독성/규제 판정 아님', 'References, candidates and predictions are distinguished · not customer-sample detection, formation evidence or a toxicity/regulatory decision'))
    rows = _validate(report)
    if rows is None:
        st.warning(t('불순물 목록 형식·범위를 확인하지 못했습니다. 구조·시험 결과는 미확인 상태입니다.', 'The impurity inventory format or scope could not be confirmed. Structures and assay results remain unknown.'))
        return
    if report.get("official_sources_bound") is False:
        st.caption(t('입력과 연결된 약전 공개 항목 미확인 · 표시된 로컬·반응 자료의 적용 범위는 별도 검토', 'No input-bound public pharmacopoeial records confirmed · applicability of local references and reaction hypotheses requires separate review'))
    download_slot = st.empty()
    payload = _json(report)
    if payload:
        with download_slot.container():
            st.download_button(t('불순물 근거 목록 JSON', 'Impurity evidence inventory JSON'), payload, file_name="impurity-evidence-inventory.json",
                mime="application/json", key=key_prefix + "_inventory_download", icon=":material/download:")
    if not rows:
        st.info(t('현재 연결된 불순물 자료가 없습니다. 불순물 부재나 유전독성 음성을 뜻하지 않습니다.', 'No impurity records are currently linked. This does not establish impurity absence or negative genotoxicity.'))
        return
    origin_options = [_ALL] + list(dict.fromkeys(_text(row.get("origin_kind")) for row in rows))
    name_key = "impurity_name_query" if filter_key_prefix is None else filter_key_prefix + "name_query"
    origin_key = "impurity_origin_filter" if filter_key_prefix is None else filter_key_prefix + "origin_filter"
    if st.session_state.get(origin_key, _ALL) not in origin_options:
        st.session_state[origin_key] = _ALL
    search_column, origin_column = st.columns([1.3, 1], gap="small")
    with search_column:
        query = st.text_input(t('불순물 이름·출처 표기 검색', 'Search impurity names or source designations'), key=name_key, placeholder=t('이름 또는 출처의 표기', 'Name or source designation'))
    with origin_column:
        origin_labels = {value: t('모든 자료', 'All sources') if value == _ALL else _label(_ORIGINS.get(value, "자료 구분 미확인"))
                         for value in origin_options}
        origin = localized_selectbox(t('불순물 자료 구분', 'Impurity source type'), origin_options,
            format_func=lambda value: origin_labels[value],
            key=origin_key)
    needle = query.casefold().strip()
    visible = [row for row in rows if (origin == _ALL or row.get("origin_kind") == origin)
        and (not needle or needle in " ".join([_raw_name(row)] + _strings(row.get("raw_designations"))).casefold())]
    st.caption(t("표시 {shown} / 전체 자료 항목 {total} · 동일 물질·독립 연구의 수를 뜻하지 않음", "Showing {shown} / {total} records · not a count of distinct substances or independent studies", shown=len(visible), total=len(rows)))
    if not visible:
        st.info(t('선택한 검색·자료 구분에 해당하는 항목이 없습니다.', 'No records match the selected search and source filter.'))
        return
    frame = _list_frame(visible)
    with st.expander(t("현재 필터의 구조·출처·시험 연결", "Structure, source and study links in this filter"), expanded=True):
        render_linkage_chart(_linkage_facts(visible, frame), language(), key="impurity-links:" + _digest([key_prefix, report.get("inventory_fingerprint"), origin, query]))
    gallery = st.empty()
    context = {"parent": report.get("parent_context"), "inventory": report.get("inventory_fingerprint"),
        "origin": origin, "query": query, "options": [[row["row_id"], _raw_name(row)] for row in visible]}
    by_id = {row["row_id"]: row for row in visible}
    labels = {row["row_id"]: f"{index:02d} · {_name(row)}" for index, row in enumerate(visible, start=1)}
    preferred_index = next((index for index, row in enumerate(visible) if _studies(row)), 0)
    st.caption(t('번호로 상세 선택 · 카드의 번호와 선택 목록을 연결해 보세요.', 'Select details by number · card numbers correspond to the selection list.'))
    selected = localized_selectbox(t('불순물 상세 선택', 'Select impurity details'), list(by_id), format_func=lambda identifier: labels[identifier],
        index=preferred_index, key="impurity_row:" + key_prefix + ":" + _digest(context),
        help=t('새 목록에서는 출처 시험 요약이 연결된 첫 항목을 먼저 표시합니다. 독성·위험의 순위가 아닙니다.', 'A new list initially displays the first item with linked study summaries. This is not a toxicity or risk ranking.'))
    selected_id = _text(selected)
    if selected_id not in by_id:
        selected_id = _text(visible[preferred_index]["row_id"])
    with gallery.container():
        st.html(impurity_cards_html(_card_facts(visible, frame), selected_id=selected_id))
    with st.expander(t('목록 전체 표 · 출처·구조 범위', 'Original inventory table · source and structure scope'), expanded=False, icon=":material/table_view:"):
        st.dataframe(frame, hide_index=True, width="stretch", row_height=100,
            column_config={"구조": st.column_config.ImageColumn(t('구조', 'Structure'), width=180,
                help=t('저장 구조와 기술적 점검이 연결된 실제 2D 그림. 표준품 동일성이나 시료 검출 확인이 아닙니다.', 'Actual 2D depiction linked to the stored graph and technical checks. Reference-standard identity and sample detection are not verified.')),
                "이름·출처 표기": st.column_config.TextColumn(width="large"),
                "출처 기록": st.column_config.NumberColumn(format="%d")},
            alt=t('불순물 자료 항목별 이름, 실제 참고 또는 예측 구조, 동일성 범위, 출처 기록과 유전독성 자료의 적재 범위', 'Names, reference or predicted structures, identity scope, source records and genotoxicity coverage for each impurity entry'))
    _render_detail(by_id[selected_id], key_prefix=key_prefix, context=context)
