"""Read-only graphical comparison of source graphs and scoped reviews."""
from __future__ import annotations

from collections import Counter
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

from .i18n import language, t
from .motion import motion_enabled

SCHEMA = "ndsri-comparison-visuals.v1"
AUTHORITIES = ["FDA", "EMA"]
_STATES = ["matched", "not_matched", "not_reviewed", "evidence_missing", "blocked_scope", "conflicting", "supported_review_path", "conditional_candidate", "unassigned", "withheld"]
_COLORS = ["#bd6a36", "#e5edf0", "#d5dfe4", "#d9a65c", "#9588ab", "#b56670", "#5e8d96", "#5e8d96", "#d5dfe4", "#aab7c0"]
_LABELS = {
    "matched": ("구조 경고 일치", "Structural-rule match"),
    "not_matched": ("표시 패턴 비일치", "Displayed pattern not matched"),
    "not_reviewed": ("근거 미검토", "Evidence not reviewed"),
    "evidence_missing": ("추가 근거 필요", "Additional evidence needed"),
    "blocked_scope": ("별도 범위 검토", "Specialist scope review"),
    "conflicting": ("상충 근거", "Conflicting evidence"),
    "supported_review_path": ("조건부 기준 입력", "Conditional criteria entered"),
    "conditional_candidate": ("조건부 검토 후보", "Conditional review candidate"),
    "unassigned": ("미결정", "Unassigned"),
    "withheld": ("표시 보류", "Display withheld"),
}


def _text(value):
    return value if isinstance(value, str) else ""


def _l(ko, en, locale):
    return en if locale == "en" else ko


def _label(code, locale):
    return _l(*_LABELS.get(code, _LABELS["withheld"]), locale)


def _localized(value, locale):
    return _text(value.get(locale)) if isinstance(value, Mapping) else _text(value)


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


def _short(value, size):
    return value if len(value) <= size else value[:size - 1] + "…"


def _ich_rows(source, common, locale):
    ich = source.get("ich_m7") if isinstance(source.get("ich_m7"), Mapping) else {}
    review_state = ich.get("review_state") if ich.get("review_state") in {"not_reviewed", "current", "withheld"} else "withheld"
    candidate = ich.get("candidate_class") if review_state == "current" and type(ich.get("candidate_class")) is int and 1 <= ich["candidate_class"] <= 5 else None
    review_scope = _l("현재 연결된 입력 검토", "Currently linked input review", locale) if review_state == "current" else _label("not_reviewed" if review_state == "not_reviewed" else "withheld", locale)
    matrix = ich.get("matrix")
    by_class = {r["class"]: r for r in matrix if isinstance(r, Mapping) and type(r.get("class")) is int} if isinstance(matrix, list) else {}
    rows = []
    for number in range(1, 6):
        criterion = by_class.get(number, {})
        state = criterion.get("status") if review_state == "current" else "not_reviewed" if review_state == "not_reviewed" else "withheld"
        if state not in {"supported_review_path", "evidence_missing", "blocked_scope", "conflicting", "not_reviewed"}: state = "withheld"
        rows.append({**common, "lane": "C" + str(number), "state": state, "state_label": _label(state, locale), "review_state": review_state,
            "review_scope": review_scope, "candidate": "Class " + str(candidate) if candidate else _label("unassigned", locale), "final": _label("unassigned", locale),
            "met_count": len(criterion["met"]) if review_state == "current" and isinstance(criterion.get("met"), list) else None,
            "missing_count": len(criterion["missing"]) if review_state == "current" and isinstance(criterion.get("missing"), list) else None})
    for lane, state in [(_l("후보", "Candidate", locale), "conditional_candidate" if candidate else "unassigned"), (_l("최종", "Final", locale), "unassigned")]:
        rows.append({**common, "lane": lane, "state": state, "state_label": _label(state, locale), "review_state": review_state,
            "review_scope": review_scope, "candidate": "Class " + str(candidate) if candidate else _label("unassigned", locale), "final": _label("unassigned", locale), "met_count": None, "missing_count": None})
    return rows


def build_ndsri_comparison_visuals(query="", jurisdiction="all", *, current_package=None, locale="ko", limit=50):
    """Fetch fresh core values; copied display data never supplies a review."""
    locale = "en" if locale == "en" else "ko"
    try:
        from core.ndsri_comparison import SCHEMA as SOURCE_SCHEMA, build_ndsri_comparison
        snapshot = build_ndsri_comparison(query, jurisdiction, current_package=deepcopy(current_package), limit=limit)
        current = (isinstance(snapshot, Mapping) and snapshot.get("schema") == SOURCE_SCHEMA
                   and snapshot.get("status") == "current" and bool(_text(snapshot.get("catalogue_fingerprint"))))
    except Exception:
        snapshot, current = {}, False
    snapshot = snapshot if isinstance(snapshot, Mapping) else {}
    records = snapshot.get("records")
    records = [deepcopy(dict(r)) for r in records if isinstance(r, Mapping)] if current and isinstance(records, list) else []
    records = [r for r in records if _text(r.get("id")) and _text(r.get("graph_fingerprint")) and r.get("jurisdiction") in AUTHORITIES]
    groups = {}
    for row in records:
        groups.setdefault(row["graph_fingerprint"], []).append(row)
    ordered = sorted(groups, key=lambda fp: (min(_text(r.get("api_parent")).casefold() for r in groups[fp]), min(_text(r.get("name")).casefold() for r in groups[fp]), fp))
    prefix_size = 6
    while len({fp[:prefix_size] for fp in ordered}) != len(ordered) and prefix_size < 64:
        prefix_size += 2
    compounds, ai_points, ich_cells, alert_cells, all_rules = [], [], [], [], {}
    for fp in ordered:
        row = sorted(groups[fp], key=lambda r: (_text(r.get("name")).casefold(), r["jurisdiction"], r["id"]))[0]
        name = _text(row.get("name")); api = _text(row.get("api_parent"))
        prefix = _short(api, 16) + " · " if api else ""
        axis = prefix + _short(name, 29) + " [" + fp[:prefix_size] + "]"
        alerts = row.get("alerts") if isinstance(row.get("alerts"), Mapping) else {}
        raw_rules = alerts.get("rules")
        rules = [r for r in raw_rules if isinstance(r, Mapping) and _text(r.get("id")) and _count(r.get("match_count")) is not None and r["match_count"] > 0] if isinstance(raw_rules, list) else []
        alert_ok = alerts.get("status") == "completed" and _count(alerts.get("matched_rule_count")) == len(rules)
        selected_rules = {r["id"]: _localized(r.get("label"), locale) or _localized(r.get("name"), locale) or r["id"] for r in rules} if alert_ok else {}
        all_rules.update(selected_rules)
        compounds.append({"graph_id": fp, "axis_label": axis, "name": name, "api_parent": api,
            "reference_count": len(groups[fp]), "alert_status": "completed" if alert_ok else "withheld",
            "matched_rule_count": alerts["matched_rule_count"] if alert_ok else None,
            "matched_site_count": _count(alerts.get("matched_site_count")) if alert_ok else None,
            "rules": selected_rules,
            "highlight_atoms": sorted({atom for rule in rules for match in rule.get("matched_atoms", []) if isinstance(match, list) for atom in match if type(atom) is int and atom >= 0}) if alert_ok else [],
            "canonical_smiles": _text(row.get("canonical_smiles"))})
        for source in groups[fp]:
            common = {"graph_id": fp, "axis_label": axis, "name": _text(source.get("name")), "api_parent": _text(source.get("api_parent")),
                "authority": source["jurisdiction"], "reference_id": source["id"], "source_date": _text(source.get("source_date")), "source_url": _url(source.get("source_url")),
                "basis": _text(source.get("basis")), "cpca_category": str(source["potency_category"]) if type(source.get("potency_category")) is int and 1 <= source["potency_category"] <= 5 else _l("미기록", "Not recorded", locale)}
            number = _number(source.get("ai_ng_day"))
            status = "published_reference" if source.get("ai_reference_status") == "published_reference" and number is not None and common["source_url"] and common["source_date"] else "withheld"
            ai_points.append({**common, "ai_ng_day": number if status == "published_reference" else None, "value_status": status})
            ich_cells.extend(_ich_rows(source, common, locale))
    rule_ids = sorted(all_rules, key=lambda code: (all_rules[code].casefold(), code)) or ["__recorded_match__"]
    for compound in compounds:
        for code in rule_ids:
            state = "matched" if code in compound["rules"] else "not_matched" if compound["alert_status"] == "completed" else "withheld"
            alert_cells.append({"graph_id": compound["graph_id"], "axis_label": compound["axis_label"], "name": compound["name"], "api_parent": compound["api_parent"],
                "rule_id": code, "rule_label": _short(all_rules.get(code, _l("기록된 일치", "Recorded match", locale)), 22), "full_rule_label": all_rules.get(code, _l("기록된 일치", "Recorded match", locale)),
                "state": state, "state_label": _label(state, locale), "matched_rule_count": compound["matched_rule_count"], "matched_site_count": compound["matched_site_count"]})
    review_counts = Counter(r["review_state"] for r in ich_cells if r["lane"] == "C1")
    return {"schema": SCHEMA, "status": "current" if current else _text(snapshot.get("status")) or "unavailable", "locale": locale,
        "catalogue_fingerprint": _text(snapshot.get("catalogue_fingerprint")) if current else "", "catalogue_version": _text(snapshot.get("catalogue_version")) if current else "", "snapshot_date": _text(snapshot.get("snapshot_date")) if current else "",
        **{k: _count(snapshot.get(k)) if current else None for k in ("total_reference_count", "total_compound_count", "matched_count", "displayed_count", "displayed_compound_count")},
        "truncated": snapshot.get("truncated") is True if current else False, "compounds": compounds, "ai_points": ai_points, "alert_cells": alert_cells, "ich_cells": ich_cells,
        "matched_graph_count": sum(c["matched_rule_count"] > 0 for c in compounds) if current and all(c["matched_rule_count"] is not None for c in compounds) else None,
        "withheld_alert_graph_count": sum(c["alert_status"] != "completed" for c in compounds) if current else None,
        "unreviewed_reference_count": review_counts.get("not_reviewed", 0) if current else None, "review_state_counts": dict(review_counts),
        "unlinked_reference_count": sum(v for state, v in review_counts.items() if state != "current") if current else None,
        "graph_order": ordered, "scope": "Source graphs, published authority references and scoped user-linked review evidence; no risk rank, adopted intake, final class or safety verdict."}


def _selected(view, graph_ids):
    if view.get("status") != "current":
        return []
    allowed = set(graph_ids) if isinstance(graph_ids, (list, tuple)) else set(view.get("graph_order", []))
    return [fp for fp in view.get("graph_order", []) if fp in allowed]


def _rows(view, field, graph_ids):
    selected = _selected(view, graph_ids)
    return [r for r in view.get(field, []) if r.get("graph_id") in selected], selected


def _y(view, selected, labels=True):
    axes = {c["graph_id"]: c["axis_label"] for c in view.get("compounds", [])}
    return alt.Y("axis_label:N", title=None, sort=[axes[fp] for fp in selected], axis=alt.Axis(labelLimit=210, labelFontSize=12, ticks=False, domain=False) if labels else None)


def _state_color(rows, locale, legend=True):
    used = [code for code in _STATES if any(r.get("state") == code for r in rows)]
    return alt.Color("state_label:N", title=None,
        scale=alt.Scale(domain=[_label(code, locale) for code in used], range=[_COLORS[_STATES.index(code)] for code in used]),
        legend=alt.Legend(orient="bottom", columns=2, labelLimit=180, labelFontSize=11) if legend else None)


def comparison_alert_chart(view, graph_ids=None, *, labels=True):
    rows, selected = _rows(view, "alert_cells", graph_ids)
    if not rows:
        return None
    locale = view["locale"]
    rule_order = list(dict.fromkeys(r["rule_label"] for r in rows))
    return alt.Chart(pd.DataFrame(rows)).mark_rect(cornerRadius=3, stroke="white", strokeWidth=2).encode(
        x=alt.X("rule_label:N", title=None, sort=rule_order, axis=alt.Axis(labelAngle=-30, labelLimit=135, labelFontSize=11)),
        y=_y(view, selected, labels), color=_state_color(rows, locale),
        tooltip=[alt.Tooltip("name:N", title=_l("물질명", "Substance", locale)), alt.Tooltip("api_parent:N", title="API"),
            alt.Tooltip("full_rule_label:N", title=_l("표시 규칙", "Displayed rule", locale)), alt.Tooltip("state_label:N", title=_l("패턴 상태", "Pattern state", locale)),
            alt.Tooltip("matched_rule_count:Q", title=_l("일치 규칙 수 · 위험도 아님", "Matched rules · not risk", locale)),
            alt.Tooltip("matched_site_count:Q", title=_l("패턴 일치 횟수 · 중복 가능", "Pattern occurrences · overlaps possible", locale))],
    ).properties(title=_l("① 구조 경고 패턴", "① Structural-alert patterns", locale), width=max(135, min(240, len(rule_order) * 68)), height=max(90, len(selected) * 45))


def comparison_ai_chart(view, graph_ids=None, *, labels=False):
    rows, selected = _rows(view, "ai_points", graph_ids)
    if not rows:
        return None
    locale = view["locale"]
    valid = [r for r in rows if r["value_status"] == "published_reference" and _number(r.get("ai_ng_day")) is not None]
    held = [r for r in rows if r not in valid]
    offset = alt.YOffset("authority:N", sort=AUTHORITIES, scale=alt.Scale(domain=AUTHORITIES))
    tooltip = [alt.Tooltip("name:N", title=_l("물질명", "Substance", locale)), alt.Tooltip("authority:N", title=_l("관할", "Authority", locale)),
        alt.Tooltip("ai_ng_day:Q", title=_l("공식 AI · ng/day", "Official AI · ng/day", locale), format=".9g"), alt.Tooltip("basis:N", title=_l("게시 근거", "Published basis", locale)),
        alt.Tooltip("cpca_category:N", title=_l("기재 CPCA · ICH Class 아님", "Recorded CPCA · not ICH class", locale)),
        alt.Tooltip("source_date:N", title=_l("출처 기준일", "Source as of", locale)), alt.Tooltip("source_url:N", title=_l("공식 출처", "Official source", locale))]
    plots = []
    if valid:
        plots.append(alt.Chart(pd.DataFrame(valid)).mark_point(filled=True, size=95, stroke="white", strokeWidth=1).encode(
            x=alt.X("ai_ng_day:Q", title=_l("공식 AI · ng/day (로그축)", "Official AI · ng/day (log scale)", locale), scale=alt.Scale(type="log", zero=False), axis=alt.Axis(tickCount=4, format=".3~g", gridColor="#e4ebef")),
            y=_y(view, selected, labels), yOffset=offset,
            color=alt.Color("authority:N", title=None, scale=alt.Scale(domain=AUTHORITIES, range=["#407fa0", "#8c6d99"]), legend=alt.Legend(orient="bottom")),
            shape=alt.Shape("authority:N", title=None, scale=alt.Scale(domain=AUTHORITIES, range=["circle", "diamond"])), tooltip=tooltip))
    if held:
        plots.append(alt.Chart(pd.DataFrame(held)).mark_text(text="—", color="#87959e", size=19).encode(x=alt.value(12), y=_y(view, selected, labels), yOffset=offset, tooltip=tooltip))
    chart = plots[0] if len(plots) == 1 else alt.layer(*plots)
    return chart.properties(title=_l("② 기관별 허용섭취량 참고값", "② Authority intake references", locale), width=205, height=max(90, len(selected) * 45))


def comparison_ich_chart(view, graph_ids=None, *, labels=False):
    rows, selected = _rows(view, "ich_cells", graph_ids)
    if not rows:
        return None
    locale = view["locale"]
    lanes = ["C1", "C2", "C3", "C4", "C5", _l("후보", "Candidate", locale), _l("최종", "Final", locale)]
    return alt.Chart(pd.DataFrame(rows)).mark_point(filled=True, size=95, stroke="white", strokeWidth=.8).encode(
        x=alt.X("lane:N", title=None, sort=lanes, axis=alt.Axis(labelAngle=-30, labelFontSize=11, labelLimit=65)),
        y=_y(view, selected, labels), yOffset=alt.YOffset("authority:N", sort=AUTHORITIES, scale=alt.Scale(domain=AUTHORITIES)),
        color=_state_color(rows, locale), shape=alt.Shape("authority:N", title=None, scale=alt.Scale(domain=AUTHORITIES, range=["circle", "diamond"]), legend=None),
        tooltip=[alt.Tooltip("name:N", title=_l("물질명", "Substance", locale)), alt.Tooltip("authority:N", title=_l("검토 관할", "Review authority", locale)),
            alt.Tooltip("lane:N", title=_l("근거 경로", "Evidence path", locale)), alt.Tooltip("state_label:N", title=_l("상태", "State", locale)),
            alt.Tooltip("review_scope:N", title=_l("연결 범위", "Linked scope", locale)), alt.Tooltip("met_count:Q", title=_l("입력 기준 수 · 위험도 아님", "Entered criteria · not risk", locale)),
            alt.Tooltip("missing_count:Q", title=_l("남은 기준 수", "Remaining criteria", locale)), alt.Tooltip("candidate:N", title=_l("조건부 후보", "Conditional candidate", locale)), alt.Tooltip("final:N", title=_l("최종 분류", "Final class", locale))],
    ).properties(title=_l("③ ICH M7 근거 상태 · 후보·최종", "③ ICH M7 evidence · candidate and final", locale), width=230, height=max(90, len(selected) * 45))


def comparison_dashboard_chart(view, graph_ids=None):
    charts = [comparison_alert_chart(view, graph_ids), comparison_ai_chart(view, graph_ids), comparison_ich_chart(view, graph_ids)]
    if any(c is None for c in charts):
        return None
    return alt.hconcat(*charts, spacing=12).resolve_scale(y="shared", color="independent", shape="independent").configure_view(stroke=None).configure_axis(labelColor="#325766", titleColor="#325766", titleFontSize=12).configure_title(fontSize=14, color="#244f61", anchor="start")


_STYLE = """<style>
.tg-ndsri-compare{position:relative;border:1px solid #cfdee4;border-radius:16px;background:linear-gradient(120deg,#edf5f8,#fff);padding:18px 22px;color:#264e60;margin:12px 0 16px;line-height:1.65}
.tg-ndsri-compare h3{font-size:22px;line-height:1.5;margin:0 0 6px}.tg-ndsri-compare p{font-size:15px;margin:0;color:#476878}.tg-ndsri-compare::after{content:"";position:absolute;inset:0;border:2px solid #6b9ba8;border-radius:inherit;pointer-events:none;opacity:0}.tg-ndsri-compare[data-motion-enabled="true"]::after{animation:tg-ndsri-compare-guide 1.5s ease-out 1 both}.tg-ndsri-compare[data-motion-enabled="false"]::after{animation:none!important}
@keyframes tg-ndsri-compare-guide{0%,100%{opacity:0}45%,65%{opacity:.65}}
@media(prefers-reduced-motion:reduce){.tg-ndsri-compare::after{animation:none!important;opacity:0!important}}
</style>"""


def comparison_hero_html(locale="ko", *, enabled=False):
    return _STYLE + '<section class="tg-ndsri-compare" data-motion-enabled="' + ('true' if enabled is True else 'false') + '"><h3>' + escape(_l("NDSRI · 경고·허용섭취량·근거 비교", "NDSRI · alerts, intake and evidence", locale)) + '</h3><p>' + escape(_l("같은 구조를 같은 행에서 읽습니다. 경고 패턴, 기관별 공식 AI와 ICH M7 근거 상태를 나란히 비교하세요.", "Read the same graph across the same row. Compare rule patterns, official authority AIs and ICH M7 evidence states side by side.", locale)) + '</p></section>'


def _focus_defaults(view):
    order = view.get("graph_order", [])
    bound = {r["graph_id"] for r in view.get("ich_cells", []) if r["review_state"] == "current"}
    defaults = order[:8]
    if bound and not bound.intersection(defaults):
        defaults = defaults[:7] + [next(fp for fp in order if fp in bound)]
    return [fp for fp in order if fp in defaults]


def render_ndsri_comparison(query="", jurisdiction="all", *, current_package=None, key_prefix="ndsri_compare", compact=False):
    """Display comparisons; chart selection never applies or changes analysis."""
    if compact is True:
        st.markdown("**" + t("NDSRI 비교 그래픽", "NDSRI comparison graphics") + "**")
        st.caption(t("구조 경고·기관별 허용섭취량·ICH M7 근거를 전체 너비에서 나란히 비교합니다.", "Compare structural alerts, authority intake references and ICH M7 evidence across the full page width."))
        if st.button(t("전체 너비 비교차트 보기", "Open full-width comparison"), key=key_prefix + "_open", width="stretch"):
            st.session_state["_ndsri_comparison_open"] = True
            st.session_state["_ndsri_comparison_activate"] = True
        if st.session_state.get("_ndsri_comparison_open") is True:
            st.markdown("[" + t("아래 전체 너비 차트로 이동", "Go to the full-width chart below") + "](#ndsri-comparison-board)")
        return None
    locale = language()
    st.html(comparison_hero_html(locale, enabled=motion_enabled()))
    view = build_ndsri_comparison_visuals(query, jurisdiction, current_package=current_package, locale=locale)
    if view["status"] != "current":
        st.warning(t("현재 구조·출처 연결을 확인하지 못해 비교 그래픽을 보류했습니다.", "Comparison graphics are withheld because current graph/source linkage could not be confirmed."))
        return None
    cards = st.columns(4)
    cards[0].metric(t("비교 가능 NDSRI · 고유 구조", "Available NDSRIs · unique graphs"), view["displayed_compound_count"], border=True)
    cards[1].metric(t("현재 범위 · 기관별 근거", "Current scope · authority records"), view["matched_count"], border=True)
    cards[2].metric(t("경고 일치 구조 · 위험도 아님", "Graphs with rule matches · not risk"), view["matched_graph_count"] if view["matched_graph_count"] is not None else t("보류", "Withheld"), border=True)
    cards[3].metric(t("연결 검토 없는 기록 · 기관별", "Records without linked review · authority"), view["unlinked_reference_count"], border=True)
    st.caption(t("각 수치는 현재 검색 범위입니다. 구조는 한 번, FDA·EMA 근거는 각각 셉니다. 미검토·보류는 음성 결과나 0이 아닙니다.", "Counts concern the current search. Graphs are counted once; FDA and EMA records separately. Not reviewed or withheld does not mean a negative result or zero."))
    if not view["graph_order"]:
        st.info(t("일치하는 NDSRI가 없습니다. 검색 결과 없음은 불순물이나 위험의 부재를 뜻하지 않습니다.", "No NDSRI matches. An empty search does not establish absence of an impurity or risk."))
        return None
    if view["truncated"]:
        st.info(t("첫 50개 기관별 기록까지 비교합니다. 검색어나 관할로 범위를 좁혀주세요.", "Comparison includes at most the first 50 authority records. Narrow the query or authority."))
    choices = {c["graph_id"]: c["axis_label"] for c in view["compounds"]}
    bound_graphs = sorted({r["graph_id"] for r in view["ich_cells"] if r["review_state"] == "current"})
    digest = hashlib.sha256(json.dumps([view["catalogue_fingerprint"], query, jurisdiction, bound_graphs]).encode()).hexdigest()[:16]
    focus_key = key_prefix + "_focus:" + digest
    locale_key = focus_key + ":locale"
    if focus_key in st.session_state and st.session_state.get(locale_key) != locale:
        st.session_state[focus_key] = [fp for fp in st.session_state[focus_key] if fp in choices]
    st.session_state[locale_key] = locale
    focus = st.multiselect(t("한눈에 비교할 구조 · 최대 12종", "Graphs to compare at a glance · up to 12"), list(choices), default=_focus_defaults(view),
        max_selections=12, format_func=choices.__getitem__, key=focus_key)
    st.caption(t("{available}개 구조 중 {shown}개 표시 · 약물/API·이름순 · 위험도 순위 아님", "Showing {shown} of {available} available graphs · alphabetical drug/API and name order · not a risk rank", available=len(choices), shown=len(focus)))
    if not focus:
        st.info(t("비교할 구조를 선택하세요.", "Select graphs to compare."))
        return None
    chart = comparison_dashboard_chart(view, focus)
    if chart is not None:
        st.altair_chart(chart, width="stretch", key=key_prefix + "_aligned_charts")
    st.caption(t("① 비교 범위 중 한 구조 이상에 일치한 규칙만 표시합니다. 비일치는 안전 판정이 아닙니다. ② AI는 양수 공식 참고값의 로그축이며 큰 값이 더 안전하다는 뜻이 아닙니다. —는 보류이며 0이 아닙니다.", "① Only rules matched by at least one graph in this scope are shown; no match is not a safety verdict. ② AI uses a log axis of positive official references; larger values do not mean safer. — means withheld, not zero."))
    st.caption(t("③ C1–C5는 분류별 근거 경로입니다. 원·마름모는 각각 FDA·EMA 기록입니다. 현재 연결 검토는 해당 구조·관할의 기술적 연결 상태이며 사람의 근거 검토 완료를 뜻하지 않습니다. 기준 입력은 독립 검증된 시험이나 최종 분류가 아닙니다. 후보·최종은 별도 열이며 CPCA 범주는 ICH M7 Class와 구분합니다.", "③ C1–C5 are evidence paths for each class. Circles and diamonds represent FDA and EMA records. A current linked review is technical graph/authority binding, not completion of human evidence review. Entered criteria are not independently verified studies or a final class. Candidate and final states occupy separate columns; CPCA categories remain distinct from ICH M7 classes."))
    _render_exports(view, focus, query, jurisdiction, current_package, key_prefix)
    _render_graph_detail(view, focus, key_prefix)
    return None


def _export_request_fingerprint(view, focus, query, jurisdiction, current_package):
    from core.intake_review import VERSION as intake_version
    from core.ndsri_comparison import VERSION as comparison_version
    from core.ndsri_chart_export import VERSION as export_version
    from core.qsar import GENOTOX_REVIEW_VERSION, SCREENING_RULESET_VERSION
    from core.structure import PARSER_POLICY_VERSION

    payload = ["ndsri-download-ui.v1", view, sorted(focus), query, jurisdiction,
               current_package, GENOTOX_REVIEW_VERSION, SCREENING_RULESET_VERSION,
               PARSER_POLICY_VERSION, intake_version, comparison_version, export_version]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def _render_exports(view, focus, query, jurisdiction, current_package, key_prefix):
    """Prepare both files together; input or displayed-scope changes clear them."""
    state_key = key_prefix + "_prepared_export"
    try:
        request_id = _export_request_fingerprint(view, focus, query, jurisdiction, current_package)
    except (TypeError, ValueError, OverflowError):
        st.session_state.pop(state_key, None)
        st.warning(t("현재 입력의 저장 범위를 확인하지 못해 내보내기를 보류했습니다.",
                     "Export is withheld because the current input scope could not be confirmed."))
        return
    prepared = st.session_state.get(state_key)
    if not isinstance(prepared, dict) or prepared.get("request_id") != request_id:
        st.session_state.pop(state_key, None)
        prepared = None
    st.markdown("**" + t("현재 비교 결과 저장", "Save this comparison") + "**")
    st.caption(t("선택한 {count}개 구조를 PNG 차트와 근거 PDF로 저장합니다. 구조·기관·언어·검토 입력이 바뀌면 다시 만들어주세요.",
                 "Save the selected {count} graphs as a PNG chart and evidence PDF. Prepare new files after changing graphs, authority, language or review inputs.", count=len(focus)))
    if st.button(t("PNG·PDF 만들기", "Prepare PNG and PDF"), key=key_prefix + "_prepare_export", icon=":material/file_download:"):
        st.session_state.pop(state_key, None)
        prepared = _prepare_export_files(view, focus, query, jurisdiction, current_package, request_id)
        if prepared:
            st.session_state[state_key] = prepared
    if prepared:
        columns = st.columns(2)
        columns[0].download_button(t("비교 차트 PNG 저장", "Download comparison PNG"), data=prepared["png"],
            file_name=prepared["png_name"], mime="image/png", key=key_prefix + "_download_png", on_click="ignore", width="stretch")
        columns[1].download_button(t("검토 근거 PDF 저장", "Download evidence PDF"), data=prepared["pdf"],
            file_name=prepared["pdf_name"], mime="application/pdf", key=key_prefix + "_download_pdf", on_click="ignore", width="stretch")
        st.caption(t("PDF 포함 내용: 비교 차트 · 경고 원자와 규칙 · 기관별 AI·단위·출처 · ICH M7 충족·누락 근거와 후보·최종 상태.",
                     "PDF contents: comparison chart, alert atoms and rules, authority AI values with units and sources, and ICH M7 met/missing evidence with candidate and final states."))


def _prepare_export_files(view, focus, query, jurisdiction, current_package, request_id):
    try:
        from core.ndsri_chart_export import build_ndsri_export_snapshot, render_ndsri_comparison_png
        from core.ndsri_pdf_export import render_ndsri_pdf

        with st.spinner(t("차트와 근거 보고서를 만드는 중입니다…", "Preparing the chart and evidence report…")):
            snapshot = build_ndsri_export_snapshot(query, jurisdiction, current_package=current_package,
                locale=view["locale"], graph_ids=focus, expected_view=view)
            png = render_ndsri_comparison_png(snapshot)
            pdf = render_ndsri_pdf(snapshot, png_bytes=png["data"])
            if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF output")
            return {"request_id": request_id, "png": png["data"], "png_name": png["filename"],
                    "pdf": pdf, "pdf_name": png["filename"].rsplit(".", 1)[0] + ".pdf"}
    except Exception:
        st.error(t("파일을 만들지 못했습니다. 현재 구조·출처를 확인한 뒤 다시 시도해주세요.",
                   "Files could not be prepared. Confirm the current graphs and sources, then try again."))
        return None


def _render_graph_detail(view, focus, key_prefix):
    from core.structure import canonical_molecule_from_smiles
    from .i18n import selectbox
    from .molecule import render_molecule_svg

    with st.expander(t("구조 경고 확대 · 원자 위치", "Structural-alert close-up · atom locations"), expanded=False):
        rows = {c["graph_id"]: c for c in view["compounds"] if c["graph_id"] in focus}
        labels = {fp: rows[fp]["axis_label"] for fp in rows}
        selected = selectbox(t("확대할 구조", "Graph to enlarge"), list(rows), format_func=labels.__getitem__, key=key_prefix + "_detail:" + hashlib.sha256("|".join(rows).encode()).hexdigest()[:12])
        row = rows[selected]
        if row["alert_status"] != "completed":
            st.warning(t("구조 경고 실행이 확인되지 않아 원자 강조를 보류했습니다.", "Atom highlights are withheld because structural-rule execution is unconfirmed."))
            return
        mol, audit = canonical_molecule_from_smiles(row["canonical_smiles"])
        if mol is None or audit.get("status") != "passed" or audit.get("graph_fingerprint") != selected or any(atom >= mol.GetNumAtoms() for atom in row["highlight_atoms"]):
            st.warning(t("현재 구조의 원자 연결을 확인하지 못해 강조 표시를 보류했습니다.", "Highlights are withheld because the current graph/atom linkage could not be confirmed."))
            return
        svg = render_molecule_svg(mol, highlight_atoms=row["highlight_atoms"], show_atom_indices=True, width=760, height=300)
        st.markdown(svg, unsafe_allow_html=True)
        st.caption(t("표시는 실제 규칙 일치 원자입니다. 패턴 일치 횟수는 겹칠 수 있으며 독성 강도·확률이 아닙니다.", "Highlights show atoms from actual rule matches. Pattern occurrences may overlap and are not toxicity severity or probabilities."))
