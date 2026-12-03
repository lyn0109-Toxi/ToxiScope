"""Explicit candidate selection and source records, never identity confirmation."""
from __future__ import annotations

import copy
import hashlib
from html import escape
import json

import pandas as pd
import streamlit as st

from core import identity
from core.structure import canonical_molecule_from_smiles
from .molecule import render_molecule_svg


_SEARCH_TYPES = {"name": "이름·별칭·CAS", "cid": "PubChem CID", "smiles": "SMILES"}


def _source_label(candidate):
    return {"local_illustrative": "로컬 구조 예시 · 출처 미검증", "local_library": "기존 로컬 참조 · 출처 미검증",
            "pubchem": "PubChem에서 조회한 후보", "submitted": "사용자가 입력한 구조"}.get(candidate.get("source_kind"), str(candidate.get("source") or "출처 미기록"))


def _candidate_label(candidate):
    source = {"local_illustrative": "로컬 예시", "local_library": "미검증 로컬 참조",
              "pubchem": "PubChem", "submitted": "입력 구조"}.get(candidate.get("source_kind"), "출처 후보")
    suffix = " · CID " + str(candidate["cid"]) if candidate.get("cid") else ""
    return str(candidate.get("label") or candidate.get("name") or "구조 후보") + " · " + source + suffix


def render_structure_search(default_query="", *, project_id=""):
    """Return a candidate only after an explicit apply action."""
    st.caption("이름·식별자로 후보를 찾고, 구조와 출처를 비교한 뒤 선택하세요.")
    left, right = st.columns([1, 2.4])
    with left:
        query_type = st.selectbox("검색 방식", list(_SEARCH_TYPES), format_func=lambda value: _SEARCH_TYPES[value],
                                  key="structure_search_type")
    with right:
        query = st.text_input("검색어", value=default_query, key="structure_search_query",
                              placeholder="acetaminophen · caffeine · aspirin",
                              help="이름·별칭은 로컬 예시와 PubChem 후보 검색에 사용합니다. 이름 일치만으로 동일성을 확인하지 않습니다.")
    digest = hashlib.sha256((query_type + "\0" + query).encode("utf-8")).hexdigest()
    allow_external = st.checkbox("이 검색어를 PubChem에 전송하도록 허용", value=False,
                                  key="structure_external_consent:" + digest,
                                  disabled=query_type == "smiles")
    if st.button("후보 검색", key="sar_name_lookup", icon=":material/search:", width="stretch"):
        with st.spinner("구조 후보와 출처를 찾는 중..."):
            report = identity.search_compounds(query, query_type=query_type, allow_external=allow_external)
        st.session_state.structure_search_report = copy.deepcopy(report)
        st.session_state.structure_search_binding = (project_id, query_type, query)
    report = st.session_state.get("structure_search_report")
    if not isinstance(report, dict):
        st.caption("로컬 예시 검색은 외부 전송 없이 사용할 수 있습니다. 광범위한 검색에는 PubChem 전송 허용이 필요합니다.")
        return None
    if st.session_state.get("structure_search_binding") != (project_id, query_type, query):
        st.caption("검색 조건이 바뀌었습니다. 다시 검색하면 현재 조건의 후보를 볼 수 있습니다.")
        return None
    candidates = report.get("candidates") or []
    if not candidates:
        status = report.get("status")
        messages = {
            "consent_required": "로컬 후보가 없습니다. PubChem 검색은 위 전송 허용을 선택한 뒤 실행하세요.",
            "no_results": "조회한 범위에서 후보를 찾지 못했습니다. 다른 이름·CID 또는 SMILES로 검색하세요.",
            "invalid_query": "검색 방식과 입력 형식을 확인하세요.",
            "lookup_error": "외부 조회를 완료하지 못했습니다. 조회 기록에서 원인을 확인하세요.",
            "dependency_unavailable": "구조 처리에 필요한 기능을 사용할 수 없습니다.",
        }
        st.info(messages.get(status, "후보를 표시할 수 없습니다. 조회 기록을 확인하세요."))
    else:
        st.caption(f"후보 {len(candidates)}개 · 이름 일치·데이터베이스 수록은 물질 동일성의 확인이 아닙니다.")
        if report.get("status") == "partial_results":
            st.warning("일부 조회·구조 처리를 완료하지 못했습니다. 표시된 후보와 조회 기록의 범위를 함께 확인하세요.")
        selected = st.selectbox("비교할 구조 후보", range(len(candidates)),
            format_func=lambda i: _candidate_label(candidates[i]),
            key="structure_search_candidate:" + digest)
        candidate = candidates[selected]
        mol, audit = canonical_molecule_from_smiles(candidate.get("smiles"))
        _, provider_audit = canonical_molecule_from_smiles(candidate.get("raw_provider_smiles"))
        recorded_audit = candidate.get("structure_audit") or {}
        bound = bool(mol is not None and audit["canonical_smiles"] == candidate.get("canonical_smiles")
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
                    st.warning("후보 구조의 그림을 표시하지 못했습니다.")
            with detail:
                st.markdown("**" + str(candidate.get("name", "구조 후보")) + "**")
                summary = audit["summary"]
                st.caption(f'{summary["formula"]} · 연결 성분 {summary["fragment_count"]} · 전하 {summary["formal_charge"]:+d}')
                st.caption(_source_label(candidate))
                if candidate.get("cid"):
                    st.caption("PubChem CID " + str(candidate["cid"]))
                if candidate.get("source_url"):
                    st.link_button("후보 출처 열기", candidate["source_url"], icon=":material/open_in_new:")
            st.code(audit["canonical_smiles"], language="text")
            if candidate.get("provider_smiles_field") == "ConnectivitySMILES":
                st.warning("이 후보는 연결 정보만 제공되었습니다. 입체·동위원소 정보가 보존된 구조로 해석하지 말고 원문을 확인하세요.")
            if audit["summary"]["unspecified_stereo_count"]:
                st.warning("미지정 입체 요소가 있습니다. 사용할 염형·이성질체와 원문 구조를 확인한 뒤 선택하세요.")
            if report.get("truncated"):
                st.caption("후보 수를 제한해 표시했습니다. 표시 범위가 전체 검색 결과를 뜻하지 않습니다.")
            if st.button("이 구조를 선택해 분석", key="structure_candidate_apply", type="primary",
                         icon=":material/check_circle:", width="stretch"):
                return copy.deepcopy(candidate)
        else:
            st.warning("후보의 원본 구조와 처리 기록이 일치하지 않아 선택을 보류했습니다.")
    with st.expander("검색 출처·조회 상태", icon=":material/travel_explore:"):
        attempts = report.get("lookup_attempts")
        if isinstance(attempts, list) and attempts:
            st.dataframe(pd.DataFrame(attempts).astype(str), hide_index=True, width="stretch",
                         alt="실제로 수행한 구조 후보 조회의 출처와 상태")
        for message in report.get("uncertainty", []):
            st.caption(str(message))
        st.json(report, expanded=False)
    return None


def render_structure_origin(origin):
    """Show only an already graph-bound assessment origin supplied by caller."""
    with st.expander("구조의 출처·선택 근거", icon=":material/link:"):
        if not isinstance(origin, dict):
            st.info("이 결과에는 구조 출처 기록이 없습니다. 물질 동일성이 확인된 것으로 해석하지 않습니다.")
            return
        kind = origin.get("kind")
        candidate = origin.get("candidate") or {}
        source = _source_label(candidate) if kind == "search_candidate" else "사용자 입력 SMILES"
        st.html('<div class="tg-origin"><span>STRUCTURE SOURCE</span><strong>' + escape(str(source)) + '</strong></div>')
        st.caption("선택·입력 경로의 기록 · 물질 동일성·순도·공인 표준품의 확인 아님")
        rows = [
            {"항목": "구조 입력 경로", "기록": "검색 후보 선택" if kind == "search_candidate" else "직접 입력"},
            {"항목": "분석 표시 이름", "기록": str(origin.get("compound_name", ""))},
            {"항목": "분석 입력 SHA-256", "기록": str(origin.get("input_sha256", "미기록"))},
        ]
        if candidate:
            rows += [{"항목": label, "기록": str(candidate[field])}
                     for field, label in (("query", "검색어"), ("name", "선택한 후보 이름"),
                         ("cid", "PubChem CID"), ("inchikey", "InChIKey 기록"),
                         ("fetched_at_utc", "외부 조회 시각 UTC")) if candidate.get(field)]
            match_type = {"exact_name": "이름 일치", "exact_alias": "별칭 일치", "partial_name": "부분 이름 일치",
                          "partial_alias": "부분 별칭 일치", "cid_property_lookup": "CID 조회",
                          "pubchem_complete_name_match": "PubChem 이름 조회", "strict_local_smiles_processing": "입력 SMILES 처리"}.get(candidate.get("match_type"))
            if match_type:
                rows.append({"항목": "검색 일치 방식", "기록": match_type})
            if candidate.get("source_url"):
                st.link_button("선택한 구조의 출처", candidate["source_url"], icon=":material/open_in_new:")
            if candidate.get("structure_scope") == "connectivity_only":
                st.warning("연결 정보만 제공된 후보 · 입체·동위원소 정보의 보존은 확인되지 않았습니다.")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     alt="분석에 사용한 구조의 입력 경로와 선택한 출처 후보 기록")
        st.caption("약전·불순물 참고자료는 입력 이름을 기준으로 찾은 미검증 참조입니다. 구조 출처나 동일성의 증명으로 대체하지 않습니다.")
        with st.expander("원문 출처·불확실성 기록", icon=":material/code:"):
            for message in candidate.get("uncertainty", []):
                st.caption(str(message))
            st.json(origin, expanded=False)
        st.download_button("구조 출처 JSON", json.dumps(origin, ensure_ascii=True, indent=2),
                           "toxiguard-structure-origin.json", "application/json", key="structure_origin_download",
                           icon=":material/download:")
