"""Scoped public-source review; no monograph requirements or compliance claims."""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st


_SCHEMA = "pharmacopoeial-impurity-review.v1"
_AUTHORITIES = ("USP", "Ph.Eur.", "BP", "KP")
_ALL = "__all_pharmacopoeias__"
_BOUND = {"name_and_graph", "graph_only"}
_BINDING_LABELS = {
    "name_and_graph": "입력명·등록 구조 연결",
    "graph_only": "등록 구조 연결 · 입력명 별도 확인",
    "name_only": "이름 후보만 확인 · 구조 미연결",
    "mismatch": "이름·구조 불일치 · 자료 연결 보류",
    "unmatched": "연결된 공개 기록 미확인",
    "unavailable": "입력 구조·연결 점검 불가",
}
_COVERAGE_LABELS = {
    "public_records_only": "공개 기록 범위만 확보",
    "not_loaded": "품목별 공개 기록 미적재",
    "name_structure_conflict": "이름·구조 충돌로 보류",
    "structure_unavailable": "구조 연결 미확인",
}
_SOURCE_LABELS = {
    "official_monograph_preview": "공식 각조 공개 미리보기",
    "official_general_chapter_preview": "공식 일반시험법 공개 미리보기",
    "official_reference_standard_catalogue": "공식 표준품 카탈로그",
    "official_analytical_example": "공식 분석 예시",
}
_MATERIAL_LABELS = {"drug_substance": "원료의약품", "drug_product": "완제의약품", "general": "일반 자료"}
_ROLE_LABELS = {
    "degradation_product_context": "분해생성물 문맥의 언급",
    "reference_standard_mentioned": "표준품 이름의 언급",
    "example_peak_label": "분석 예시의 피크 표기",
}


def _text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    return value


def _nonempty(value: Any) -> bool:
    return bool(_text(value).strip())


def _value(value: Any) -> str:
    if _nonempty(value):
        return value
    if type(value) is int:
        return str(value)
    return "미기록"


def _safe_url(value: Any) -> str | None:
    if not _nonempty(value) or any(character.isspace() or ord(character) < 32 for character in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return None
    except (ValueError, UnicodeError):
        return None
    return value


def _record_ok(record: Any) -> bool:
    if not isinstance(record, Mapping):
        return False
    if (any(not _nonempty(record.get(field)) for field in
            ("record_id", "title", "publisher", "edition_label", "source_checked_on", "access_scope", "supported_claim"))
            or _text(record.get("pharmacopoeia")) not in _AUTHORITIES
            or _text(record.get("source_kind")) not in _SOURCE_LABELS or not _safe_url(record.get("url"))
            or record.get("limits") is not None or _text(record.get("requirement_status")) != "not_established"
            or record.get("monograph_fulltext_reviewed") is not False):
        return False
    scope = record.get("scope")
    if (not isinstance(scope, Mapping) or _text(scope.get("material")) not in _MATERIAL_LABELS
            or not _nonempty(scope.get("dosage_form"))):
        return False
    items, limits = record.get("impurities"), record.get("not_established")
    if (not isinstance(items, list) or not isinstance(limits, list)
            or any(not isinstance(value, str) or _text(value) != value for value in limits)):
        return False
    for item in items:
        if (not isinstance(item, Mapping) or not _nonempty(item.get("designation"))
                or _text(item.get("role")) not in _ROLE_LABELS
                or (item.get("chemical_identity") is not None and not _nonempty(item["chemical_identity"]))):
            return False
    return True


def _validate(report: Any):
    if not isinstance(report, Mapping) or _text(report.get("schema")) != _SCHEMA:
        return None
    binding = report.get("parent_binding")
    if not isinstance(binding, Mapping) or _text(binding.get("status")) not in _BINDING_LABELS:
        return None
    if (binding.get("identity_verified") is not False or report.get("monograph_fulltext_reviewed") is not False
            or _text(report.get("completeness")) != "not_established"
            or report.get("compliance_established") is not False
            or report.get("customer_impurity_presence_established") is not False):
        return None
    entries = report.get("pharmacopoeias")
    if not isinstance(entries, list) or len(entries) != len(_AUTHORITIES):
        return None
    by_id = {}
    for entry in entries:
        if not isinstance(entry, Mapping):
            return None
        identifier = _text(entry.get("id"))
        ids = entry.get("record_ids")
        if (identifier not in _AUTHORITIES or identifier in by_id or not _nonempty(entry.get("label"))
                or _text(entry.get("coverage_status")) not in _COVERAGE_LABELS
                or not isinstance(ids, list) or any(not _nonempty(value) for value in ids) or len(set(ids)) != len(ids)
                or entry.get("monograph_fulltext_reviewed") is not False
                or _text(entry.get("completeness")) != "not_established"):
            return None
        by_id[identifier] = entry
    raw_records = report.get("records")
    candidates = report.get("name_candidate_records")
    if not isinstance(raw_records, list) or not isinstance(candidates, list):
        return None
    # Name-only/conflicting payloads are never promoted, even if a caller
    # accidentally retains records from an earlier compound-bound snapshot.
    records = raw_records if binding["status"] in _BOUND else []
    for collection in (records, candidates):
        if any(not _record_ok(record) for record in collection):
            return None
        identifiers = [record["record_id"] for record in collection]
        if len(set(identifiers)) != len(identifiers):
            return None
    if binding["status"] in _BOUND:
        for identifier, entry in by_id.items():
            associated = [record["record_id"] for record in records if record["pharmacopoeia"] == identifier]
            if set(associated) != set(entry["record_ids"]):
                return None
    return {"binding": binding, "entries": by_id, "records": records, "candidates": candidates,
            "withheld": bool(raw_records) and not records}


def _render_reference_structures(record: Mapping[str, Any]):
    references = []
    seen = set()
    for item in record["impurities"]:
        reference = item.get("reference_structure")
        if (not _nonempty(item.get("chemical_identity")) or not isinstance(reference, Mapping)
                or reference.get("identity_verified") is not False or not _nonempty(reference.get("smiles"))
                or not _nonempty(reference.get("checked_on")) or not _nonempty(reference.get("scope"))
                or not _safe_url(reference.get("source_url"))):
            continue
        identifier = (item["chemical_identity"], reference["smiles"])
        if identifier not in seen:
            references.append((item["chemical_identity"], reference))
            seen.add(identifier)
    if not references:
        return
    with st.expander("명칭 연결 참고 구조", expanded=False, icon=":material/hub:"):
        st.caption("별도 명칭 연결 참고 구조 · 약전 표준품·고객 시료의 동일성·검출 확인 아님")
        from core.structure import canonical_molecule_from_smiles
        from presentation.molecule import render_molecule_svg

        for name, reference in references:
            molecule, _ = canonical_molecule_from_smiles(reference["smiles"])
            svg = render_molecule_svg(molecule, width=420, height=240) if molecule is not None else None
            st.markdown("**" + name + "**")
            if svg:
                st.image(svg, width="stretch", alt=name + "의 별도 참고 구조. 원자 강조와 고객 시료 검출 주장은 없습니다.")
            else:
                st.caption("참고 구조를 표시하지 못했습니다.")
            st.caption("참고 구조 출처 확인일 기록: " + reference["checked_on"])
            st.caption(reference["scope"])
            st.link_button("참고 구조 출처", reference["source_url"], icon=":material/open_in_new:")


def _render_record(record: Mapping[str, Any]):
    st.markdown("**" + record["title"] + "**")
    st.caption(_SOURCE_LABELS[record["source_kind"]] + " · 전체 각조 검토 아님")
    st.link_button("출처 원문 열기", record["url"], icon=":material/open_in_new:")
    scope = record["scope"]
    metadata = [
        {"항목": "발행처 기록", "자료 범위": record["publisher"]},
        {"항목": "자료의 물질 범위", "자료 범위": _MATERIAL_LABELS[scope["material"]]},
        {"항목": "자료의 제형 범위", "자료 범위": scope["dosage_form"]},
        {"항목": "판·발행 표기", "자료 범위": record["edition_label"]},
        {"항목": "인용 연도", "자료 범위": _value(record.get("citation_year"))},
        {"항목": "출처 확인일 기록", "자료 범위": record["source_checked_on"]},
        {"항목": "접근 범위 기록", "자료 범위": record["access_scope"]},
        {"항목": "각조 원문", "자료 범위": "미검토"},
        {"항목": "수치 기준", "자료 범위": "미적재 · 이 자료에서 확정하지 않음"},
        {"항목": "현행 판·수치 기준·적용 요구사항", "자료 범위": "미확정"},
    ]
    st.dataframe(pd.DataFrame(metadata), hide_index=True, width="stretch",
                 alt="선택된 공개 약전 자료의 원료·제형·판·접근 범위와 미확정 사항")
    st.write(record["supported_claim"])
    if record["impurities"]:
        st.markdown("**자료에 기재된 항목**")
        st.dataframe(pd.DataFrame([{"출처 표기": item["designation"], "언급의 역할": _ROLE_LABELS[item["role"]],
            "화학적 이름 기록": item["chemical_identity"] if item.get("chemical_identity") else "미확정"}
            for item in record["impurities"]]), hide_index=True, width="stretch",
            alt="선택된 자료의 표준품·문맥·예시 피크 표기. 필수 불순물 목록이나 검출 결과가 아닙니다.")
        st.caption("표준품 이름·피크 문자만으로 전체 필수 불순물 목록이나 화학적 동일성을 확정하지 않습니다.")
    _render_reference_structures(record)
    with st.expander("이 자료에서 확정하지 않은 사항", expanded=False):
        for limitation in record["not_established"]:
            st.caption(limitation)
        st.caption("수치 한도·약전 적합성·고객 시료의 불순물 존재는 이 공개 기록에서 판정하지 않습니다.")


def _render_candidates(candidates, selected_authority):
    candidates = [record for record in candidates if selected_authority == _ALL or record["pharmacopoeia"] == selected_authority]
    if not candidates:
        return
    with st.expander("이름 후보 자료 · 구조 미연결", expanded=False):
        st.caption("명칭으로만 찾은 후보입니다. 현재 입력 구조·제형의 약전 요구사항 근거로 사용하지 않습니다.")
        for record in candidates:
            st.markdown("**" + record["pharmacopoeia"] + " · " + record["title"] + "**")
            st.caption(_SOURCE_LABELS[record["source_kind"]] + " · " + record["edition_label"])
            st.link_button("이름 후보 원문 · " + record["record_id"], record["url"], icon=":material/open_in_new:")


def _render_authority_sources(report):
    sources = report.get("authority_sources")
    if not isinstance(sources, list) or not sources:
        return
    with st.expander("일반 공고·약전 안내", expanded=False):
        st.caption("고시 경로·안내는 현재 물질의 불순물 근거 또는 품목별 KP 요구사항 확인이 아닙니다.")
        for source in sources:
            if (not isinstance(source, Mapping) or source.get("compound_specific") is not False
                    or _text(source.get("source_kind")) != "official_authority_notice"
                    or not _nonempty(source.get("title")) or not _safe_url(source.get("url"))):
                st.caption("일반 공고 기록의 형식을 확인해야 합니다.")
                continue
            st.markdown("**" + source["title"] + "**")
            st.caption("공고일 기록: " + _value(source.get("notice_date")) + " · 접근 범위: " + _value(source.get("access_scope")))
            st.link_button("일반 공고 원문", source["url"], icon=":material/open_in_new:")
            for limitation in source.get("not_established", []) if isinstance(source.get("not_established"), list) else []:
                if _nonempty(limitation):
                    st.caption(limitation)


def render_pharmacopoeial_review(report: Any, *, key_prefix: str = "compendial") -> None:
    """Render source discovery and explicit gaps, never a pharmacopoeial verdict."""
    st.subheader("약전 불순물 자료")
    st.caption("공개 자료 범위 · 각조 원문·수치 기준·망라성·적합성 미확정")
    parsed = _validate(report)
    if parsed is None:
        st.session_state["pharmacopoeia_record"] = None
        st.info("약전 자료 기록 미확인 · 불순물 부재나 적합성 결과로 해석하지 않습니다.")
        return
    binding, entries, records = parsed["binding"], parsed["entries"], parsed["records"]
    if binding["status"] in {"mismatch", "name_only", "unavailable"}:
        st.warning(_BINDING_LABELS[binding["status"]])
    else:
        st.caption(_BINDING_LABELS[binding["status"]] + " · 앱의 자료 탐색용 연결이며 실물 동일성 검증 아님")
    if parsed["withheld"]:
        st.caption("구조 연결이 확정되지 않은 현재 물질 자료는 표시하지 않았습니다.")
    with st.container(horizontal=True, wrap=True, gap="small", key=key_prefix + ":coverage"):
        for identifier in _AUTHORITIES:
            entry = entries[identifier]
            count = sum(record["pharmacopoeia"] == identifier for record in records)
            with st.container(width=170, border=True):
                st.markdown("**" + identifier + "**")
                st.caption(_COVERAGE_LABELS[entry["coverage_status"]])
                st.caption(f"공개 기록 · {count}건")
                st.caption("각조 원문 미검토")
                portal = _safe_url(entry.get("official_portal_url"))
                if portal:
                    st.link_button("공식 포털 · " + identifier, portal, width="content", icon=":material/open_in_new:")
                else:
                    st.caption("공식 포털 주소 미기록")
    st.caption("건수는 현재 구조에 연결해 표시한 공개 출처 기록 수 · 불순물 수·전체 요구사항 수·위험 점수가 아닙니다.")
    options = [_ALL] + list(_AUTHORITIES)
    filter_key = "pharmacopoeia_filter"
    if filter_key in st.session_state and (not isinstance(st.session_state[filter_key], str) or st.session_state[filter_key] not in options):
        del st.session_state[filter_key]
    selected_authority = st.selectbox("약전 선택", options,
        format_func=lambda identifier: "전체 약전" if identifier == _ALL else identifier,
        key=filter_key)
    filtered = [record for record in records if selected_authority == _ALL or record["pharmacopoeia"] == selected_authority]
    if filtered:
        by_id = {record["record_id"]: record for record in filtered}
        input_context = report.get("input") if isinstance(report.get("input"), Mapping) else {}
        context = {
            "input": [_text(input_context.get(field)) for field in
                      ("compound_name", "canonical_smiles", "graph_fingerprint", "dosage_form")],
            "binding": [_text(binding.get(field)) for field in ("status", "parent_id")],
            "authority": selected_authority,
            "records": [[record["record_id"], record["title"]] for record in filtered],
            "catalogue_fingerprint": _text(report.get("catalogue_fingerprint")),
        }
        revision = hashlib.sha256(json.dumps(context, ensure_ascii=True, sort_keys=True).encode()).hexdigest()[:20]
        # A stable key with changing options can leave the native frontend's
        # displayed label behind the returned value. Remount on scope/option
        # changes while keeping same-scope reruns and record IDs stable.
        record_key = f"pharmacopoeia_record:{key_prefix}:{revision}"
        if record_key in st.session_state and (not isinstance(st.session_state[record_key], str) or st.session_state[record_key] not in by_id):
            del st.session_state[record_key]
        selected = st.selectbox("공개 기록 선택", list(by_id),
            format_func=lambda identifier: by_id[identifier]["pharmacopoeia"] + " · " + by_id[identifier]["title"], key=record_key)
        st.session_state["pharmacopoeia_record"] = selected
        _render_record(by_id[selected])
    elif binding["status"] in _BOUND:
        st.session_state["pharmacopoeia_record"] = None
        st.info("선택 범위의 품목별 공개 기록이 아직 적재되지 않았습니다. 약전 미수재나 불순물 부재를 뜻하지 않습니다.")
    else:
        st.session_state["pharmacopoeia_record"] = None
        st.info("현재 구조에 연결된 공개 기록을 표시할 수 없습니다. 약전 미수재나 불순물 부재를 뜻하지 않습니다.")
    _render_candidates(parsed["candidates"], selected_authority)
    _render_authority_sources(report)
    with st.expander("입력 연결·자료 범위", expanded=False):
        st.caption("각 약전·원료·제형·인용 연도·유효 판은 서로 구분해야 합니다.")
        snapshot = {field: report.get(field) for field in
            ("schema", "catalogue_version", "catalogue_fingerprint", "source_checked_on", "automatic_live_search", "input", "parent_binding")}
        try:
            payload = json.dumps(snapshot, ensure_ascii=True, allow_nan=False)
        except (TypeError, ValueError, OverflowError):
            st.caption("입력 연결 기록의 JSON 형식을 확인해야 합니다.")
        else:
            st.json(payload, expanded=False)
        for limitation in report.get("limits", []) if isinstance(report.get("limits"), list) else []:
            if _nonempty(limitation):
                st.caption(limitation)
