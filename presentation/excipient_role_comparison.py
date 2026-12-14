"""Nominal comparison of recorded function labels, not formulation suitability."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from html import escape
import json

import altair as alt
import pandas as pd
import streamlit as st

from .i18n import language


_COLUMNS = (
    "role_en", "role_label", "role_ko_aliases", "material_id", "material_name", "material_axis",
    "state", "state_label", "glyph", "item_role_en", "item_role_ko", "form_context", "grade_note",
    "reference_basis", "reference_basis_label", "role_source_ids", "role_sources", "role_source_text",
    "source_binding", "function_items", "scope_note",
)
_STATES = {
    "listed": ("기재", "Recorded", "●"),
    "not_listed": ("원문 기재 없음", "Not recorded", "—"),
    "unknown": ("기능 자료 미기록", "Function data unavailable", "?"),
}


def _l(ko, en, locale):
    return en if locale == "en" else ko


def _text(value):
    return value if isinstance(value, str) else ""


def _local(value, locale):
    if isinstance(value, Mapping):
        return _text(value.get(locale))
    return _text(value)


def _functions(record):
    value = record.get("functions")
    if not isinstance(value, list):
        return [], False
    valid = [item for item in value if isinstance(item, Mapping) and _text(item.get("en")).strip()]
    # Known entries remain recorded; gaps in malformed lists stay unknown.
    return valid, len(valid) == len(value)


def _registry(record):
    registry = {}
    profile = record.get("material_profile")
    sources = profile.get("sources", []) if isinstance(profile, Mapping) else []
    for source in sources if isinstance(sources, list) else []:
        if isinstance(source, Mapping) and _text(source.get("id")):
            registry[source["id"]] = source
    references = record.get("references", [])
    for reference in references if isinstance(references, list) else []:
        # A record-wide reference is not a role source unless this function
        # explicitly identifies its source_id. Book-page lists are not inferred.
        if isinstance(reference, Mapping) and _text(reference.get("source_id")):
            registry.setdefault(reference["source_id"], reference)
    return registry


def _source_info(record, items, locale):
    ids = []
    for item in items:
        value = item.get("source_ids")
        if isinstance(value, list):
            ids.extend(identifier for identifier in value if isinstance(identifier, str) and identifier)
    ids = list(dict.fromkeys(ids))
    registry = _registry(record)
    sources = [deepcopy(dict(registry[identifier])) for identifier in ids if identifier in registry]
    if not ids:
        binding = "not_recorded"
        text = _l("기능별 직접 연결 출처가 미기록 상태입니다. 기존 출처 상세를 확인하세요.",
                  "Direct sources for this function are not recorded. Consult the existing source details.", locale)
    else:
        missing = [identifier for identifier in ids if identifier not in registry]
        binding = "partial" if missing and sources else "unresolved" if missing else "linked"
        text = "\n".join(_text(source.get("title")) + " · " + _text(source.get("url")) for source in sources)
        if missing:
            text += ("\n" if text else "") + _l("일부 기능별 출처 연결이 확인되지 않았습니다.", "Some function-specific source links are not established.", locale)
    return ids, sources, text, binding


def role_comparison_data(records, locale="ko") -> pd.DataFrame:
    """Cross exact recorded EN function labels with the supplied materials.

    Composite/candidate labels are never split or promoted. Dosage forms are
    independent material context in tooltips, not role-to-form associations.
    The pure builder keeps all input materials; the UI displays at most five.
    """
    supplied = records if isinstance(records, Sequence) and not isinstance(records, (str, bytes)) else []
    materials, role_order, aliases = [], [], {}
    for position, record in enumerate(supplied, 1):
        if not isinstance(record, Mapping):
            continue
        functions, complete = _functions(record)
        for item in functions:
            role = item["en"]
            if role not in aliases:
                role_order.append(role)
                aliases[role] = []
            ko = _text(item.get("ko"))
            if ko and ko not in aliases[role]:
                aliases[role].append(ko)
        name = _text(record.get("name_en" if locale == "en" else "name_ko")) or _text(record.get("name_en")) or _text(record.get("id"))
        short_name = name if len(name) <= 10 else name[:10] + "…"
        forms = record.get("dosage_forms")
        context = "\n".join(_local(item, locale) for item in forms if _local(item, locale)) if isinstance(forms, list) else ""
        materials.append({"record": record, "functions": functions, "complete": complete,
                          "material_id": _text(record.get("id")), "material_name": name,
                          "material_axis": f"{position:02d} · {short_name}", "form_context": context,
                          "grade_note": _local(record.get("grade_note"), locale)})
    rows = []
    for role in role_order:
        role_aliases = " / ".join(aliases[role])
        label = role if locale == "en" else role_aliases or role
        for material in materials:
            record = material["record"]
            items = [item for item in material["functions"] if item["en"] == role]
            state = "listed" if items else "not_listed" if material["complete"] else "unknown"
            state_label = _l(*_STATES[state][:2], locale)
            ids, sources, source_text, binding = _source_info(record, items, locale) if items else ([], [], "", "not_applicable")
            basis = _text(record.get("reference_basis"))
            basis_labels = {
                "historical_book": ("기존 도서 요약 항목", "Historical-book summary entry"),
                "external_material_sources": ("외부 물성 자료 기반 항목", "External-material-source entry"),
            }
            rows.append({"role_en": role, "role_label": label, "role_ko_aliases": role_aliases,
                         **{key: material[key] for key in ("material_id", "material_name", "material_axis", "form_context", "grade_note")},
                         "state": state, "state_label": state_label, "glyph": _STATES[state][2],
                         "item_role_en": "\n".join(item["en"] for item in items),
                         "item_role_ko": "\n".join(_text(item.get("ko")) for item in items),
                         "reference_basis": basis,
                         "reference_basis_label": _l(*basis_labels.get(basis, ("자료 기반 미기록", "Reference basis not recorded")), locale),
                         "role_source_ids": ids, "role_sources": sources, "role_source_text": source_text,
                         "source_binding": binding, "function_items": [deepcopy(dict(item)) for item in items],
                         "scope_note": _l("기재 없음은 부적합·사용 불가 판정이 아닙니다. 제형은 품목별 독립 맥락이며 역할과 직접 연결된 자료가 아닙니다. 품목의 전체 출처를 각 기능의 직접 근거로 간주하지 않습니다.",
                                          "Absence does not establish unsuitability or prohibited use. Dosage forms are independent material context, not role-linked evidence. Record-wide sources are not automatically direct evidence for each function.", locale)})
    frame = pd.DataFrame(rows, columns=_COLUMNS)
    frame.attrs["role_order"] = role_order
    frame.attrs["materials"] = [{key: material[key] for key in ("material_id", "material_name", "material_axis")} |
                               {"functions_complete": material["complete"], "recorded_role_count": len({item["en"] for item in material["functions"]})}
                               for material in materials]
    frame.attrs["meaning"] = "Recorded function labels only; not suitability, interchangeability or role-to-dosage-form relationships."
    return frame


def render_role_comparison(records, *, key_prefix) -> None:
    """Display a nominal role matrix without writing model or export state."""
    selected = list(records)[:5] if isinstance(records, Sequence) and not isinstance(records, (str, bytes)) else []
    if not selected:
        return
    locale = language()
    frame = role_comparison_data(selected, locale)
    heading = _l("역할을 나란히 비교", "Compare recorded roles", locale)
    st.html('<h3 class="tg-excipient-role-heading" style="font-size:18px;line-height:1.5;margin:12px 0 8px;font-weight:650">' + escape(heading) + '</h3>')
    st.caption(_l("● 역할 기재 · — 현재 자료에 기재 없음 · ? 미기록",
                  "● Role recorded · — not recorded in current data · ? unavailable", locale))
    if frame.empty:
        st.info(_l("현재 선택에 비교할 원문 영문 기능명이 없습니다. 기능 미기재와 사용 불가는 서로 다릅니다.",
                   "No original English function labels are available for this selection. Missing role entries do not mean prohibited use.", locale))
        return
    role_order = frame.attrs["role_order"]
    labels = dict(zip(frame["role_en"], frame["role_label"]))
    materials = [item["material_axis"] for item in frame.attrs["materials"]]
    tooltips = [alt.Tooltip(field + ":N", title=_l(ko, en, locale)) for field, ko, en in (
        ("material_name", "부형제 원명칭", "Original material name"),
        ("role_en", "기준 기능명(원문 EN)", "Exact function label (original EN)"),
        ("state_label", "현재 자료의 기재 상태", "Recorded state in current data"),
        ("item_role_en", "이 품목의 기능 원문 EN", "This material's original function EN"),
        ("item_role_ko", "이 품목의 기능 원문 KO", "This material's original function KO"),
        ("form_context", "품목별 제형 맥락(역할과 직접 연결 아님)", "Independent material form context (not role-linked)"),
        ("grade_note", "원문 등급·사용 범위", "Original grade and scope notes"),
        ("reference_basis_label", "품목 자료의 기반", "Material reference basis"),
        ("role_source_text", "역할 항목에 연결된 참고 자료", "References linked to the role item"),
        ("scope_note", "해석 범위", "Interpretation scope"),
    )]
    base = alt.Chart(frame.drop(columns=["role_source_ids", "role_sources", "function_items"])).encode(
        x=alt.X("material_axis:N", title=None, sort=materials,
                axis=alt.Axis(labelAngle=-45, labelAlign="right", labelLimit=90, labelFontSize=13, labelPadding=7)),
        y=alt.Y("role_en:N", title=None, sort=role_order,
                axis=alt.Axis(labelLimit=130, labelFontSize=13, labelPadding=6,
                              labelExpr="(" + json.dumps(labels, ensure_ascii=True) + ")[datum.label]")),
        tooltip=tooltips,
    )
    cells = base.mark_rect(stroke="white", strokeWidth=3, cornerRadius=4).encode(
        color=alt.Color("state:N", title=None, scale=alt.Scale(domain=list(_STATES), range=["#CBE4E6", "#F1F3F5", "#E2E8EE"]), legend=None))
    glyphs = base.mark_text(fontSize=16, fontWeight=600, color="#294B5B").encode(text="glyph:N")
    chart = ((cells + glyphs).properties(height=alt.Step(40), padding={"left": 2, "right": 8, "top": 5, "bottom": 2})
             .configure_view(stroke=None))
    st.altair_chart(chart, width="stretch", theme=None, key=key_prefix + ":role_comparison",
                    alt=_l("부형제 원문 기능 기재 비교. ● 원문 기재, — 현재 자료의 기재 없음, ? 자료 미기록. 역할과 제형의 직접 관계나 사용 적합성을 판정하지 않습니다.",
                           "Recorded excipient function comparison: ● recorded, — not recorded, ? data unavailable. No role-to-form relationship or suitability verdict is inferred.", locale))
