"""Charts of displayed record links and individual reported assays, never risk."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib

import altair as alt
import pandas as pd
import streamlit as st


_FACTORS = ("structure", "source_records", "study_records")
_OUTCOMES = ("positive", "negative", "equivocal", "unknown")
_SYMBOLS = {"positive": "+", "negative": "−", "equivocal": "±", "unknown": "?"}
_ENDPOINTS = {
    "bacterial_reverse_mutation": ("세균 복귀돌연변이", "Bacterial reverse mutation"),
    "chromosomal_aberration": ("염색체 이상", "Chromosomal aberration"),
    "mammalian_tk_mutation": ("포유류 TK 유전자 돌연변이", "Mammalian TK mutation"),
    "erythrocyte_micronucleus": ("적혈구 소핵", "Erythrocyte micronucleus"),
    "bacterial_rec_response": ("세균 Rec DNA 손상 반응", "Bacterial Rec DNA-damage response"),
    "chromosomal_aberration_and_sce": ("염색체 이상·자매염색분체 교환", "Chromosomal aberration and SCE"),
    "sister_chromatid_exchange": ("자매염색분체 교환", "Sister-chromatid exchange"),
}


def _l(ko: str, en: str, locale: str) -> str:
    return en if locale == "en" else ko


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def _count(value) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _outcome(value, locale):
    return _l(*{
        "positive": ("보고상 양성", "Reported positive"),
        "negative": ("보고상 음성", "Reported negative"),
        "equivocal": ("보고상 불명확", "Reported equivocal"),
        "unknown": ("보고 결과 미확인", "Reported result unknown"),
    }[value], locale)


def linkage_data(facts: Sequence[Mapping], locale: str = "ko") -> pd.DataFrame:
    """Keep one cell per supplied entry/field; None is not a count of zero."""
    records = []
    labels = dict(zip(_FACTORS, (_l("구조 표시", "Structure display", locale),
                               _l("출처 기록", "Source records", locale),
                               _l("연결 시험 요약", "Linked assay records", locale))))
    columns = dict(zip(_FACTORS, (_l("구조", "Graph", locale), _l("출처", "Sources", locale), _l("시험", "Assays", locale))))
    for number, item in enumerate(facts, 1):
        name = _text(item.get("name"))
        common = {"row_id": _text(item.get("row_id")), "name": name, "row_label": f"{number:02d} · {name}",
                  "identity": _text(item.get("identity_label")), "structure_scope": _text(item.get("structure_label")),
                  "coverage": _text(item.get("coverage_label")), "source_details": _text(item.get("source_details")),
                  "study_ids": _text(item.get("study_ids"))}
        withheld = item.get("linkage_withheld") is True
        for factor in _FACTORS:
            count = None if factor == "structure" else _count(item.get(factor))
            if factor == "structure":
                state = "linked" if item.get("structure_available") is True else "withheld" if withheld else "unknown"
                value = _l("표시", "Shown", locale) if state == "linked" else _l("보류", "Withheld", locale) if withheld else "?"
            else:
                state = "linked" if count is not None else "withheld" if withheld and factor == "study_records" else "unknown"
                value = str(count) if count is not None else _l("보류", "Withheld", locale) if state == "withheld" else "?"
            records.append({**common, "factor": factor, "field": labels[factor], "column_label": columns[factor], "state": state,
                            "count": count, "cell_label": value})
    return pd.DataFrame(records)


def linkage_chart(facts: Sequence[Mapping], locale: str = "ko") -> alt.LayerChart | None:
    frame = linkage_data(facts, locale)
    if frame.empty:
        return None
    fields = list(dict.fromkeys(frame["column_label"]))
    rows = list(dict.fromkeys(frame["row_label"]))
    tooltips = [alt.Tooltip(field + ":N", title=title) for field, title in (
        ("name", _l("불순물 항목", "Impurity entry", locale)), ("field", _l("자료 연결", "Record link", locale)),
        ("cell_label", _l("표시 범위·건수", "Display scope / count", locale)),
        ("identity", _l("동일성 범위", "Identity scope", locale)), ("structure_scope", _l("구조 범위", "Structure scope", locale)),
        ("coverage", _l("시험 자료 범위", "Study coverage", locale)), ("source_details", _l("출처 기록·표기", "Source records / designations", locale)),
        ("study_ids", _l("시험 기록·출처 그룹", "Assay record / source groups", locale)), ("row_id", _l("항목 ID", "Entry ID", locale)))]
    base = alt.Chart(frame).encode(
        x=alt.X("column_label:N", sort=fields, title=None, axis=alt.Axis(labelAngle=0, labelFontSize=13, labelLimit=75)),
        y=alt.Y("row_label:N", sort=rows, title=None, axis=alt.Axis(labelFontSize=12, labelLimit=140)), tooltip=tooltips)
    cells = base.mark_rect(stroke="white", strokeWidth=2).encode(color=alt.Color("state:N", scale=alt.Scale(
        domain=["linked", "unknown", "withheld"], range=["#e6f1f5", "#f0f2f4", "#f6eee5"]), legend=None))
    text = base.mark_text(fontSize=13, color="#294b5b").encode(text="cell_label:N")
    return (cells + text).properties(height=alt.Step(31)).configure_view(stroke=None)


def study_data(facts: Sequence[Mapping], locale: str = "ko") -> pd.DataFrame:
    """Each received, already-linked assay record retains its own plot row."""
    records = []
    unknown = _l("미기록", "Not recorded", locale)
    for number, item in enumerate(facts, 1):
        endpoint = _text(item.get("endpoint")) or "unknown"
        endpoint_label = _l(*_ENDPOINTS[endpoint], locale) if endpoint in _ENDPOINTS else endpoint if endpoint != "unknown" else _l("종말점 미확인", "Endpoint unknown", locale)
        outcome = _text(item.get("reported_result"))
        outcome = outcome if outcome in _OUTCOMES else "unknown"
        record = {key: _text(item.get(key)) or unknown for key in (
            "study_id", "source_group_id", "assay", "type_label", "summary", "qualification", "qualification_raw",
            "system", "context", "source_title", "source_locator", "source_url", "source_reference", "article", "scope_limits")}
        limits = item.get("limitations")
        record.update(record_key=f"{number:03d}:{record['study_id']}", row_label=f"{number:02d} · {record['assay']}",
                      endpoint=endpoint, endpoint_label=endpoint_label, reported_result=outcome,
                      result_symbol=_SYMBOLS[outcome],
                      reported_result_raw=_text(item.get("reported_result")) or unknown,
                      result_label=_outcome(outcome, locale), limitations=" · ".join(_text(limit) for limit in limits if _text(limit)) if isinstance(limits, list) and limits else unknown)
        records.append(record)
    return pd.DataFrame(records)


def study_charts(facts: Sequence[Mapping], locale: str = "ko") -> list[tuple[str, alt.Chart]]:
    """Separate endpoints and never aggregate positive/negative reports."""
    frame = study_data(facts, locale)
    if frame.empty:
        return []
    outcomes = [_SYMBOLS[value] for value in _OUTCOMES]
    tooltips = [alt.Tooltip(field + ":N", title=title) for field, title in (
        ("study_id", _l("시험 기록 ID", "Assay record ID", locale)), ("endpoint_label", _l("종말점", "Endpoint", locale)),
        ("assay", _l("시험", "Assay", locale)), ("result_label", _l("개별 보고 결과", "Individual reported result", locale)),
        ("reported_result_raw", _l("원자료 결과 표기", "Original result designation", locale)),
        ("type_label", _l("시험 구분", "Study type", locale)), ("system", _l("시험계", "Test system", locale)),
        ("context", _l("조건·용량·노출", "Conditions, dose and exposure", locale)), ("article", _l("시험물질", "Test article", locale)),
        ("qualification", _l("보고자의 조건·평가", "Reporter qualifications", locale)),
        ("qualification_raw", _l("보고자의 원문 한정사항", "Original qualification", locale)),
        ("summary", _l("보고 요약", "Reported summary", locale)), ("limitations", _l("시험 해석 한계", "Assay interpretation limits", locale)),
        ("scope_limits", _l("자료 범위·검토 한계", "Record scope / review limits", locale)),
        ("source_title", _l("원문 자료 제목", "Original source title", locale)), ("source_locator", _l("원문 위치", "Source locator", locale)),
        ("source_reference", _l("원시험 인용", "Study citation", locale)), ("source_group_id", _l("출처 그룹 ID", "Source-group ID", locale)),
        ("source_url", _l("출처 URL", "Source URL", locale)))]
    charts = []
    for endpoint in dict.fromkeys(frame["endpoint"]):
        group = frame.loc[frame["endpoint"] == endpoint].copy()
        chart = alt.Chart(group).mark_point(filled=True, size=125, strokeWidth=2).encode(
            x=alt.X("result_symbol:N", sort=outcomes, scale=alt.Scale(domain=outcomes), title=None,
                    axis=alt.Axis(labelAngle=0, labelFontSize=16)),
            y=alt.Y("row_label:N", sort=group["row_label"].tolist(), title=None,
                    axis=alt.Axis(labelFontSize=12, labelLimit=115)),
            color=alt.Color("reported_result:N", scale=alt.Scale(domain=list(_OUTCOMES),
                range=["#a56430", "#25788a", "#7c6497", "#73818a"]), legend=None),
            shape=alt.Shape("reported_result:N", scale=alt.Scale(domain=list(_OUTCOMES), range=["circle", "square", "diamond", "cross"]), legend=None),
            tooltip=tooltips).properties(height=alt.Step(34)).configure_view(stroke=None)
        charts.append((group.iloc[0]["endpoint_label"], chart))
    return charts


def render_linkage_chart(facts: Sequence[Mapping], locale: str, *, key: str) -> None:
    chart = linkage_chart(facts, locale)
    if chart is None:
        return
    st.altair_chart(chart, width="stretch", key=key, alt=_l(
        "현재 검색·자료 구분을 따르는 불순물 항목별 구조 표시, 출처 기록과 연결 시험 요약의 범위. ?는 미확인이며 0이 아닙니다.",
        "Structure display, source records and linked assay records for the current filtered entries. ? means unconfirmed, not zero.", locale))
    st.caption(_l("건수는 표시된 출처 기록·시험 요약 수입니다. 재인용·중복 기록이 포함될 수 있으며 독립 연구 수나 독성 위험 점수가 아닙니다.",
                  "Counts describe displayed source records and assay summaries. Re-citations or duplicates may be included; these are not independent-study counts or toxicity-risk scores.", locale))


def render_study_charts(facts: Sequence[Mapping], locale: str, *, key: str) -> None:
    charts = study_charts(facts, locale)
    if not charts:
        return
    st.caption(_l("점 하나는 개별 시험 요약 기록입니다. 종말점별로 나누며 결과를 합산하지 않습니다. 점 위에서 조건·보고자의 한정사항·원문 출처를 확인하세요.",
                  "Each point is one assay-summary record. Endpoints are separated and results are not combined. Hover for conditions, qualifications and original sources.", locale))
    st.caption(" · ".join(_SYMBOLS[value] + " " + _outcome(value, locale) for value in _OUTCOMES))
    for index, (endpoint, chart) in enumerate(charts):
        st.text(endpoint)
        digest = hashlib.sha256(endpoint.encode()).hexdigest()[:12]
        st.altair_chart(chart, width="stretch", key=f"{key}:{index}:{digest}", alt=_l(
            "개별 시험 기록의 보고 결과와 조건·한계. 종합 독성·안전 판정이 아닙니다.",
            "Individual reported assay outcomes, conditions and limitations; not an overall toxicity or safety verdict.", locale))
