"""Scoped public-source review; no monograph requirements or compliance claims."""
from __future__ import annotations

from presentation.i18n import selectbox as localized_selectbox
from collections.abc import Mapping
import hashlib
import json
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st

from presentation.i18n import t
from presentation.impurity_translations import curated_text, source_text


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
_LABEL_EN = {
    "입력명·등록 구조 연결": "Input name and registered graph linked",
    "등록 구조 연결 · 입력명 별도 확인": "Registered graph linked · input name requires separate review",
    "이름 후보만 확인 · 구조 미연결": "Name-only candidate · graph not linked",
    "이름·구조 불일치 · 자료 연결 보류": "Name/graph mismatch · source linkage withheld",
    "연결된 공개 기록 미확인": "Linked public records not confirmed",
    "입력 구조·연결 점검 불가": "Input graph/linkage check unavailable",
    "공개 기록 범위만 확보": "Public records only",
    "품목별 공개 기록 미적재": "Product-specific public records not loaded",
    "이름·구조 충돌로 보류": "Withheld due to name/graph conflict",
    "구조 연결 미확인": "Graph linkage not confirmed",
    "공식 각조 공개 미리보기": "Official public monograph preview",
    "공식 일반시험법 공개 미리보기": "Official public general-chapter preview",
    "공식 표준품 카탈로그": "Official reference-standard catalogue",
    "공식 분석 예시": "Official analytical example",
    "원료의약품": "Drug substance", "완제의약품": "Drug product", "일반 자료": "General material",
    "분해생성물 문맥의 언급": "Mentioned in degradation-product context",
    "표준품 이름의 언급": "Reference-standard name mentioned",
    "분석 예시의 피크 표기": "Peak label in an analytical example",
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


def _nonempty(value: Any) -> bool:
    return bool(_text(value).strip())


def _value(value: Any) -> str:
    if _nonempty(value):
        return value
    if type(value) is int:
        return str(value)
    return t("미기록", "Not recorded")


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
    with st.expander(t('명칭 연결 참고 구조', 'Name-linked reference structures'), expanded=False, icon=":material/hub:"):
        st.caption(t('별도 명칭 연결 참고 구조 · 약전 표준품·고객 시료의 동일성·검출 확인 아님', 'Separate name-linked reference structures · not verification of pharmacopoeial standards, customer-material identity or detection'))
        from core.structure import canonical_molecule_from_smiles
        from presentation.molecule import render_molecule_svg

        for name, reference in references:
            molecule, _ = canonical_molecule_from_smiles(reference["smiles"])
            svg = render_molecule_svg(molecule, width=420, height=240) if molecule is not None else None
            st.markdown("**" + name + "**")
            if svg:
                st.image(svg, width="stretch", alt=t("{name}의 별도 참고 구조. 원자 강조와 고객 시료 검출 주장은 없습니다.", "Separate reference structure for {name}. No atom highlights or customer-sample detection claims.", name=name))
            else:
                st.caption(t('참고 구조를 표시하지 못했습니다.', 'The reference structure could not be displayed.'))
            st.caption(t("참고 구조 출처 확인일 기록: {date}", "Recorded reference-source check date: {date}", date=reference["checked_on"]))
            st.caption(reference["scope"])
            st.link_button(t('참고 구조 출처', 'Reference-structure source'), reference["source_url"], icon=":material/open_in_new:")


def _render_record(record: Mapping[str, Any]):
    st.markdown("**" + source_text(record, "title") + "**")
    st.caption(_label(_SOURCE_LABELS[record["source_kind"]]) + t(' · 전체 각조 검토 아님', ' · full monograph not reviewed'))
    st.link_button(t('출처 원문 열기', 'Open original source'), record["url"], icon=":material/open_in_new:")
    scope = record["scope"]
    metadata = [
        {t('항목', 'Field'): t('발행처 기록', 'Publisher record'), t('자료 범위', 'Source scope'): source_text(record, "publisher")},
        {t('항목', 'Field'): t('자료의 물질 범위', 'Material scope'), t('자료 범위', 'Source scope'): _label(_MATERIAL_LABELS[scope["material"]])},
        {t('항목', 'Field'): t('자료의 제형 범위', 'Dosage-form scope'), t('자료 범위', 'Source scope'): source_text(record, "scope.dosage_form")},
        {t('항목', 'Field'): t('판·발행 표기', 'Edition/publication label'), t('자료 범위', 'Source scope'): source_text(record, "edition_label")},
        {t('항목', 'Field'): t('인용 연도', 'Citation year'), t('자료 범위', 'Source scope'): _value(record.get("citation_year"))},
        {t('항목', 'Field'): t('출처 확인일 기록', 'Recorded source-check date'), t('자료 범위', 'Source scope'): record["source_checked_on"]},
        {t('항목', 'Field'): t('접근 범위 기록', 'Access-scope record'), t('자료 범위', 'Source scope'): record["access_scope"]},
        {t('항목', 'Field'): t('각조 원문', 'Full monograph'), t('자료 범위', 'Source scope'): t('미검토', 'Not reviewed')},
        {t('항목', 'Field'): t('수치 기준', 'Numerical limits'), t('자료 범위', 'Source scope'): t('미적재 · 이 자료에서 확정하지 않음', 'Not loaded · not established from this source')},
        {t('항목', 'Field'): t('현행 판·수치 기준·적용 요구사항', 'Current edition, numerical limits and applicable requirements'), t('자료 범위', 'Source scope'): t('미확정', 'Not established')},
    ]
    st.dataframe(pd.DataFrame(metadata), hide_index=True, width="stretch",
                 alt=t('선택된 공개 약전 자료의 원료·제형·판·접근 범위와 미확정 사항', 'Material, dosage-form, edition and access scope, and unresolved matters for the selected public pharmacopoeial source'))
    st.write(source_text(record, "supported_claim"))
    if record["impurities"]:
        st.markdown(t('**자료에 기재된 항목**', '**Items mentioned in the source**'))
        st.dataframe(pd.DataFrame([{t('출처 표기', 'Source designation'): item["designation"], t('언급의 역할', 'Role in the source'): _label(_ROLE_LABELS[item["role"]]),
            t('화학적 이름 기록', 'Recorded chemical name'): item["chemical_identity"] if item.get("chemical_identity") else t('미확정', 'Not established')}
            for item in record["impurities"]]), hide_index=True, width="stretch",
            alt=t('선택된 자료의 표준품·문맥·예시 피크 표기. 필수 불순물 목록이나 검출 결과가 아닙니다.', 'Reference-standard, contextual and example-peak designations in the selected source. These are not a required impurity inventory or detection results.'))
        st.caption(t('표준품 이름·피크 문자만으로 전체 필수 불순물 목록이나 화학적 동일성을 확정하지 않습니다.', 'Reference-standard names and peak letters alone do not establish a complete required impurity inventory or chemical identity.'))
    _render_reference_structures(record)
    with st.expander(t('이 자료에서 확정하지 않은 사항', 'What this source does not establish'), expanded=False):
        for limitation in record["not_established"]:
            st.caption(source_text(record, "not_established", limitation))
        st.caption(t('수치 한도·약전 적합성·고객 시료의 불순물 존재는 이 공개 기록에서 판정하지 않습니다.', 'These public records do not establish numerical limits, pharmacopoeial compliance or impurity presence in customer samples.'))


def _render_candidates(candidates, selected_authority):
    candidates = [record for record in candidates if selected_authority == _ALL or record["pharmacopoeia"] == selected_authority]
    if not candidates:
        return
    with st.expander(t('이름 후보 자료 · 구조 미연결', 'Name-only candidates · graph not linked'), expanded=False):
        st.caption(t('명칭으로만 찾은 후보입니다. 현재 입력 구조·제형의 약전 요구사항 근거로 사용하지 않습니다.', 'These candidates were found by name only. They are not evidence of requirements for the current graph or dosage form.'))
        for record in candidates:
            st.markdown("**" + record["pharmacopoeia"] + " · " + record["title"] + "**")
            st.caption(_label(_SOURCE_LABELS[record["source_kind"]]) + " · " + source_text(record, "edition_label"))
            st.link_button(t("이름 후보 원문 · {id}", "Open name-only candidate · {id}", id=record["record_id"]), record["url"], icon=":material/open_in_new:")


def _render_authority_sources(report):
    sources = report.get("authority_sources")
    if not isinstance(sources, list) or not sources:
        return
    with st.expander(t('일반 공고·약전 안내', 'General notices and pharmacopoeial guidance'), expanded=False):
        st.caption(t('고시 경로·안내는 현재 물질의 불순물 근거 또는 품목별 KP 요구사항 확인이 아닙니다.', 'Notice links and general guidance do not establish impurity evidence or product-specific KP requirements for the current substance.'))
        for source in sources:
            if (not isinstance(source, Mapping) or source.get("compound_specific") is not False
                    or _text(source.get("source_kind")) != "official_authority_notice"
                    or not _nonempty(source.get("title")) or not _safe_url(source.get("url"))):
                st.caption(t('일반 공고 기록의 형식을 확인해야 합니다.', 'The general-notice record format needs review.'))
                continue
            st.markdown("**" + source_text(source, "title") + "**")
            st.caption(t("공고일 기록: {date} · 접근 범위: {scope}", "Recorded notice date: {date} · access scope: {scope}", date=_value(source.get("notice_date")), scope=source_text(source, "access_scope")))
            st.link_button(t('일반 공고 원문', 'Open general notice'), source["url"], icon=":material/open_in_new:")
            for limitation in source.get("not_established", []) if isinstance(source.get("not_established"), list) else []:
                if _nonempty(limitation):
                    st.caption(source_text(source, "not_established", limitation))


def render_pharmacopoeial_review(report: Any, *, key_prefix: str = "compendial") -> None:
    """Render source discovery and explicit gaps, never a pharmacopoeial verdict."""
    st.subheader(t('약전 불순물 자료', 'Pharmacopoeial impurity sources'))
    st.caption(t('공개 자료 범위 · 각조 원문·수치 기준·망라성·적합성 미확정', 'Public-source scope only · full monographs, numerical limits, completeness and compliance not established'))
    parsed = _validate(report)
    if parsed is None:
        st.session_state["pharmacopoeia_record"] = None
        st.info(t('약전 자료 기록 미확인 · 불순물 부재나 적합성 결과로 해석하지 않습니다.', 'Pharmacopoeial source records not confirmed · do not interpret this as impurity absence or compliance.'))
        return
    binding, entries, records = parsed["binding"], parsed["entries"], parsed["records"]
    if binding["status"] in {"mismatch", "name_only", "unavailable"}:
        st.warning(_label(_BINDING_LABELS[binding["status"]]))
    else:
        st.caption(_label(_BINDING_LABELS[binding["status"]]) + t(' · 앱의 자료 탐색용 연결이며 실물 동일성 검증 아님', ' · linkage for source discovery, not verification of material identity'))
    if parsed["withheld"]:
        st.caption(t('구조 연결이 확정되지 않은 현재 물질 자료는 표시하지 않았습니다.', 'Records without confirmed linkage to the current graph are withheld.'))
    with st.container(horizontal=True, wrap=True, gap="small", key=key_prefix + ":coverage"):
        for identifier in _AUTHORITIES:
            entry = entries[identifier]
            count = sum(record["pharmacopoeia"] == identifier for record in records)
            with st.container(width=170, border=True):
                st.markdown("**" + identifier + "**")
                st.caption(_label(_COVERAGE_LABELS[entry["coverage_status"]]))
                st.caption(t("공개 기록 · {count}건", "Public records · {count}", count=count))
                st.caption(t('각조 원문 미검토', 'Full monograph not reviewed'))
                portal = _safe_url(entry.get("official_portal_url"))
                if portal:
                    st.link_button(t("공식 포털 · {id}", "Official portal · {id}", id=identifier), portal, width="content", icon=":material/open_in_new:")
                else:
                    st.caption(t('공식 포털 주소 미기록', 'Official portal URL not recorded'))
    st.caption(t('건수는 현재 구조에 연결해 표시한 공개 출처 기록 수 · 불순물 수·전체 요구사항 수·위험 점수가 아닙니다.', 'Counts describe public source records linked to the current graph, not impurities, all applicable requirements or risk scores.'))
    options = [_ALL] + list(_AUTHORITIES)
    filter_key = "pharmacopoeia_filter"
    if filter_key in st.session_state and (not isinstance(st.session_state[filter_key], str) or st.session_state[filter_key] not in options):
        del st.session_state[filter_key]
    authority_labels = {identifier: t('전체 약전', 'All pharmacopoeias') if identifier == _ALL else identifier for identifier in options}
    selected_authority = localized_selectbox(t('약전 선택', 'Select pharmacopoeia'), options,
        format_func=lambda identifier: authority_labels[identifier],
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
        selected = localized_selectbox(t('공개 기록 선택', 'Select public source record'), list(by_id),
            format_func=lambda identifier: by_id[identifier]["pharmacopoeia"] + " · " + by_id[identifier]["title"], key=record_key)
        st.session_state["pharmacopoeia_record"] = selected
        _render_record(by_id[selected])
    elif binding["status"] in _BOUND:
        st.session_state["pharmacopoeia_record"] = None
        st.info(t('선택 범위의 품목별 공개 기록이 아직 적재되지 않았습니다. 약전 미수재나 불순물 부재를 뜻하지 않습니다.', 'Product-specific public records have not been loaded for this scope. This does not establish absence from a pharmacopoeia or absence of impurities.'))
    else:
        st.session_state["pharmacopoeia_record"] = None
        st.info(t('현재 구조에 연결된 공개 기록을 표시할 수 없습니다. 약전 미수재나 불순물 부재를 뜻하지 않습니다.', 'Public records linked to the current graph cannot be displayed. This does not establish absence from a pharmacopoeia or absence of impurities.'))
    _render_candidates(parsed["candidates"], selected_authority)
    _render_authority_sources(report)
    with st.expander(t('입력 연결·자료 범위', 'Input linkage and source scope'), expanded=False):
        st.caption(t('각 약전·원료·제형·인용 연도·유효 판은 서로 구분해야 합니다.', 'Distinguish each pharmacopoeia, material, dosage form, citation year and applicable edition.'))
        snapshot = {field: report.get(field) for field in
            ("schema", "catalogue_version", "catalogue_fingerprint", "source_checked_on", "automatic_live_search", "input", "parent_binding")}
        try:
            payload = json.dumps(snapshot, ensure_ascii=True, allow_nan=False)
        except (TypeError, ValueError, OverflowError):
            st.caption(t('입력 연결 기록의 JSON 형식을 확인해야 합니다.', 'Review the JSON format of the input-linkage record.'))
        else:
            st.json(payload, expanded=False)
        for limitation in report.get("limits", []) if isinstance(report.get("limits"), list) else []:
            if _nonempty(limitation):
                st.caption(curated_text(limitation))
