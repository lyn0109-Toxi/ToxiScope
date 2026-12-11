"""Material properties, chemical representations and condition-specific effects."""
from __future__ import annotations

from copy import deepcopy
from html import escape
from xml.etree import ElementTree as ET

import streamlit as st

from core.excipient_materials import FACTORS, structure_view
from .i18n import language, selectbox as localized_selectbox, tabs as localized_tabs, t
from .molecule import render_molecule_svg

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


def mass_basis(variant: dict) -> str:
    mass = variant["molecular_weight"]
    basis = local(mass["basis"])
    statistic = mass.get("statistic")
    if statistic and statistic not in basis:
        basis += " [" + statistic + "]"
    return basis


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
    root.find("svg:desc", namespace).text = local(view["caption"]) + " " + view["scope"]
    return ET.tostring(root, encoding="unicode")


def render_material_profile(record, workspace, prefix):
    profile = record.get("material_profile")
    if not profile:
        st.info(t("물성 자료가 연결되지 않았습니다.", "No material-property profile is connected."))
        return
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
    st.caption(local(profile["material_type"]))
    left, right = st.columns([1, 1.35])
    with left:
        st.markdown(t("#### 분자량·분자식", "#### Molecular weight and formula"))
        st.write("**" + local(variant["name"]) + "**")
        st.metric(t("선택 형태의 분자량", "Molecular weight for the selected form"), mass_text(variant))
        st.code(str(variant["formula"]), language=None)
        st.write(mass_basis(variant))
        st.caption(t("근거: ", "Sources: ") + _citations(variant.get("source_ids", []), sources))
        if profile["structure"]["kind"] == "polymer":
            st.caption(t("고분자의 반복단위 질량과 전체 사슬의 평균분자량은 다릅니다.",
                         "Repeat-unit mass and average mass of an entire polymer chain are different quantities."))
    with right:
        view = structure_view(profile, index)
        st.markdown("#### " + local(view["title"]))
        svg = structure_svg(view)
        if svg:
            st.markdown('<div class="tg-molecule-stage" style="aspect-ratio:720/330;">' + svg + '</div>', unsafe_allow_html=True)
        else:
            st.info(t("이 형태의 검증된 2D 구조 표기를 확보하지 못했습니다.",
                      "A verified 2D representation is not available for this form."))
        st.caption(local(view["caption"]))
        st.caption(t("구조 근거: ", "Structure sources: ") + _citations(view.get("source_ids", []), sources))
    st.write(local(profile["structure"]["description"]))
    if profile["structure"].get("repeat_unit"):
        st.code(str(profile["structure"]["repeat_unit"]), language=None)
    if profile["structure"].get("substituent_note"):
        st.write(local(profile["structure"]["substituent_note"]))
    # This is an exploration choice, independent of the user's material identity.
    workspace["reference_view"] = {
        "record_id": record["id"], "identity_variant_index": index,
        "identity_variant_name": deepcopy(variant["name"]),
        "structure_scope": view["scope"], "material_identity_verified": False,
        "graph_formula_units": variant.get("graph_formula_units", 1),
    }

    active = [t(*_FACTOR_LABELS[item["factor"]]) for item in profile["vulnerabilities"]
              if item["status"] != "not_established"]
    st.caption(t("조건별 검토 항목: {factors}", "Condition-specific review: {factors}", factors=" · ".join(active)))
    phys, forms, environment, compatibility, references = localized_tabs([
        t("물리화학적 특성", "Physicochemical properties"),
        t("형태·분자량 비교", "Forms and molecular weights"),
        t("환경 취약성", "Environmental sensitivity"),
        t("배합·보관", "Compatibility and storage"),
        t("물성 출처", "Property sources"),
    ], key=prefix + "material_tabs:" + record["id"])
    with phys:
        _table([t("특성", "Property"), t("값·특징", "Value or behavior"),
                t("등급·측정 조건", "Grade and measurement conditions"), t("근거", "Sources")],
               [[local(item["property"]), local(item["value"]), local(item["conditions"]),
                 _citations(item.get("source_ids", []), sources)] for item in profile["physicochemical"]])
    with forms:
        _table([t("화학종·등급", "Form or grade"), t("분자식·조성식", "Formula"), t("분자량", "Molecular weight"),
                t("값의 의미·범위", "Basis and scope"), t("근거", "Sources")],
               [[local(item["name"]), item["formula"], mass_text(item), mass_basis(item),
                 _citations(item.get("source_ids", []), sources)] for item in variants])
    with environment:
        st.caption(t("취약성 보고·조건 영향·자료 미확인을 구분합니다. 자료 미확인은 그 환경에서 안정하다는 뜻이 아닙니다.",
                     "Reported sensitivity, conditional effects and missing evidence are distinct. Missing evidence does not establish stability."))
        ordered = {item["factor"]: item for item in profile["vulnerabilities"]}
        for factor in FACTORS:
            item = ordered[factor]
            with st.container(border=True):
                st.markdown("**" + t(*_FACTOR_LABELS[factor]) + " · " + t(*_STATUS_LABELS[item["status"]]) + "**")
                st.write(local(item["effect"]))
                st.write(t("조건·범위: {value}", "Conditions and scope: {value}", value=local(item["conditions"])))
                st.write(t("취급·검토: {value}", "Handling and review: {value}", value=local(item["handling"])))
                if item.get("source_ids"):
                    st.caption(t("근거: ", "Sources: ") + _citations(item["source_ids"], sources))
    with compatibility:
        for item in profile["incompatibilities"]:
            st.markdown("**" + local(item["partner"]) + "**")
            st.write(local(item["effect"]))
            st.caption(local(item["conditions"]) + " " + _citations(item.get("source_ids", []), sources))
        st.markdown(t("#### 보관·포장", "#### Storage and packaging"))
        st.write(local(profile["storage"]))
        st.caption(t("근거: ", "Sources: ") + _citations(profile["storage"].get("source_ids", []), sources))
    with references:
        types = {"database": t("공개 데이터베이스", "Public database"),
                 "official_database": t("공식 데이터베이스", "Official database"),
                 "manufacturer": t("제조사 자료", "Manufacturer document"),
                 "official_monograph": t("공식 모노그래프", "Official monograph")}
        for number, source in sources.values():
            st.markdown(f"**S{number}. [{escape(source['title'])}]({source['url']})**")
            st.caption(types.get(source["source_type"], source["source_type"]) + " · " +
                       t("조회 {date}", "Accessed {date}", date=source["accessed"]))
        st.caption(t("제조사·등급별 수치는 그 자료의 조건에 해당합니다. 원료 규격과 공급사 CoA를 함께 확인하세요.",
                     "Manufacturer and grade-specific values apply to the cited conditions. Compare them with the actual material specification and supplier CoA."))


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
    _table([t("부형제·범위", "Excipient and scope"), labels[field],
            t("조건·값의 의미", "Conditions and basis"), t("해당 자료", "Supporting sources")], rows)
    st.caption(t("물성 비교의 링크는 각 조건의 근거입니다. 요약의 출처와 함께 항목별 근거를 확인하세요.",
                 "Links in this material comparison support each stated condition. Review claim-level evidence alongside the summary references."))
