"""Material properties, chemical representations and condition-specific effects."""
from __future__ import annotations

from copy import deepcopy
from html import escape
from xml.etree import ElementTree as ET

import streamlit as st

from core.excipient_materials import FACTORS, structure_view
from .i18n import language, selectbox as localized_selectbox, tabs as localized_tabs, t
from .molecule import render_molecule_svg
from .result_guide import render_result_guide
from .excipient_graphics import (
    install_styles, environment_map_html, property_cards_html, form_cards_html,
    comparison_matrix_html, environmental_detail_html, compatibility_html, selected_comparison_html,
)

_FACTOR_LABELS = {
    "moisture": ("수분·습도", "Water and humidity"),
    "heat": ("온도·열", "Temperature and heat"),
    "light": ("빛", "Light"),
    "oxidation": ("산소·산화", "Oxygen and oxidation"),
    "ph": ("pH·전해질", "pH and electrolytes"),
    "mechanical": ("혼합·전단·압축", "Mixing, shear and compaction"),
}
_STATUS_LABELS = {
    "sensitive": ("취약성 보고", "Sensitivity reported"),
    "conditional": ("조건에 따라 영향", "Condition-dependent effect"),
    "not_established": ("자료 미확인", "Not established"),
}


def local(value) -> str:
    if isinstance(value, dict):
        return str(value.get(language()) or value.get("en") or value.get("ko") or "")
    return str(value or "")


def mass_text(variant: dict) -> str:
    mass = variant["molecular_weight"]
    if mass.get("range_min") is not None and mass.get("range_max") is not None:
        low, high = (format(mass[key], ",.10f").rstrip("0").rstrip(".")
                     for key in ("range_min", "range_max"))
        return f"{low}–{high} {mass['unit']}"
    if mass.get("value") is None:
        return t("고정값 없음", "No single fixed value")
    return f"{mass['value']:,.2f} {mass['unit']}"


def statistic_label(statistic: str) -> str:
    labels = {
        "Mn (manufacturer typical; measured in THF)": "수평균 분자량 Mn · 제조사 전형값 · THF 측정",
        "Mw (SEC-MALLS; BASF June 2026)": "중량평균 분자량 Mw · SEC-MALLS · BASF 2026년 6월",
        "Mw (SEC/MALLS)": "중량평균 분자량 Mw · SEC/MALLS",
        "Mw (SEC/light scattering)": "중량평균 분자량 Mw · SEC/광산란",
        "Mw (manufacturer typical)": "중량평균 분자량 Mw · 제조사 전형값",
        "Mw (manufacturer typical; LF Food)": "중량평균 분자량 Mw · 제조사 전형값 · LF Food 등급",
        "manufacturer approximate average (not explicitly Mw/Mn)": "제조사 근사 평균 · Mw/Mn 미명시",
        "manufacturer average-mass specification (not explicitly Mw/Mn)": "제조사 평균분자량 규격 · Mw/Mn 미명시",
    }
    return statistic if language() == "en" else labels.get(statistic, "통계 유형·측정법은 원자료 참조")


def mass_basis(variant: dict) -> str:
    mass = variant["molecular_weight"]
    basis = local(mass["basis"])
    statistic = mass.get("statistic")
    if statistic:
        label = statistic_label(statistic)
        if label not in basis:
            basis += " [" + label + "]"
    return basis


def formula_text(variant: dict) -> str:
    return local(variant.get("formula_display", variant["formula"]))


def scope_label(scope: str) -> str:
    return t(*{
        "reference_chemical_species": ("참고 화학종 구조", "Reference chemical species"),
        "parent_backbone_fragment": ("부모 골격의 일부", "Parent backbone fragment"),
        "repeat_unit_schematic": ("반복단위 모식도", "Repeat-unit schematic"),
        "composition_description": ("조성·구조 설명", "Composition description"),
        "major_component_reference": ("주성분 참고 구조", "Major-component reference"),
        "representative_mixture_component": ("혼합물의 대표 성분", "Representative mixture component"),
        "representative_fragment": ("대표 구조의 일부", "Representative fragment"),
        "representative_components": ("주성분 구조 예시", "Representative components"),
        "structural_class_schematic": ("구조 유형 모식도", "Structural-class schematic"),
    }.get(scope, ("참고 구조 설명", "Reference structure description")))


def _citations(ids, registry):
    return " ".join(f"[S{registry[identifier][0]}]({registry[identifier][1]['url']})"
                    for identifier in dict.fromkeys(ids) if identifier in registry)


def _cell(value):
    return str(value).replace("|", r"\|").replace("\n", " ")


def _table(headers, rows):
    parts = ["| " + " | ".join(_cell(h) for h in headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    parts.extend("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows)
    st.markdown("\n".join(parts))


def structure_svg(view: dict) -> str | None:
    """Use standard chemistry drawing, while labelling model fragments honestly."""
    from rdkit import Chem

    if not view.get("smiles"):
        return None
    mol = Chem.MolFromSmiles(view["smiles"])
    if mol is None:
        return None
    svg = render_molecule_svg(mol, width=720, height=330)
    if not svg:
        return None
    root = ET.fromstring(svg)
    namespace = {"svg": "http://www.w3.org/2000/svg"}
    root.find("svg:title", namespace).text = local(view["title"])
    root.find("svg:desc", namespace).text = local(view["caption"]) + " " + scope_label(view["scope"])
    return ET.tostring(root, encoding="unicode")


def render_material_profile(record, workspace, prefix):
    profile = record.get("material_profile")
    if not profile:
        st.info(t("물성 자료가 연결되지 않았습니다.", "No material-property profile is connected."))
        return
    install_styles()
    locale = language()
    sources = {source["id"]: (index, source) for index, source in enumerate(profile["sources"], 1)}
    variants = profile["identity_variants"]
    key = prefix + "material_variant:" + record["id"]
    saved = workspace.setdefault("material_variants", {}).get(record["id"], 0)
    index = st.session_state.get(key, saved)
    if not isinstance(index, int) or not 0 <= index < len(variants):
        index = 0
    st.session_state[key] = index
    labels = {number: local(variant["name"]) for number, variant in enumerate(variants)}
    if len(variants) > 1:
        index = localized_selectbox(t("참고 화학종·등급", "Reference chemical form or grade"), list(labels),
                                   format_func=labels.__getitem__, key=key)
    workspace["material_variants"][record["id"]] = index
    variant = variants[index]
    view = structure_view(profile, index)
    render_result_guide("excipient")
    left, right = st.columns([1, 1.45], gap="large")
    with left:
        st.caption(local(profile["material_type"]))
        st.markdown(t("#### 분자량·분자식", "#### Molecular weight and formula"))
        st.metric(t("선택 형태의 분자량", "Molecular weight for the selected form"), mass_text(variant), border=True)
        st.html('<div class="tx-exc-formula">' + escape(formula_text(variant)) + '</div>')
        st.caption(mass_basis(variant))
        st.caption(t("근거: ", "Sources: ") + _citations(variant.get("source_ids", []), sources))
    with right:
        st.markdown("#### " + local(view["title"]))
        svg = structure_svg(view)
        if svg:
            st.markdown('<div class="tg-molecule-stage tx-exc-structure" style="aspect-ratio:720/330;">' + svg + '</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="tx-exc-composition"><strong>' + escape(formula_text(variant)) + '</strong><span>' +
                        escape(t("단일 분자 그림 대신 조성과 구조 설명을 제공합니다.",
                                 "Composition and structure are described instead of a single-molecule drawing.")) + '</span></div>', unsafe_allow_html=True)
        st.caption(scope_label(view["scope"]))
        if view["scope"] not in {"reference_chemical_species", "composition_description"}:
            st.caption(t("전체 원료 구조가 아닌 예시입니다. 생략 범위는 아래 설명에서 확인하세요.",
                         "An illustration rather than the complete material. See the omitted features below."))
        if variant.get("graph_formula_units", 1) != 1:
            st.caption(t("그림: 화학식 단위 {n}개 · 분자량: 단위 1개 기준",
                         "Graph: {n} formula units · molar mass: per formula unit", n=variant["graph_formula_units"]))
    with st.expander(t("분자량·구조의 의미와 근거", "Molecular-weight and structure scope")):
        st.write(local(view["caption"]))
        st.write(local(profile["structure"]["description"]))
        repeat = profile["structure"].get("repeat_unit_display", profile["structure"].get("repeat_unit"))
        if repeat:
            st.code(local(repeat), language=None)
        if profile["structure"].get("substituent_note"):
            st.write(local(profile["structure"]["substituent_note"]))
        if profile["structure"]["kind"] == "polymer":
            st.caption(t("반복단위 질량과 전체 사슬의 평균분자량은 다릅니다.",
                         "Repeat-unit mass and whole-chain average mass are different quantities."))
        st.caption(t("구조 근거: ", "Structure sources: ") + _citations(view.get("source_ids", []), sources))
    workspace["reference_view"] = {
        "record_id": record["id"], "identity_variant_index": index,
        "identity_variant_name": deepcopy(variant["name"]),
        "structure_scope": view["scope"], "material_identity_verified": False,
        "graph_formula_units": variant.get("graph_formula_units", 1),
    }
    st.markdown(t("#### 환경별 영향", "#### Environmental effects"))
    st.markdown(environment_map_html(profile, locale), unsafe_allow_html=True)
    phys, forms, environment, compatibility, references = localized_tabs([
        t("물리화학적 특성", "Physicochemical properties"),
        t("형태·분자량 비교", "Forms and molecular weights"),
        t("환경 취약성", "Environmental sensitivity"),
        t("배합·보관", "Compatibility and storage"),
        t("물성 출처", "Property sources"),
    ], key=prefix + "material_tabs:" + record["id"])
    with phys:
        st.markdown(property_cards_html(profile, locale), unsafe_allow_html=True)
        with st.expander(t("물성 전체 표·측정 조건", "Complete property table and conditions")):
            _table([t("특성", "Property"), t("값·특징", "Value or behavior"),
                    t("등급·측정 조건", "Grade and measurement conditions"), t("근거", "Sources")],
                   [[local(item["property"]), local(item["value"]), local(item["conditions"]),
                     _citations(item.get("source_ids", []), sources)] for item in profile["physicochemical"]])
    with forms:
        st.markdown(form_cards_html(profile, locale), unsafe_allow_html=True)
        with st.expander(t("형태별 전체 표·값의 기준", "Complete form table and value basis")):
            _table([t("화학종·등급", "Form or grade"), t("분자식·조성식", "Formula"), t("분자량", "Molecular weight"),
                    t("값의 의미·범위", "Basis and scope"), t("근거", "Sources")],
                   [[local(item["name"]), formula_text(item), mass_text(item), mass_basis(item),
                     _citations(item.get("source_ids", []), sources)] for item in variants])
    with environment:
        st.markdown(environmental_detail_html(profile, locale), unsafe_allow_html=True)
    with compatibility:
        st.markdown(compatibility_html(profile, locale), unsafe_allow_html=True)
    with references:
        st.caption(t("출처 제목은 대조를 위해 원어로 보존합니다.", "Source titles are retained in their original language for verification."))
        types = {"database": t("공개 데이터베이스", "Public database"),
                 "official_database": t("공식 데이터베이스", "Official database"),
                 "manufacturer": t("제조사 자료", "Manufacturer document"),
                 "official_monograph": t("공식 모노그래프", "Official monograph")}
        for number, source in sources.values():
            with st.expander(t("출처 {n} · {kind}", "Source {n} · {kind}", n=number,
                               kind=types.get(source["source_type"], t("원문 자료", "Original document")))):
                st.markdown(f"[{escape(source['title'])}]({source['url']})")
                st.caption(t("조회 {date}", "Accessed {date}", date=source["accessed"]))


def render_material_comparison(records, prefix):
    """Keep measurement scope and primary sources with every compared claim."""
    labels = {"molecular_weight": t("분자량·화학종", "Molecular weights and forms")}
    labels.update({factor: t(*_FACTOR_LABELS[factor]) for factor in FACTORS})
    key = prefix + "material_comparison_field"
    selected = st.session_state.get(key, "moisture")
    if selected not in labels:
        selected = "moisture"
    st.session_state[key] = selected
    field = localized_selectbox(t("물성·환경 조건 비교", "Compare material properties and conditions"),
                               list(labels), format_func=labels.__getitem__, key=key)
    install_styles()
    st.markdown(comparison_matrix_html(records, language()), unsafe_allow_html=True)
    st.markdown(selected_comparison_html(records, field, language()), unsafe_allow_html=True)
    rows = []
    for record in records:
        profile = record["material_profile"]
        sources = {source["id"]: (index, source) for index, source in enumerate(profile["sources"], 1)}
        name = record["name_en"] if language() == "en" else record["name_ko"]
        if field == "molecular_weight":
            for variant in profile["identity_variants"]:
                rows.append([name + " · " + local(variant["name"]), mass_text(variant),
                             mass_basis(variant),
                             _citations(variant.get("source_ids", []), sources)])
        else:
            item = next(item for item in profile["vulnerabilities"] if item["factor"] == field)
            rows.append([name + " · " + t(*_STATUS_LABELS[item["status"]]), local(item["effect"]),
                         local(item["conditions"]) + " " + local(item["handling"]),
                         _citations(item.get("source_ids", []), sources) or t("자료 미확인", "Not established")])
    # The complete condition-linked evidence remains one expansion away.
    with st.expander(t("선택 조건의 상세 비교·근거", "Detailed comparison and supporting sources")):
        _table([t("부형제·범위", "Excipient and scope"), labels[field],
                t("조건·값의 의미", "Conditions and basis"), t("해당 자료", "Supporting sources")], rows)
    st.caption(t("물성 비교의 링크는 각 조건의 근거입니다. 요약의 출처와 함께 항목별 근거를 확인하세요.",
                 "Links in this material comparison support each stated condition. Review claim-level evidence alongside the summary references."))
