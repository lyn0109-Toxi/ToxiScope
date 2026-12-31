"""Browse local official references; an explicit action alone selects a graph."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from html import escape
import hashlib
import json
import math
from numbers import Real
from urllib.parse import urlsplit

import altair as alt
import pandas as pd
import streamlit as st

from core.structure import canonical_molecule_from_smiles
from .genotox_dashboard import dashboard_asset_uri
from .i18n import language, selectbox, t
from .molecule import render_molecule_svg
from .motion import motion_enabled
from .ndsri_comparison import render_ndsri_comparison

SCHEMA = "ndsri-catalogue-visuals.v1"


def _text(value):
    return value if isinstance(value, str) else ""


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _number(value):
    try:
        return float(value) if isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(float(value)) and value > 0 else None
    except (ValueError, OverflowError):
        return None


def _url(value):
    try:
        parsed = urlsplit(value)
        return value if isinstance(value, str) and parsed.scheme == "https" and parsed.netloc and not parsed.username and not parsed.password else ""
    except (TypeError, ValueError):
        return ""


def _l(ko, en, locale):
    return en if locale == "en" else ko


def build_ndsri_catalogue_visuals(query="", jurisdiction="all", ndsri_only=True, *, locale="ko", limit=25):
    """Use fresh source queries; never accept a caller's stored display items."""
    locale = "en" if locale == "en" else "ko"
    try:
        from core.ndsri_catalogue import SCHEMA as SOURCE_SCHEMA, search_ndsri_catalogue

        snapshot = search_ndsri_catalogue(query, jurisdiction, ndsri_only, limit)
        current = bool(isinstance(snapshot, Mapping) and snapshot.get("schema") == SOURCE_SCHEMA
                       and snapshot.get("status") == "current" and _text(snapshot.get("catalogue_fingerprint")))
    except Exception:
        snapshot, current = {}, False
    snapshot = snapshot if isinstance(snapshot, Mapping) else {}
    counts = {key: _count(snapshot.get(key)) if current else None for key in (
        "total_reference_count", "total_compound_count", "ndsri_reference_count", "ndsri_compound_count", "matched_count", "displayed_count")}
    items = snapshot.get("items")
    items = [deepcopy(dict(row)) for row in items if isinstance(row, Mapping)] if current and isinstance(items, list) else []
    authorities = snapshot.get("authority_counts")
    authorities = {k: v for k, v in authorities.items() if k in {"FDA", "EMA"} and _count(v) is not None} if current and isinstance(authorities, Mapping) else {}
    return {"schema": SCHEMA, "locale": locale, "status": "current" if current else _text(snapshot.get("status")) or "unavailable", **counts,
            "items": items, "selectable_ids": [_text(row.get("id")) for row in items if row.get("selection_allowed") is True and _text(row.get("id"))],
            "page_withheld_count": sum(row.get("selection_allowed") is not True for row in items) if current else None,
            "excluded_reference_count": _count(snapshot.get("excluded_reference_count")) if current else None,
            "authority_counts": authorities, "catalogue_fingerprint": _text(snapshot.get("catalogue_fingerprint")) if current else "",
            "catalogue_version": _text(snapshot.get("catalogue_version")) if current else "", "snapshot_date": _text(snapshot.get("snapshot_date")) if current else "",
            "truncated": snapshot.get("truncated") is True if current else False, "snapshot": deepcopy(dict(snapshot)) if current else {},
            "scope": "Official-reference records and source-supplied API associations; not risk rankings, occurrence, adopted intakes or final classes."}


def resolve_catalogue_graph(snapshot, record_id):
    """Resolve source-current values and verify their exact graph before use."""
    try:
        from core.ndsri_catalogue import resolve_ndsri_selection

        record = resolve_ndsri_selection(deepcopy(snapshot), record_id)
        if not isinstance(record, dict):
            return None, None, None
        mol, audit = canonical_molecule_from_smiles(record.get("smiles"))
        if (mol is None or audit.get("status") != "passed" or record.get("selection_allowed") is False
                or audit.get("canonical_smiles") != record.get("canonical_smiles")
                or audit.get("graph_fingerprint") != record.get("graph_fingerprint")
                or record.get("jurisdiction") not in {"FDA", "EMA"} or not _url(record.get("source_url"))):
            return None, None, None
        return deepcopy(record), mol, audit
    except Exception:
        return None, None, None


def catalogue_authority_chart(view):
    if view.get("status") != "current":
        return None
    rows = [{"authority": k, "count": v} for k, v in view.get("authority_counts", {}).items() if type(v) is int and v > 0]
    if not rows:
        return None
    locale = view.get("locale", "ko")
    return alt.Chart(pd.DataFrame(rows)).mark_bar(size=22, color="#59879a").encode(
        x=alt.X("count:Q", title=_l("공식 참고 행 수 · 위험도 아님", "Official-reference rows · not risk", locale), axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("authority:N", title=None, sort=["FDA", "EMA"]),
        tooltip=[alt.Tooltip("authority:N", title=_l("관할", "Authority", locale)), alt.Tooltip("count:Q", title=_l("행 수", "Rows", locale), format="d")],
    ).properties(height=100)


def catalogue_table(view):
    locale = view.get("locale", "ko")
    l = lambda ko, en: _l(ko, en, locale)
    columns = [l("공식표 물질명", "Official-table substance"), l("관련 API · 원문", "Related API · recorded"), l("관할", "Authority"),
               l("AI 참고값 · ng/day", "AI reference · ng/day"), l("CPCA 기재 범주", "Recorded CPCA category"), l("출처 기준일", "Source as of"), l("선택 상태", "Selection state")]
    data = []
    for row in view.get("items", [])[:25]:
        allowed = row.get("selection_allowed") is True
        ai = _number(row.get("ai_ng_day")) if allowed else None
        category = row.get("potency_category")
        category = str(category) if allowed and type(category) is int and 1 <= category <= 5 else l("미기록", "Not recorded")
        data.append(dict(zip(columns, [_text(row.get("name")), _text(row.get("api_parent")) or l("미기록", "Not recorded"), _text(row.get("jurisdiction")),
            format(ai, ".6g") if ai is not None else "—", category, _text(row.get("source_date")) or l("미기록", "Not recorded"),
            l("구조 선택 가능", "Graph selectable") if allowed else l("선택 보류", "Selection withheld")])))
    return pd.DataFrame(data, columns=columns)


_STYLE = """<style>
.tg-ndsri-hero{font-family:inherit;color:#234b5d;line-height:1.7;margin:12px 0 18px;border:1px solid #cddfe5;border-radius:17px;background:linear-gradient(120deg,#f0f7fa,#fff);padding:23px 25px;display:flex;align-items:center;justify-content:space-between;gap:24px}
.tg-ndsri-hero h3{font-size:23px;line-height:1.5;margin:0 0 8px}.tg-ndsri-hero p{font-size:15px;color:#466575;margin:0}.tg-ndsri-art{width:220px;max-width:27%;pointer-events:none}.tg-ndsri-art img{width:100%;height:auto;display:block}
.tg-ndsri-record{font-family:inherit;line-height:1.65;padding:18px 20px;border:1px solid #d2e0e6;border-radius:14px;background:#f8fbfc;color:#234b5d;margin:8px 0 15px;overflow-wrap:anywhere;position:relative}.tg-ndsri-record h4{font-size:19px;font-weight:650;line-height:1.5;margin:0 0 10px}.tg-ndsri-record p{font-size:15px;margin:5px 0;color:#446573}.tg-ndsri-record .tg-ndsri-label{font-size:13px;color:#52717f;display:block;margin-bottom:3px}.tg-ndsri-record .tg-ndsri-tag{display:inline-block;font-size:13px;background:#e9f2f6;border:1px solid #d5e4eb;border-radius:8px;padding:4px 9px;margin:4px 6px 2px 0}
.tg-ndsri-record::after{content:"";position:absolute;inset:0;border:2px solid #458e9a;border-radius:inherit;opacity:0;pointer-events:none}.tg-ndsri-record[data-motion-enabled="true"]::after{animation:tg-ndsri-guide 1.6s ease-out 1 both}.tg-ndsri-record[data-motion-enabled="false"]::after{animation:none!important;opacity:0!important}
@keyframes tg-ndsri-guide{0%,100%{opacity:0}35%,65%{opacity:.75}}
.tg-ndsri-molecule{border:1px solid #d5e2e8;background:white;border-radius:14px;padding:8px;min-height:230px;display:flex;align-items:center}.tg-ndsri-molecule svg{width:100%;height:auto;max-height:320px;display:block}
@media(max-width:650px){.tg-ndsri-hero{padding:20px;display:block}.tg-ndsri-art{width:160px;max-width:50%;margin-top:16px}.tg-ndsri-hero h3{font-size:21px}}
@media(prefers-reduced-motion:reduce){.tg-ndsri-record::after{animation:none!important;opacity:0!important}}
</style>"""


def catalogue_hero_html(locale="ko", *, asset_uri=None):
    l = lambda ko, en: _l(ko, en, locale)
    art = '<div class="tg-ndsri-art" data-decorative="true"><img src="' + escape(asset_uri, quote=True) + '" alt="" aria-hidden="true"></div>' if isinstance(asset_uri, str) and asset_uri.startswith("data:image/png;base64,") else ""
    return _STYLE + '<section class="tg-ndsri-hero"><div><h3>' + escape(l("NDSRI · 공식 참고자료 탐색", "NDSRI · official-reference browser")) + '</h3><p>' + escape(l("약물/API·물질명·CAS로 로컬 공식표를 찾아 구조와 관할 근거를 비교합니다. 자료집 수록은 제품 내 생성·검출이나 물질 동일성의 입증이 아닙니다.", "Search local official tables by drug/API, substance or CAS, then compare structures and authority records. A catalogue entry does not establish formation, detection or substance identity in a product.")) + '</p></div>' + art + '</section>'


def catalogue_record_html(record, *, locale="ko", enabled=False):
    l = lambda ko, en: _l(ko, en, locale)
    api = _text(record.get("api_parent")) or l("공식표에 별도 관계 미기록", "No separate relationship recorded by the official table")
    return '<article class="tg-ndsri-record" data-motion-enabled="' + ('true' if enabled is True else 'false') + '"><span class="tg-ndsri-label">' + escape(l("선택한 공식 참고 행", "Selected official-reference row")) + '</span><h4>' + escape(_text(record.get("name"))) + '</h4><span class="tg-ndsri-tag">' + escape(_text(record.get("jurisdiction"))) + '</span><span class="tg-ndsri-tag">CAS ' + escape(_text(record.get("cas")) or l("미기록", "Not recorded")) + '</span><p><b>' + escape(l("관련 약물/API · 공식표 기재값", "Related drug/API · official-table value")) + '</b><br>' + escape(api) + '</p></article>'


def render_ndsri_catalogue(default_query="", *, current_package=None, key_prefix="ndsri"):
    """Return a freshly resolved record only after the explicit analysis button."""
    st.html(catalogue_hero_html(language(), asset_uri=dashboard_asset_uri()))
    search_col, authority_col = st.columns([2.2, 1])
    with search_col:
        query = st.text_input(t("약물/API · NDSRI 이름 · CAS", "Drug/API · NDSRI name · CAS"),
            value=_text(default_query)[:120], max_chars=120, key=key_prefix + "_catalogue_query",
            placeholder=t("예: diclofenac · mitapivat · CAS", "e.g. diclofenac · mitapivat · CAS"),
            help=t("약물/API 관계는 공식표의 기재값만 검색합니다. 이름에서 API를 추론하지 않습니다.", "API relationships are searched only as recorded by the official table; they are not inferred from names."))
    with authority_col:
        jurisdiction_labels = {"all": t("모든 관할", "All authorities"), "FDA": "FDA", "EMA": "EMA"}
        jurisdiction = selectbox(t("공식표 관할", "Official-table authority"), ["all", "FDA", "EMA"],
            format_func=jurisdiction_labels.__getitem__, key=key_prefix + "_catalogue_jurisdiction")
    only = st.toggle(t("NDSRI만 보기", "Show NDSRIs only"), value=True, key=key_prefix + "_catalogue_only")
    st.caption(t("로컬에 저장된 공식 출처 기록을 검색합니다. 검색어를 외부로 전송하거나 모델을 실행하지 않습니다. 입력 적용은 아래 명시적 버튼으로만 수행합니다.", "Searches use locally stored official-source records. Queries are not sent externally and no model is run. Inputs are applied only through the explicit button below."))
    view = build_ndsri_catalogue_visuals(query, jurisdiction, only, locale=language(), limit=25)
    if view["status"] != "current":
        st.warning(t("공식 자료집 또는 검색 조건을 확인하지 못해 구조 선택을 보류했습니다.", "Graph selection is withheld because the official catalogue or search settings could not be confirmed."))
        return None
    if only:
        render_ndsri_comparison(query, jurisdiction, current_package=current_package,
                                key_prefix=key_prefix + "_comparison", compact=True)
    else:
        cols = st.columns(3)
        cols[0].metric(t("공식 참고 행 · 전체", "Official-reference rows · total"), view["total_reference_count"], border=True)
        cols[1].metric(t("자료집 NDSRI · 고유 구조", "Catalogue NDSRIs · unique graphs"), view["ndsri_compound_count"], border=True)
        cols[2].metric(t("현재 검색 일치 행", "Rows matching this search"), view["matched_count"], border=True)
    with st.expander(t("자료집 범위 · 구조·출처 연결 상태", "Catalogue scope · graph and source linkage"), expanded=False):
        if only:
            cols = st.columns(3)
            cols[0].metric(t("공식 참고 행 · 전체", "Official-reference rows · total"), view["total_reference_count"], border=True)
            cols[1].metric(t("자료집 NDSRI · 고유 구조", "Catalogue NDSRIs · unique graphs"), view["ndsri_compound_count"], border=True)
            cols[2].metric(t("현재 검색 일치 행", "Rows matching this search"), view["matched_count"], border=True)
        st.caption(t("관할별 같은 구조를 별도 참고 행으로 셉니다. 행 수·막대 길이는 위험도·발생 빈도·독성 강도가 아닙니다.", "The same graph under different authorities is counted as separate reference rows. Row counts and bar lengths are not risk, occurrence frequency or toxicity severity."))
        chart = catalogue_authority_chart(view)
        if chart is not None:
            st.altair_chart(chart, width="stretch", key=key_prefix + "-authority-counts")
        st.write(t("현재 표에서 선택 보류: {count}행 · 자료집 기준일: {date}", "Selection withheld on this page: {count} row(s) · catalogue as of: {date}", count=view["page_withheld_count"], date=view["snapshot_date"] or t("미기록", "Not recorded")))
        if view["excluded_reference_count"] is None:
            st.caption(t("현재 조회 결과에는 전체 제외 행 수가 포함되지 않아 추정하지 않습니다.", "The current query does not include a total excluded-row count; it is not inferred."))
        else:
            st.caption(t("기록된 제외 행 수: {count}", "Recorded excluded rows: {count}", count=view["excluded_reference_count"]))
        st.caption(t("표시 구조는 선택 시 같은 원본 그래프와 현재 자료집 지문에 다시 연결합니다. 실제 제품 동일성·분석법·유전독성 결론은 검증하지 않습니다.", "Selection rechecks the original graph and current catalogue fingerprint. Actual product identity, analytical methods and genotoxicity conclusions are not validated."))
        st.code(view["catalogue_version"] + "\n" + view["catalogue_fingerprint"], language="text")
    if not view["items"]:
        st.info(t("검색 범위에 일치하는 행이 없습니다. 참고값·NDSRI·위험이 없다는 뜻이 아닙니다.", "No rows match this search. This does not establish absence of a reference, an NDSRI or risk."))
        return None
    with st.expander(t("공식 참고값 표 · 출처 상세", "Official reference table · source details"), expanded=False):
        st.caption(t("검색 일치 {matched}행 중 {shown}행 표시 · 이름순 · 위험도 순위 아님", "Showing {shown} of {matched} matching rows · alphabetical order · not a risk ranking", matched=view["matched_count"], shown=view["displayed_count"]))
        if view["truncated"]:
            st.caption(t("표와 아래 구조 선택에는 25행을 표시합니다. 약물/API·물질명·CAS 또는 관할로 범위를 좁혀주세요.", "The table and graph selector below show up to 25 rows. Narrow the search by drug/API, substance, CAS or authority."))
        st.dataframe(catalogue_table(view), hide_index=True, width="stretch",
            alt=t("공식표 이름·기재된 API 관계·관할·AI 참고값·CPCA 범주와 출처 기준일", "Official-table names, recorded API relationships, authorities, AI references, CPCA categories and source dates"))
    if not view["selectable_ids"]:
        st.warning(t("이 페이지에서 현재 출처·구조에 단일하게 연결되는 선택 항목이 없습니다.", "No row on this page has a unique selectable source/graph binding."))
        return None
    rows = {row["id"]: row for row in view["items"] if _text(row.get("id"))}
    selection_labels = {identifier: _text(rows[identifier].get("name")) + " · " + _text(rows[identifier].get("jurisdiction")) for identifier in view["selectable_ids"]}
    digest = hashlib.sha256(json.dumps([view["catalogue_fingerprint"], query, jurisdiction, only], ensure_ascii=False).encode()).hexdigest()[:16]
    selected_id = selectbox(t("비교할 공식 구조", "Official structure to compare"), view["selectable_ids"],
        format_func=selection_labels.__getitem__, key=key_prefix + "_catalogue_selection:" + digest)
    record, mol, audit = resolve_catalogue_graph(view["snapshot"], selected_id)
    if record is None:
        st.warning(t("선택 행의 현재 원본·관할·구조 연결을 확인하지 못해 미리보기와 적용을 보류했습니다.", "Preview and application are withheld because the selected row's current source, authority or graph binding is unconfirmed."))
        return None
    st.html(catalogue_record_html(record, locale=language(), enabled=motion_enabled()))
    preview_col, reference_col = st.columns([1.15, 1])
    with preview_col:
        svg = render_molecule_svg(mol, width=620, height=300)
        if svg:
            st.markdown('<div class="tg-ndsri-molecule">' + svg + '</div>', unsafe_allow_html=True)
        else:
            st.warning(t("원본 구조의 표준 도식을 표시하지 못했습니다.", "The standard source-graph depiction could not be displayed."))
        st.caption(t("원본 입력 그래프의 RDKit 표준 도식 · 물질 동일성·입체 특이 독성의 독립 검증 아님", "Standard RDKit source-graph depiction · not independent validation of identity or stereospecific toxicity"))
    with reference_col:
        ai = _number(record.get("ai_ng_day"))
        st.metric(t("공식표 AI 참고값", "Official-table AI reference"), format(ai, ".6g") + " ng/day" if ai is not None else t("미기록", "Not recorded"), border=True)
        st.caption(t("프로젝트에 채택한 허용섭취량·제품 규격·안전 판정이 아닙니다.", "Not an adopted project intake, product specification or safety verdict."))
        category = record.get("potency_category")
        if type(category) is int and 1 <= category <= 5:
            st.caption(t("CPCA 효력 범주 · 공식표 기재값: {category}. 본 앱의 계산값이나 ICH M7 Class가 아닙니다.", "CPCA potency category · official-table value: {category}. Not calculated by this app and not an ICH M7 class.", category=category))
        st.caption(t("출처 기준일: {date} · 로컬 확인일: {retrieved}", "Source as of: {date} · locally checked: {retrieved}", date=_text(record.get("source_date")) or t("미기록", "Not recorded"), retrieved=_text(record.get("retrieved_on")) or t("미기록", "Not recorded")))
        if _text(record.get("source_document_date")):
            st.caption(t("문서 머리말 일자(원문): {date}", "Document-header date (recorded): {date}", date=record["source_document_date"]))
        st.caption(t("출처 위치(원문): {value}", "Source section (recorded): {value}", value=_text(record.get("source_section"))))
        st.link_button(t("공식 원문 열기", "Open official source"), record["source_url"])
    with st.expander(t("선택 구조 · 원문·출처 상세", "Selected graph · original source details"), expanded=False):
        st.code(audit["canonical_smiles"], language="text")
        st.json(record)
    st.caption(t("아래 버튼은 선택한 이름·구조·관할로 분석을 명시적으로 시작합니다. 탐색·미리보기만으로 기존 분석을 바꾸지 않습니다.", "The button below explicitly starts analysis using the selected name, graph and authority. Browsing or previewing alone does not change the existing analysis."))
    apply_label = t("이 NDSRI 구조를 선택해 분석", "Select this NDSRI structure and analyse") if record.get("group") == "ndsri" else t("이 공식 구조를 선택해 분석", "Select this official structure and analyse")
    if st.button(apply_label, key=key_prefix + "_catalogue_apply", type="primary", width="stretch"):
        fresh, _, _ = resolve_catalogue_graph(view["snapshot"], selected_id)
        if fresh is not None:
            return deepcopy(fresh)
        st.warning(t("자료집이 변경됐거나 원본 연결을 확인하지 못했습니다. 다시 검색한 뒤 선택하세요.", "The catalogue changed or the source binding could not be confirmed. Search again before selecting."))
    return None
