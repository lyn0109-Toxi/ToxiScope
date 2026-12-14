"""Explicit impurity searches with isolated local and bibliographic evidence."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from urllib.parse import urlencode

import streamlit as st

from core.impurity_literature import search_impurity_literature
from core.impurity_search import matched_inventory, search_impurity_evidence
from .i18n import selectbox as localized_selectbox, t
from .impurity_list import render_impurity_inventory
from .result_guide import render_result_guide


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True).encode()).hexdigest()[:24]


def _clear(workspace):
    workspace.update(report=None, literature=None, binding=None, export=None)


def _literature_section(report, *, key_prefix):
    if not isinstance(report, dict):
        return
    st.markdown(t("### PubMed 문헌 후보 · 미검토", "### PubMed literature candidates · unreviewed"))
    st.caption(t("자동 조회한 서지 후보입니다. 물질 동일성·시험 결과·유전독성 판정은 추출하거나 확인하지 않았습니다.",
                 "These are automatically retrieved bibliographic candidates. Chemical identity, study outcomes and genotoxicity conclusions have not been extracted or verified."))
    status = report.get("status")
    if status == "error":
        st.warning(t("PubMed 조회를 완료하지 못했습니다. 로컬 검색 결과는 아래에 유지됩니다.",
                     "PubMed lookup did not complete. Local search results remain available below."))
    elif status == "invalid_input":
        st.info(t("PubMed 검색어의 길이와 문자 형식을 확인하세요. 로컬 결과와 별도로 처리됩니다.",
                  "Check the PubMed query length and characters. This is separate from the local results."))
    elif status == "not_found":
        st.info(t("이번 PubMed 조회에서 서지 후보를 찾지 못했습니다. 연구 부재나 유전독성 음성을 뜻하지 않습니다.",
                  "This PubMed lookup returned no bibliographic candidates. This does not establish absence of research or negative genotoxicity."))
    if status == "matches":
        total = report.get("provider_total")
        total_label = str(total) if type(total) is int and total >= 0 else t("미기록", "not recorded")
        st.caption(t("문헌 후보 표시 {shown} / {total} · 완전한 문헌 검토 아님",
                     "Showing {shown} / {total} literature candidates · not a complete literature review",
                     shown=len(report.get("records", [])), total=total_label))
    for record in report.get("records", []):
        if not isinstance(record, dict):
            continue
        st.text(str(record.get("title") or t("제목 미기록", "Title not recorded")))
        st.text(" · ".join(str(value) for value in (
            record.get("journal"), record.get("published"),
            "PMID " + str(record["pmid"]) if record.get("pmid") else None,
            t("미검토 서지 후보", "Unreviewed bibliographic candidate")) if value))
        pmid = str(record.get("pmid") or "")
        if pmid.isascii() and pmid.isdigit():
            st.link_button(t("PubMed 기록 열기", "Open PubMed record"),
                           "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/", icon=":material/open_in_new:")
    if report.get("partial"):
        st.caption(t("일부 서지 정보를 가져오지 못했습니다. PubMed 기록에서 범위를 확인하세요.",
                     "Some bibliographic information could not be retrieved. Check the original records."))
    st.download_button(t("문헌 후보·조회 상태 JSON", "Literature candidates and lookup status JSON"),
                       json.dumps(report, ensure_ascii=True, indent=2),
                       "impurity-literature-candidates.json", "application/json", key=key_prefix + "literature_download")


def _research_links(query):
    if not query.strip():
        return
    with st.expander(t("외부 자료에서 이어서 찾기", "Continue searching external sources")):
        st.caption(t("링크를 누르면 현재 검색어가 외부 사이트로 전송됩니다. 링크 자체는 이 앱이 조회·검토한 결과가 아닙니다.",
                     "Opening a link sends the current query to an external site. These links are not findings retrieved or reviewed by this app."))
        links = (
            (t("PubMed · 유전독성 문헌 검색", "PubMed · genotoxicity literature search"),
             "https://pubmed.ncbi.nlm.nih.gov/?" + urlencode({"term": query + " AND (genotoxicity OR mutagenicity OR Ames)"})),
            (t("USP · 공개 자료 검색", "USP · public source search"),
             "https://www.usp.org/search?" + urlencode({"search": query})),
            (t("FDA · 공개 자료 검색", "FDA · public source search"),
             "https://www.fda.gov/search?" + urlencode({"s": query})),
        )
        for label, url in links:
            st.link_button(label, url, icon=":material/open_in_new:")


def render_impurity_search(*, project_id="", show_intro=True):
    """Search without changing SAR, dissolution, NTR or selected structures."""
    project = str(project_id)
    project_key = _digest(project)
    key_prefix = "impurity_search:" + project_key + ":"
    workspaces = st.session_state.setdefault("_impurity_search_workspaces", {})
    workspace = workspaces.setdefault(project_key, {"query": "", "query_type": "text"})
    previous = st.session_state.get("_impurity_search_active_project")
    if previous != project_key:
        if previous in workspaces:
            _clear(workspaces[previous])
            consent_key = workspaces[previous].get("consent_key")
            if consent_key:
                st.session_state[consent_key] = False
        _clear(workspace)
        st.session_state["_impurity_search_active_project"] = project_key
    for suffix, default in (("query", workspace["query"]), ("query_type", workspace["query_type"])):
        if key_prefix + suffix not in st.session_state:
            st.session_state[key_prefix + suffix] = default

    if show_intro:
        st.markdown(t("## 불순물 검색", "## Impurity search"))
    st.caption(t("모물질·불순물 이름·CAS·출처 표기 또는 저장된 참고 구조를 검색하세요. 구조 신호 분석을 먼저 실행할 필요가 없습니다.",
                 "Search parent or impurity names, CAS numbers, source designations or stored reference structures. No prior structural screening is required."))
    st.caption(t("로컬 카탈로그 검색 · 외부 자동 조회 없음 · 미적재는 불순물 부재나 유전독성 음성을 뜻하지 않음",
                 "Local catalogue search · no automatic external lookup · unloaded records do not establish impurity absence or negative genotoxicity"))
    mode_column, query_column = st.columns([1, 2.4])
    with mode_column:
        query_type = localized_selectbox(t("검색 방식", "Search by"), ["text", "smiles"],
            format_func=lambda value: {"text": t("이름·CAS·출처 표기", "Name, CAS or source designation"),
                                       "smiles": "SMILES"}[value], key=key_prefix + "query_type")
    with query_column:
        query = st.text_input(t("불순물 검색어", "Impurity search query"), key=key_prefix + "query",
            max_chars=4096,
            placeholder=t("acetaminophen · 4-aminophenol · 123-30-8 · Related Compound A · SMILES",
                          "acetaminophen · 4-aminophenol · 123-30-8 · Related Compound A · SMILES"))
    binding = (project, query_type, query)
    if workspace.get("controls") != binding:
        _clear(workspace)
        consent_key = workspace.get("consent_key")
        if consent_key:
            st.session_state[consent_key] = False
        workspace["controls"] = binding
    workspace.update(query=query, query_type=query_type)
    consent_key = "impurity_search_consent:" + _digest(binding)
    workspace["consent_key"] = consent_key
    literature_query_allowed = query_type == "text" and bool(query.strip()) and len(query) <= 512
    allow_external = st.checkbox(t("이 검색어를 PubMed에 전송해 문헌 후보 조회 허용", "Allow this query to be sent to PubMed for literature candidates"),
        value=False, key=consent_key, disabled=not literature_query_allowed,
        help=t("512자 이내 텍스트에 한해 선택 후 검색 버튼을 눌렀을 때만 외부 조회합니다. 문헌 후보는 로컬 불순물·시험 자료와 합치지 않습니다.",
               "External lookup is limited to text queries of at most 512 characters and runs only after selecting this option and pressing Search. Literature candidates are not merged into local impurity or assay records."))
    if not allow_external:
        workspace["literature"] = None
    if st.button(t("불순물 자료 검색", "Search impurity evidence"), key=key_prefix + "submit", icon=":material/search:", width="stretch"):
        _clear(workspace)
        report = search_impurity_evidence(query, query_type=query_type)
        workspace["report"] = deepcopy(report)
        workspace["binding"] = binding
        if allow_external and literature_query_allowed and report.get("status") != "invalid_input":
            with st.spinner(t("PubMed 문헌 후보 조회 중…", "Looking up PubMed literature candidates…")):
                workspace["literature"] = deepcopy(search_impurity_literature(query, allow_external=True, limit=5))

    _research_links(query)
    report = workspace.get("report")
    if not isinstance(report, dict) or workspace.get("binding") != binding:
        return
    workspace["export"] = deepcopy(report)
    _literature_section(workspace.get("literature"), key_prefix=key_prefix)
    st.download_button(t("로컬 검색 결과·출처 JSON", "Local search results and sources JSON"),
        json.dumps(report, ensure_ascii=True, indent=2), "impurity-evidence-search.json", "application/json",
        key=key_prefix + "download")
    coverage = report.get("coverage") or {}
    names = coverage.get("parent_names") or []
    if names:
        st.caption(t("적재된 모물질 범위: {names}", "Loaded parent scope: {names}", names=" · ".join(map(str, names))))
    if coverage.get("source_checked_on"):
        st.caption(t("출처 확인일 기록: {date}", "Recorded source-check date: {date}", date=str(coverage["source_checked_on"])))
    status = report.get("status")
    if status == "empty":
        st.info(t("검색어를 입력한 뒤 검색하세요.", "Enter a query and search."))
        return
    if status == "invalid_input":
        st.warning(t("검색 방식과 입력 길이·문자·SMILES 형식을 확인하세요.", "Check the search mode, input length, characters and SMILES format."))
        return
    matches = report.get("matches") or []
    if status != "matches" or not matches:
        st.info(t("현재 로컬 카탈로그에서 연결된 자료를 찾지 못했습니다. 불순물 부재·유전독성 음성·전체 문헌 검색 완료를 뜻하지 않습니다.",
                  "No linked records were found in the current local catalogue. This does not establish impurity absence, negative genotoxicity or completion of a literature search."))
        return
    by_parent = {match["parent_id"]: match for match in matches}
    parent_key = key_prefix + "parent"
    if st.session_state.get(parent_key) not in by_parent:
        st.session_state[parent_key] = next(iter(by_parent))
    selected = localized_selectbox(t("상세를 볼 모물질", "Parent compound to review"), list(by_parent),
        format_func=lambda identifier: str(by_parent[identifier].get("parent_name") or identifier), key=parent_key)
    match = by_parent[selected]
    inventory = matched_inventory(match)
    st.caption(t("모물질 일치 · 연결된 전체 참고 목록", "Parent match · full linked reference inventory") if match.get("match_basis") == "parent" else
               t("불순물 일치 · 검색에 연결된 항목만 표시 · 원본 출처는 다운로드에 보존", "Impurity match · showing linked entries only · original sources are preserved in the download"))
    view_prefix = key_prefix + "inventory:" + _digest([binding, selected])
    render_result_guide("impurity")
    render_impurity_inventory(inventory, key_prefix=view_prefix, filter_key_prefix=view_prefix + ":filter:")
