"""Explicit candidate selection and source records, never identity confirmation."""
from __future__ import annotations

from presentation.i18n import selectbox as localized_selectbox
import copy
import hashlib
from html import escape
import json

import pandas as pd
import streamlit as st

from .i18n import t
from .structure_translations import display_text

from core import identity
from core.structure import canonical_molecule_from_smiles
from .molecule import render_molecule_svg
from .validation_scope import render_source_quality_issues


_SEARCH_TYPES = {"name": "이름·별칭·CAS", "cid": "PubChem CID", "smiles": "SMILES"}


def _lookup_view(attempts):
    """Localize an authored log view without modifying the lookup record."""
    frame = pd.DataFrame(attempts).copy()
    labels = {
        "provider": t("제공처", "Provider"), "method": t("조회 방법", "Method"),
        "operation": t("조회 작업", "Operation"), "request_url": t("요청 URL", "Request URL"),
        "parameters": t("요청 매개변수", "Parameters"), "attempted_at_utc": t("조회 시각 UTC", "Attempted at (UTC)"),
        "status": t("조회 상태", "Lookup status"), "http_status": t("HTTP 상태", "HTTP status"),
        "error_code": t("오류 코드", "Error code"), "matched_cid_count": t("일치 CID 수", "Matched CID count"),
        "returned_cid_count": t("반환 CID 수", "Returned CID count"),
    }
    states = {
        "not_performed": t("미수행", "Not performed"), "ok": t("조회 완료", "Retrieved"),
        "dependency_unavailable": t("필요 기능 없음", "Dependency unavailable"),
        "network_error": t("네트워크 오류", "Network error"), "malformed_response": t("응답 형식 오류", "Malformed response"),
        "no_results": t("조회 후보 없음", "No results"), "http_error": t("HTTP 오류", "HTTP error"),
    }
    operations = {
        "name_to_cids": t("이름으로 CID 조회", "Name-to-CID lookup"),
        "cid_properties": t("CID 속성 조회", "CID property lookup"),
        "legacy_property_compatibility_retry": t("이전 속성 호환 조회 재시도", "Legacy property compatibility retry"),
    }
    for field, mapping in (("status", states), ("operation", operations)):
        if field in frame:
            frame[field] = frame[field].map(lambda value: mapping.get(value, value) if isinstance(value, str) else value)
    return frame.rename(columns=labels).astype(str)


def _source_label(candidate):
    return {"local_illustrative": t('로컬 구조 예시 · 출처 미검증', 'Local structure example · source unverified'), "local_library": t('기존 로컬 참조 · 출처 미검증', 'Existing local reference · source unverified'),
            "pubchem": t('PubChem에서 조회한 후보', 'Candidate retrieved from PubChem'), "submitted": t('사용자가 입력한 구조', 'User-entered structure')}.get(candidate.get("source_kind"), str(candidate.get("source") or t('출처 미기록', 'Source not recorded')))


def _candidate_label(candidate):
    source = {"local_illustrative": t('로컬 예시', 'Local example'), "local_library": t('미검증 로컬 참조', 'Unverified local reference'),
              "pubchem": "PubChem", "submitted": t('입력 구조', 'Entered structure')}.get(candidate.get("source_kind"), t('출처 후보', 'Source candidate'))
    suffix = " · CID " + str(candidate["cid"]) if candidate.get("cid") else ""
    return str(candidate.get("label") or candidate.get("name") or t('구조 후보', 'Structure candidate')) + " · " + source + suffix


def render_structure_search(default_query="", *, project_id=""):
    """Return a candidate only after an explicit apply action."""
    st.caption(t('이름·식별자로 후보를 찾고, 구조와 출처를 비교한 뒤 선택하세요.', 'Find candidates by name or identifier, then compare structures and sources before selecting.'))
    left, right = st.columns([1, 2.4])
    search_labels = {value: display_text(label) for value, label in _SEARCH_TYPES.items()}
    with left:
        query_type = localized_selectbox(t('검색 방식', 'Search by'), list(_SEARCH_TYPES), format_func=search_labels.__getitem__,
                                  key="structure_search_type")
    with right:
        query = st.text_input(t('검색어', 'Query'), value=default_query, key="structure_search_query",
                              placeholder="acetaminophen · caffeine · aspirin",
                              help=t('이름·별칭은 로컬 예시와 PubChem 후보 검색에 사용합니다. 이름 일치만으로 동일성을 확인하지 않습니다.', 'Names and aliases search local examples and PubChem candidates. A name match does not verify identity.'))
    digest = hashlib.sha256((query_type + "\0" + query).encode("utf-8")).hexdigest()
    allow_external = st.checkbox(t('이 검색어를 PubChem에 전송하도록 허용', 'Allow this query to be sent to PubChem'), value=False,
                                  key="structure_external_consent:" + digest,
                                  disabled=query_type == "smiles")
    if st.button(t('후보 검색', 'Search candidates'), key="sar_name_lookup", icon=":material/search:", width="stretch"):
        with st.spinner(t('구조 후보와 출처를 찾는 중...', 'Finding structure candidates and sources...')):
            report = identity.search_compounds(query, query_type=query_type, allow_external=allow_external)
        st.session_state.structure_search_report = copy.deepcopy(report)
        st.session_state.structure_search_binding = (project_id, query_type, query)
    report = st.session_state.get("structure_search_report")
    if not isinstance(report, dict):
        st.caption(t('로컬 예시 검색은 외부 전송 없이 사용할 수 있습니다. 광범위한 검색에는 PubChem 전송 허용이 필요합니다.', 'Local examples can be searched without external transmission. Broader searches require permission to query PubChem.'))
        return None
    if report.get("lookup_review_version") != identity.LOOKUP_REVIEW_VERSION:
        st.warning(t('후보 정책이 갱신되어 이전 검색 결과의 선택을 보류했습니다. 다시 검색해 주세요.',
                     'Candidate review policy changed. Selection from the older search is withheld; search again.'))
        return None
    if st.session_state.get("structure_search_binding") != (project_id, query_type, query):
        st.caption(t('검색 조건이 바뀌었습니다. 다시 검색하면 현재 조건의 후보를 볼 수 있습니다.', 'Search settings changed. Search again to see candidates for the current query.'))
        return None
    render_source_quality_issues(report, key_prefix="lookup")
    candidates = report.get("candidates") or []
    if not candidates:
        status = report.get("status")
        messages = {
            "consent_required": t('로컬 후보가 없습니다. PubChem 검색은 위 전송 허용을 선택한 뒤 실행하세요.', 'No local candidates. Enable the permission above to search PubChem.'),
            "no_results": t('조회한 범위에서 후보를 찾지 못했습니다. 다른 이름·CID 또는 SMILES로 검색하세요.', 'No candidates were found within the searched scope. Try another name, CID or SMILES.'),
            "invalid_query": t('검색 방식과 입력 형식을 확인하세요.', 'Check the search mode and input format.'),
            "lookup_error": t('외부 조회를 완료하지 못했습니다. 조회 기록에서 원인을 확인하세요.', 'External lookup did not complete. Check the lookup log for details.'),
            "dependency_unavailable": t('구조 처리에 필요한 기능을 사용할 수 없습니다.', 'Required structure-processing capabilities are unavailable.'),
        }
        st.info(messages.get(status, t('후보를 표시할 수 없습니다. 조회 기록을 확인하세요.', 'Candidates cannot be displayed. Check the lookup log.')))
    else:
        st.caption(t("후보 {count}개 · 이름 일치·데이터베이스 수록은 물질 동일성의 확인이 아닙니다.",
                     "{count} candidates · a name match or database listing does not verify identity.", count=len(candidates)))
        if report.get("status") == "partial_results":
            st.warning(t('일부 조회·구조 처리를 완료하지 못했습니다. 표시된 후보와 조회 기록의 범위를 함께 확인하세요.', 'Some lookups or structure processing did not complete. Review the displayed candidates together with the lookup scope.'))
        candidate_labels = {index: _candidate_label(candidate) for index, candidate in enumerate(candidates)}
        selected = localized_selectbox(t('비교할 구조 후보', 'Structure candidate to compare'), range(len(candidates)),
            format_func=candidate_labels.__getitem__,
            key="structure_search_candidate:" + digest)
        candidate = candidates[selected]
        mol, audit = canonical_molecule_from_smiles(candidate.get("smiles"))
        _, provider_audit = canonical_molecule_from_smiles(candidate.get("raw_provider_smiles"))
        recorded_audit = candidate.get("structure_audit") or {}
        bound = bool(candidate.get("lookup_review_version") == identity.LOOKUP_REVIEW_VERSION
                     and isinstance(candidate.get("provenance"), dict)
                     and candidate["provenance"].get("lookup_review_version") == identity.LOOKUP_REVIEW_VERSION
                     and mol is not None and audit["canonical_smiles"] == candidate.get("canonical_smiles")
                     and audit["graph_fingerprint"] == recorded_audit.get("graph_fingerprint")
                     and provider_audit["status"] == "passed"
                     and provider_audit["canonical_smiles"] == audit["canonical_smiles"]
                     and provider_audit["input_sha256"] == recorded_audit.get("input_sha256"))
        if bound:
            preview, detail = st.columns([1, 1.3])
            with preview:
                svg = render_molecule_svg(mol, width=500, height=230)
                if svg:
                    st.markdown('<div class="tg-search-preview">' + svg + '</div>', unsafe_allow_html=True)
                else:
                    st.warning(t('후보 구조의 그림을 표시하지 못했습니다.', 'The candidate structure drawing could not be displayed.'))
            with detail:
                st.markdown("**" + str(candidate.get("name", t('구조 후보', 'Structure candidate'))) + "**")
                summary = audit["summary"]
                st.caption(t("{formula} · 연결 성분 {fragments} · 전하 {charge}",
                             "{formula} · fragments {fragments} · charge {charge}",
                             formula=summary["formula"], fragments=summary["fragment_count"], charge=f'{summary["formal_charge"]:+d}'))
                st.caption(_source_label(candidate))
                if candidate.get("cid"):
                    st.caption("PubChem CID " + str(candidate["cid"]))
                if candidate.get("source_url"):
                    st.link_button(t('후보 출처 열기', 'Open candidate source'), candidate["source_url"], icon=":material/open_in_new:")
            st.code(audit["canonical_smiles"], language="text")
            if candidate.get("provider_smiles_field") == "ConnectivitySMILES":
                st.warning(t('이 후보는 연결 정보만 제공되었습니다. 입체·동위원소 정보가 보존된 구조로 해석하지 말고 원문을 확인하세요.', 'Only connectivity was supplied for this candidate. Check the source; preservation of stereo and isotope information is not established.'))
            if audit["summary"]["unspecified_stereo_count"]:
                st.warning(t('미지정 입체 요소가 있습니다. 사용할 염형·이성질체와 원문 구조를 확인한 뒤 선택하세요.', 'Some stereochemical elements are unspecified. Check the intended salt, isomer and source structure before selecting.'))
            if report.get("truncated"):
                st.caption(t('후보 수를 제한해 표시했습니다. 표시 범위가 전체 검색 결과를 뜻하지 않습니다.', 'The displayed candidate count is limited and does not represent all search results.'))
            if st.button(t('이 구조를 선택해 분석', 'Select this structure and analyse'), key="structure_candidate_apply", type="primary",
                         icon=":material/check_circle:", width="stretch"):
                return copy.deepcopy(candidate)
        else:
            st.warning(t('후보의 원본 구조와 처리 기록이 일치하지 않아 선택을 보류했습니다.', 'Selection is withheld because the original candidate structure and processing record do not match.'))
    with st.expander(t('검색 출처·조회 상태', 'Search sources and lookup status'), icon=":material/travel_explore:"):
        attempts = report.get("lookup_attempts")
        if isinstance(attempts, list) and attempts:
            st.dataframe(_lookup_view(attempts), hide_index=True, width="stretch",
                         alt=t('실제로 수행한 구조 후보 조회의 출처와 상태', 'Sources and statuses of the structure-candidate lookups actually performed'))
        for message in report.get("uncertainty", []):
            st.caption(display_text(str(message)))
        st.json(report, expanded=False)
    return None


def render_structure_origin(origin):
    """Show only an already graph-bound assessment origin supplied by caller."""
    with st.expander(t('구조의 출처·선택 근거', 'Structure source and selection basis'), icon=":material/link:"):
        if not isinstance(origin, dict):
            st.info(t('이 결과에는 구조 출처 기록이 없습니다. 물질 동일성이 확인된 것으로 해석하지 않습니다.', 'This result has no structure-source record. Identity has not been verified.'))
            return
        kind = origin.get("kind")
        candidate = origin.get("candidate") or {}
        source = _source_label(candidate) if kind == "search_candidate" else t('사용자 입력 SMILES', 'User-entered SMILES')
        st.html('<div class="tg-origin"><span>' + escape(t("구조 출처", "STRUCTURE SOURCE")) + '</span><strong>' + escape(str(source)) + '</strong></div>')
        st.caption(t('선택·입력 경로의 기록 · 물질 동일성·순도·공인 표준품의 확인 아님', 'Selection/input history; not verification of identity, purity or an official reference standard'))
        rows = [
            {t('항목', 'Item'): t('구조 입력 경로', 'Structure input route'), t('기록', 'Record'): t('검색 후보 선택', 'Search candidate selected') if kind == "search_candidate" else t('직접 입력', 'Direct input')},
            {t('항목', 'Item'): t('분석 표시 이름', 'Analysis display name'), t('기록', 'Record'): str(origin.get("compound_name", ""))},
            {t('항목', 'Item'): t('분석 입력 SHA-256', 'Analysis input SHA-256'), t('기록', 'Record'): str(origin.get("input_sha256", t('미기록', 'Not recorded')))},
        ]
        if candidate:
            rows += [{t('항목', 'Item'): label, t('기록', 'Record'): str(candidate[field])}
                     for field, label in (("query", t('검색어', 'Query')), ("name", t('선택한 후보 이름', 'Selected candidate name')),
                         ("cid", "PubChem CID"), ("inchikey", t('InChIKey 기록', 'Recorded InChIKey')),
                         ("fetched_at_utc", t('외부 조회 시각 UTC', 'External lookup time (UTC)'))) if candidate.get(field)]
            match_type = {"exact_name": t('이름 일치', 'Name match'), "exact_alias": t('별칭 일치', 'Alias match'), "partial_name": t('부분 이름 일치', 'Partial name match'),
                          "partial_alias": t('부분 별칭 일치', 'Partial alias match'), "cid_property_lookup": t('CID 조회', 'CID lookup'),
                          "pubchem_complete_name_match": t('PubChem 이름 조회', 'PubChem name lookup'), "strict_local_smiles_processing": t('입력 SMILES 처리', 'Entered SMILES processing')}.get(candidate.get("match_type"))
            if match_type:
                rows.append({t('항목', 'Item'): t('검색 일치 방식', 'Search match type'), t('기록', 'Record'): match_type})
            if candidate.get("source_url"):
                st.link_button(t('선택한 구조의 출처', 'Source of the selected structure'), candidate["source_url"], icon=":material/open_in_new:")
            if candidate.get("structure_scope") == "connectivity_only":
                st.warning(t('연결 정보만 제공된 후보 · 입체·동위원소 정보의 보존은 확인되지 않았습니다.', 'Connectivity-only candidate · preservation of stereo/isotope information is unconfirmed.'))
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     alt=t('분석에 사용한 구조의 입력 경로와 선택한 출처 후보 기록', 'Input route and selected source-candidate records for the analysed structure'))
        st.caption(t('약전·불순물 참고자료는 입력 이름을 기준으로 찾은 미검증 참조입니다. 구조 출처나 동일성의 증명으로 대체하지 않습니다.', 'Pharmacopoeial and impurity references are unverified leads found using the entered name. They do not establish structure provenance or identity.'))
        with st.expander(t('원문 출처·불확실성 기록', 'Original source and uncertainty record'), icon=":material/code:"):
            for message in candidate.get("uncertainty", []):
                st.caption(display_text(str(message)))
            st.json(origin, expanded=False)
        st.download_button(t('구조 출처 JSON', 'Structure source JSON'), json.dumps(origin, ensure_ascii=True, indent=2),
                           "toxiguard-structure-origin.json", "application/json", key="structure_origin_download",
                           icon=":material/download:")
