"""Condition-linked excipient charts; no risk scores or inferred measurements.

Only explicit scalar/range values are plotted. Physical properties also require
an explicit temperature (and solution concentration for pH), the same units and
matching remaining condition text. Qualitative, bounded, QC-preparation and
missing values remain in the source ledger rather than becoming zero.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
import hashlib
import json
import math
import re

import altair as alt
import pandas as pd
import streamlit as st

from core.excipient_materials import FACTORS
from .i18n import language, selectbox as localized_selectbox, t


_FACTOR = {
    "moisture": ("수분·습도", "Moisture"), "heat": ("온도·열", "Heat"),
    "light": ("빛", "Light"), "oxidation": ("산소·산화", "Oxidation"),
    "ph": ("pH·전해질", "pH / electrolytes"), "mechanical": ("혼합·압축", "Mixing / compaction"),
}
_FACTOR_SHORT = {
    "moisture": ("수분", "Water"), "heat": ("열", "Heat"),
    "light": ("빛", "Light"), "oxidation": ("산화", "O₂"),
    "ph": ("pH", "pH"), "mechanical": ("혼합", "Shear"),
}
_STATUS = {
    "sensitive": ("취약성 보고", "Sensitivity reported"),
    "conditional": ("조건에 따라 영향", "Condition-dependent"),
    "not_established": ("자료 미확인", "Not established"),
}
_GLYPH = {"sensitive": "!", "conditional": "~", "not_established": "?"}
_MEASURE = {
    "molecular_weight": ("분자량·화학식량", "Molecular / formula mass"),
    "water_solubility": ("물 용해도", "Water solubility"),
    "density": ("밀도", "Density"), "aqueous_ph": ("수용액 pH", "Aqueous pH"),
}
_KIND = {
    "formula_mass": ("참고 화학종의 화학식량", "Reference-species formula mass"),
    "nominal_average": ("명목 평균", "Nominal average"),
    "mw": ("중량평균 Mw", "Weight-average Mw"),
    "mn": ("수평균 Mn", "Number-average Mn"),
    "reported_property": ("원문 물성값", "Reported property"),
}
_REASON = {
    "missing": ("고정 수치가 없거나 자료 미확인", "No fixed numeric value / not established"),
    "source": ("원문 출처가 연결되지 않음", "No original source is connected"),
    "mass_kind": ("평균 종류·측정법을 일치시킬 근거 부족", "Insufficient basis to match average type / method"),
    "not_numeric": ("단일 수치·유한 범위가 아닌 원문 표현", "Original wording is not a scalar or finite range"),
    "qc": ("QC 조제·용해 시험값이며 포화 용해도 아님", "QC preparation / dissolution value, not saturation solubility"),
    "temperature": ("단일 측정 온도 미확인", "A single measurement temperature is not established"),
    "concentration": ("수용액 농도·상태 미확인", "Aqueous concentration / phase is not established"),
    "unit": ("해석 가능한 동일 단위 미확인", "A compatible explicit unit is not established"),
    "unpaired": ("선택한 다른 부형제와 조건이 일치하지 않음", "No other selected material has matching conditions"),
    "plotted": ("차트에 표시", "Shown in chart"),
}
_NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)"
_RANGE = re.compile(rf"^\s*(?:approximately\s+|about\s+|~\s*)?({_NUMBER})(?:\s*(?:–|—|−|\bto\b|-)\s*({_NUMBER}))?\s*(.*?)\s*$", re.I)


def _local(value, locale):
    if isinstance(value, dict):
        return str(value.get(locale) or value.get("en") or value.get("ko") or "")
    return str(value or "")


def _label(pairs, key, locale):
    return pairs[key][0 if locale == "ko" else 1]


def _name(record, locale):
    return str(record.get("name_ko" if locale == "ko" else "name_en", record["id"]))


def _sources(profile, ids):
    registry = {source["id"]: source for source in profile.get("sources", [])}
    return [deepcopy(registry[identifier]) for identifier in dict.fromkeys(ids) if identifier in registry]


def _source_text(sources):
    # Titles and URLs retain their source language, including in Korean charts.
    return "\n".join(source["title"] + " · " + source["url"] for source in sources)


def environment_rows(records, locale="ko"):
    """Return one nominal-status cell per material/factor; unknown is not zero."""
    rows = []
    for record in records[:5]:
        profile = record["material_profile"]
        items = {item["factor"]: item for item in profile.get("vulnerabilities", [])}
        for factor in FACTORS:
            item = items.get(factor, {})
            status = item.get("status", "not_established")
            if status not in _STATUS:
                status = "not_established"
            sources = _sources(profile, item.get("source_ids", []))
            rows.append({
                "record_id": record["id"], "excipient": _name(record, locale),
                "factor": factor, "factor_label": _label(_FACTOR, factor, locale),
                "factor_axis": _label(_FACTOR_SHORT, factor, locale),
                "status": status, "status_label": _label(_STATUS, status, locale),
                "glyph": _GLYPH[status], "effect": _local(item.get("effect"), locale),
                "conditions": _local(item.get("conditions"), locale),
                "handling": _local(item.get("handling"), locale),
                "source_text": _source_text(sources), "sources": sources,
            })
    return rows


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _mass_kind(variant, profile):
    mass = variant.get("molecular_weight", {})
    statistic = str(mass.get("statistic", ""))
    basis = _local(mass.get("basis"), "en")
    lower = statistic.lower()
    for token, kind in (("mw", "mw"), ("mn", "mn")):
        if re.search(r"\b" + token + r"\b", lower) and not re.search(r"not (?:explicitly|an explicitly)", lower):
            # MALLS spelling variants are the same named method. Generic light
            # scattering is kept separate; absent methods are never inferred.
            text = statistic + " " + basis
            if "SEC" in text and "MALLS" in text:
                method = "SEC-MALLS"
            elif re.search(r"SEC[/ -]+light scattering", text, re.I):
                method = "SEC / light scattering"
            elif "GPC" in text:
                method = "GPC"
            else:
                return None
            solvent = "THF" if "THF" in text else "NMP" if "NMP" in text else ""
            return kind, method + (" · " + solvent if solvent else "")
    if ("nominal average" in basis.lower() or "nominal average" in lower) and not re.search(r"not (?:a |an )?nominal average", basis, re.I):
        return "nominal_average", "nominal grade average"
    if statistic or profile["structure"]["kind"] == "polymer":
        return None
    # A mixture may provide a clearly named pure reference species. The graph
    # is not used to calculate mass; the loaded, sourced value is retained.
    if variant.get("smiles") or profile["structure"]["kind"] == "discrete":
        return "formula_mass", "formula unit of the selected reference species"
    return None


def _base_row(record, locale):
    return {"record_id": record["id"], "excipient": _name(record, locale),
            "low": None, "high": None, "unit": "", "kind": "", "scope": "",
            "original_value": "", "conditions": "", "source_text": "", "sources": [],
            "reason": "missing", "group_key": None}


def _mass_row(record, locale, index):
    profile = record["material_profile"]
    variants = profile["identity_variants"]
    if type(index) is not int or not 0 <= index < len(variants):
        index = 0
    variant = variants[index]
    mass = variant.get("molecular_weight", {})
    row = _base_row(record, locale)
    row.update(measure="molecular_weight", property_label=_label(_MEASURE, "molecular_weight", locale),
               row_id=record["id"] + ":mass:" + str(index),
               row_label=_name(record, locale) + " · " + _local(variant["name"], locale),
               unit=str(mass.get("unit", "")), conditions=_local(mass.get("basis"), locale),
               sources=_sources(profile, variant.get("source_ids", [])))
    row["source_text"] = _source_text(row["sources"])
    low, high = mass.get("range_min"), mass.get("range_max")
    if low is None and high is None:
        low = high = mass.get("value")
    row["original_value"] = (f"{low:g}–{high:g}" if _finite(low) and _finite(high) and low != high else
                             f"{low:g}" if _finite(low) else _label(_REASON, "missing", locale))
    if not row["sources"]:
        row["reason"] = "source"
        return row
    if not (_finite(low) and _finite(high) and 0 < low <= high):
        return row
    row.update(low=low, high=high)
    kind = _mass_kind(variant, profile)
    if kind is None:
        row["reason"] = "mass_kind"
        return row
    if row["unit"] != "g/mol":
        row["reason"] = "unit"
        return row
    scope = {"formula_mass": ("선택한 참고종의 화학식 단위", "Formula unit of the selected reference species"),
             "nominal_average": ("등급의 명목 평균", "Nominal grade average")}
    display_scope = _label(scope, kind[0], locale) if kind[0] in scope else kind[1]
    row.update(kind=kind[0], scope=display_scope, reason="plotted",
               group_key=("molecular_weight", "g/mol", *kind))
    return row


def _normalise(text):
    return re.sub(r"\s+", " ", text.replace("° C", "°C").replace(" °C", "°C")).strip()


def _condition_signature(text):
    # Product reference codes are provenance, not a measurement condition.
    # No method, grade name, phase, concentration or free-text qualification is
    # removed. Remaining wording must match; unknown conditions are not equated.
    text = re.sub(r"\b[A-Z]\d{4,7}\b\s*;?", "", text)
    return _normalise(text).strip(" ;.,").casefold()


def _property_row(record, item, index, locale):
    property_en = _local(item.get("property"), "en").casefold()
    measure = {"water solubility": "water_solubility", "density": "density", "true density": "density",
               "ph": "aqueous_ph", "aqueous ph": "aqueous_ph"}.get(property_en)
    if measure is None:
        return None
    row = _base_row(record, locale)
    row.update(measure=measure, property_label=_label(_MEASURE, measure, locale),
               row_id=record["id"] + ":property:" + str(index),
               row_label=_name(record, locale) + " · " + _local(item["property"], locale),
               original_value=_local(item["value"], locale), conditions=_local(item["conditions"], locale),
               sources=_sources(record["material_profile"], item.get("source_ids", [])))
    row["source_text"] = _source_text(row["sources"])
    if not row["sources"]:
        row["reason"] = "source"
        return row
    value = _normalise(_local(item["value"], "en"))
    conditions = _normalise(_local(item["conditions"], "en"))
    if measure == "water_solubility" and re.search(r"\bQC\b|not (?:a )?saturation|preparation|dissolution test|soluble listing", conditions, re.I):
        row["reason"] = "qc"
        return row
    if re.search(rf"{_NUMBER}\s*(?:–|—|−|-|\bto\b)\s*{_NUMBER}\s*°C", value + " " + conditions, re.I):
        row["reason"] = "temperature"
        return row
    temperatures = {float(x) for x in re.findall(rf"({_NUMBER})\s*°C", value + " " + conditions)}
    if len(temperatures) != 1:
        row["reason"] = "temperature"
        return row
    temperature = next(iter(temperatures))
    value = re.sub(rf"\s*(?:,?\s*at\s+|,\s*){_NUMBER}\s*°C\s*$", "", value, flags=re.I)
    match = _RANGE.fullmatch(value)
    if not match:
        row["reason"] = "not_numeric"
        return row
    low, high = float(match[1]), float(match[2] or match[1])
    unit = match[3].strip().replace("³", "3").replace(" ", "")
    if not (math.isfinite(low) and math.isfinite(high) and 0 <= low <= high):
        row["reason"] = "not_numeric"
        return row
    conversions = {"water_solubility": {"g/L": ("g/L", 1), "mg/L": ("g/L", .001), "g/100mL": ("g/L", 10), "mg/mL": ("g/L", 1)},
                   "density": {"g/cm3": ("g/cm³", 1), "g/mL": ("g/cm³", 1), "kg/m3": ("g/cm³", .001)},
                   "aqueous_ph": {"": ("pH", 1)}}
    if unit not in conversions[measure]:
        row["reason"] = "unit"
        return row
    display_unit, multiplier = conversions[measure][unit]
    concentration = ""
    if measure == "aqueous_ph":
        if re.search(rf"{_NUMBER}\s*(?:–|—|−|-|\bto\b)\s*{_NUMBER}\s*(?:g/L|M)\b", conditions, re.I):
            row["reason"] = "concentration"
            return row
        concentrations = re.findall(rf"({_NUMBER})\s*(g/L|M)\b", conditions)
        if len(concentrations) != 1 or not re.search(r"in water|aqueous solution", conditions, re.I):
            row["reason"] = "concentration"
            return row
        concentration = f"{float(concentrations[0][0]):g} {concentrations[0][1]}"
    scope = f"{temperature:g}°C" + (" · " + concentration if concentration else "")
    row.update(low=low * multiplier, high=high * multiplier, unit=display_unit,
               kind="reported_property", scope=scope, reason="plotted",
               group_key=(measure, display_unit, temperature, concentration, _condition_signature(conditions)))
    return row


def numeric_comparison(records, locale="ko", variant_indices=None, minimum_materials=2):
    """Pure, non-mutating model with compatible groups and explicit exclusions."""
    variant_indices = variant_indices or {}
    rows = []
    for record in records[:5]:
        rows.append(_mass_row(record, locale, variant_indices.get(record["id"], 0)))
        for index, item in enumerate(record["material_profile"].get("physicochemical", [])):
            row = _property_row(record, item, index, locale)
            if row is not None:
                rows.append(row)
    candidates = OrderedDict()
    for row in rows:
        if row["group_key"] is not None:
            candidates.setdefault(row["group_key"], []).append(row)
    groups = []
    for key, members in candidates.items():
        if len({row["record_id"] for row in members}) < minimum_materials:
            for row in members:
                row["reason"] = "unpaired"
            continue
        identifier = hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:16]
        first = members[0]
        label = first["property_label"] + " · " + first["unit"] + " · " + (
            _label(_KIND, first["kind"], locale) if first["measure"] == "molecular_weight" else first["scope"])
        if first["kind"] in {"mw", "mn"}:
            label += " · " + first["scope"]
        groups.append({"id": identifier, "label": label, "measure": first["measure"],
                       "unit": first["unit"], "scope": first["scope"], "rows": deepcopy(members)})
    return {"groups": groups, "rows": rows}


def environmental_chart(rows, locale="ko"):
    data = pd.DataFrame([{key: value for key, value in row.items() if key != "sources"} for row in rows])
    order = list(dict.fromkeys(row["excipient"] for row in rows))
    factors = [_label(_FACTOR_SHORT, factor, locale) for factor in FACTORS]
    statuses = list(_STATUS)
    base = alt.Chart(data).encode(
        x=alt.X("factor_axis:N", title=None, sort=factors, axis=alt.Axis(labelAngle=0, labelLimit=70)),
        y=alt.Y("excipient:N", title=None, sort=order, axis=alt.Axis(labelLimit=130)),
        tooltip=[alt.Tooltip("excipient:N", title=(_local({"ko":"부형제","en":"Excipient"}, locale))),
                 alt.Tooltip("factor_label:N", title=(_local({"ko":"요인","en":"Factor"}, locale))),
                 alt.Tooltip("status_label:N", title=(_local({"ko":"상태","en":"Status"}, locale))),
                 alt.Tooltip("effect:N", title=(_local({"ko":"영향","en":"Effect"}, locale))),
                 alt.Tooltip("conditions:N", title=(_local({"ko":"조건","en":"Conditions"}, locale))),
                 alt.Tooltip("handling:N", title=(_local({"ko":"취급·검토","en":"Handling"}, locale))),
                 alt.Tooltip("source_text:N", title=(_local({"ko":"원문 출처","en":"Original sources"}, locale)))])
    tiles = base.mark_rect(cornerRadius=5, stroke="white", strokeWidth=3).encode(
        color=alt.Color("status:N", scale=alt.Scale(domain=statuses, range=["#E7C39B", "#B7D9E5", "#DEE4E8"]), legend=None))
    glyphs = base.mark_text(fontSize=17, fontWeight=600, color="#263F4B").encode(text="glyph:N")
    return (tiles + glyphs).properties(height=max(74, 52 * len(order))).configure_axis(labelFontSize=14)


def numeric_chart(group, locale="ko"):
    data = pd.DataFrame([{key: value for key, value in row.items() if key not in {"sources", "group_key"}} for row in group["rows"]])
    order = [row["row_label"] for row in group["rows"]]
    tooltips = [alt.Tooltip("excipient:N", title=(_local({"ko":"부형제","en":"Excipient"}, locale))),
                alt.Tooltip("original_value:N", title=(_local({"ko":"원값","en":"Original value"}, locale))),
                alt.Tooltip("unit:N", title=(_local({"ko":"차트 단위","en":"Chart unit"}, locale))),
                alt.Tooltip("scope:N", title=(_local({"ko":"측정 범위","en":"Measurement scope"}, locale))),
                alt.Tooltip("conditions:N", title=(_local({"ko":"원문 조건·값의 의미","en":"Original conditions and basis"}, locale))),
                alt.Tooltip("source_text:N", title=(_local({"ko":"원문 출처","en":"Original sources"}, locale)))]
    base = alt.Chart(data).encode(y=alt.Y("row_label:N", title=None, sort=order, axis=alt.Axis(labelLimit=130)), tooltip=tooltips)
    # A constant point series otherwise collapses to a single high-precision
    # tick. Include zero only for that case; reported ranges stay unaltered.
    constant = len({value for row in group["rows"] for value in (row["low"], row["high"])}) == 1
    x_axis = alt.Axis(tickCount=4, labelOverlap=True)
    x = alt.X("low:Q", title=group["unit"], scale=alt.Scale(zero=constant), axis=x_axis)
    ranges = base.transform_filter("datum.low !== datum.high").mark_rule(strokeWidth=5, color="#3B748C").encode(x=x, x2="high:Q")
    start = base.transform_filter("datum.low !== datum.high").mark_tick(thickness=2, size=17, color="#244E61").encode(x=x)
    end = base.transform_filter("datum.low !== datum.high").mark_tick(thickness=2, size=17, color="#244E61").encode(x=alt.X("high:Q", title=group["unit"], scale=alt.Scale(zero=constant), axis=x_axis))
    points = base.transform_filter("datum.low === datum.high").mark_point(filled=True, size=95, color="#3B748C").encode(x=x)
    return (ranges + start + end + points).properties(height=max(85, 56 * len(order))).configure_axis(labelFontSize=14, titleFontSize=14)


def _cell(value):
    return str(value).replace("|", "\\|").replace("\n", " · ")


def _ledger(rows, locale):
    headers = ("부형제", "특성", "원값", "단위", "원문 조건·범위", "차트 상태", "원문 출처") if locale == "ko" else (
        "Excipient", "Property", "Original value", "Unit", "Original conditions and scope", "Chart status", "Original sources")
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        sources = "<br>".join("[" + source["title"].replace("[", "\\[").replace("]", "\\]") + "](" + source["url"] + ")" for source in row["sources"])
        values = [row["excipient"], row["property_label"], row["original_value"], row["unit"], row["conditions"], _label(_REASON, row["reason"], locale), sources]
        lines.append("| " + " | ".join(_cell(value) for value in values) + " |")
    return "\n".join(lines)


def render_excipient_charts(records, prefix, *, initial_variant_indices=None):
    """Chart-local selections never change review forms, checks or export data."""
    records = list(records[:5])
    if not records:
        return
    locale = language()
    st.markdown(t("#### 환경 6요인 · 범주형 비교", "#### Six environmental factors · categorical comparison"))
    rows = environment_rows(records, locale)
    st.altair_chart(environmental_chart(rows, locale), width="stretch", theme=None, key=prefix + "environment_chart",
                    alt=t("부형제별 환경 상태. ! 취약성 보고, ~ 조건 영향, ? 자료 미확인. 위험 점수나 안정성 순위가 아닙니다.",
                          "Environmental status by excipient: ! sensitivity reported, ~ condition-dependent, ? not established. Not risk scores or stability rankings."))
    st.caption(t("! 취약성 보고 · ~ 조건에 따라 영향 · ? 자료 미확인. 미확인은 0이나 안정성 입증이 아닙니다.",
                 "! Sensitivity reported · ~ condition-dependent · ? not established. Missing evidence is neither zero nor demonstrated stability."))
    variants = {}
    initial_variant_indices = initial_variant_indices or {}
    if any(len(record["material_profile"]["identity_variants"]) > 1 for record in records):
        with st.expander(t("차트의 참고 형태·등급 선택", "Reference forms and grades for this chart")):
            st.caption(t("이 선택은 비교 차트에만 적용되며 개별 부형제의 검토 형태·내보내기를 바꾸지 않습니다.",
                         "These choices apply only to this chart, without changing the individual material's review form or export."))
            for record in records:
                items = record["material_profile"]["identity_variants"]
                key = prefix + "chart_variant:" + record["id"]
                selected = st.session_state.get(key, initial_variant_indices.get(record["id"], 0))
                if type(selected) is not int or not 0 <= selected < len(items):
                    selected = 0
                st.session_state[key] = selected
                if len(items) > 1:
                    labels = {i: _local(item["name"], locale) for i, item in enumerate(items)}
                    variants[record["id"]] = localized_selectbox(_name(record, locale), list(labels), format_func=labels.__getitem__, key=key)
    model = numeric_comparison(records, locale, variants, minimum_materials=1 if len(records) == 1 else 2)
    st.markdown(t("#### 호환 조건의 수치·범위", "#### Values and ranges with compatible conditions"))
    st.caption(t("화학식량·명목 평균·Mw/Mn과 측정법을 분리합니다. 물성은 명시 온도·농도·단위 및 나머지 원문 조건 표기가 같을 때만 묶습니다. 원문 등급의 물성이며 차트의 참고 화학종 선택에 재배정하지 않습니다.",
                 "Formula mass, nominal averages and Mw/Mn methods remain separate. Physical properties require matching explicit temperature/concentration/units and remaining source conditions. Property grades remain those stated in the source, independent of the chart's reference-species choice."))
    groups = model["groups"]
    if groups:
        options = {group["id"]: group for group in groups}
        key = prefix + "numeric_group"
        selected = st.session_state.get(key)
        if selected not in options:
            st.session_state[key] = next(iter(options))
        selected = localized_selectbox(t("수치 비교 항목·조건", "Numeric comparison and conditions"), list(options),
                                       format_func=lambda value: options[value]["label"], key=key)
        group = options[selected]
        st.altair_chart(numeric_chart(group, locale), width="stretch", theme=None, key=prefix + "numeric_chart",
                        alt=t("원문 수치와 유한 범위. 범위 막대는 보고된 하한·상한이며 평균이나 신뢰구간을 새로 계산하지 않습니다.",
                              "Source values and finite ranges. Range lines are reported endpoints; no average or confidence interval is computed."))
    else:
        st.info(t("현재 선택에서 같은 조건으로 비교할 수 있는 수치가 없습니다. 원값과 제외 이유는 아래 근거표에서 확인하세요.",
                  "No compatible numeric comparison is available for this selection. Original values and exclusion reasons remain in the source ledger."))
    with st.expander(t("차트 원자료·표시 제외 이유·원문 출처", "Chart source values, exclusions and original references")):
        st.markdown(_ledger(model["rows"], locale))
