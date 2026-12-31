"""Compare graph-derived descriptors without changing assessment snapshots.

Reference eligibility matches the impurity depiction's stored/fresh graph
binding. None of these calculations establishes substance or sample identity.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import math

import altair as alt
import pandas as pd
import streamlit as st

from core.structure import canonical_molecule_from_smiles
from presentation.i18n import language, selectbox as localized_selectbox


MAX_REFERENCES = 8
METRICS = {
    "molecular_weight": ("분자량", "Molecular weight", "g/mol", False),
    "logp": ("cLogP", "cLogP", "", False),
    "tpsa": ("TPSA", "TPSA", "Å²", False),
    "hbd": ("수소결합 주개 HBD", "H-bond donors HBD", "", True),
    "hba": ("수소결합 받개 HBA", "H-bond acceptors HBA", "", True),
    "rotatable_bonds": ("회전 가능 결합", "Rotatable bonds", "", True),
    "ring_count": ("고리 수", "Ring count", "", True),
}
_IDENTITIES = {
    "available_reference": {"reference_name_linked"},
    "candidate_reference": {"source_linked_candidate"},
    "unverified_stored_graph": {"legacy_unverified", "unclassified"},
    "predicted_graph": {"predicted_graph"},
}
_REASONS = {
    "available": ("제공 그래프의 계산값", "Calculated from the supplied graph"),
    "missing_structure": ("구조 미확인 · 계산하지 않음", "Structure unavailable; not calculated"),
    "invalid_structure": ("구조 처리 실패 · 계산하지 않음", "Structure processing failed; not calculated"),
    "identity_conflict": ("동일성 충돌 · 구조 연결 보류", "Identity conflict; graph link withheld"),
    "unbound_structure": ("저장 구조·점검 연결 미확인", "Stored graph/audit binding not established"),
    "descriptor_failed": ("계산값 미확인", "Descriptor calculation unavailable"),
    "disconnected_graph": ("다단편 입력 · 혼합물·염의 분배계수 모델이 없어 cLogP 보류", "Disconnected graph; cLogP withheld because no mixture/salt partition model is established"),
}
_SCOPES = {
    "available_reference": ("명칭 연결 참고 구조 · 동일성 미확인", "Name-linked reference graph; identity unverified"),
    "candidate_reference": ("명칭·CAS 연결 후보 · 표준품 동일성 미확인", "Name/CAS-linked candidate; standard identity unverified"),
    "unverified_stored_graph": ("미검증 로컬 저장 구조", "Unverified locally stored graph"),
    "predicted_graph": ("반응 규칙 가설 · 생성·검출 미확인", "Reaction-rule hypothesis; formation/detection unverified"),
}


def _l(ko, en, locale):
    return en if locale == "en" else ko


def metric_label(metric: str, locale: str = "ko") -> str:
    ko, en, unit, integer = METRICS[metric]
    name = _l(ko, en, locale)
    if unit:
        return f"{name} ({unit})"
    return name + _l(" (개)", " (count)", locale) if integer else name + _l(" (무차원)", " (dimensionless)", locale)


def _reference_graph(row):
    """Same status/identity/audit/fresh-graph gates as impurity_list._bound_molecule."""
    structure = row.get("structure")
    identity = row.get("identity_status") if isinstance(row.get("identity_status"), str) else ""
    if identity == "identity_conflict" or (isinstance(structure, Mapping) and structure.get("status") == "withheld_identity_conflict"):
        return None, None, "identity_conflict"
    if not isinstance(structure, Mapping) or not structure.get("canonical_smiles"):
        return None, None, "missing_structure"
    status = structure.get("status") if isinstance(structure.get("status"), str) else ""
    if identity not in _IDENTITIES.get(status, set()):
        return None, None, "unbound_structure"
    smiles, fingerprint, audit = structure.get("canonical_smiles"), structure.get("graph_fingerprint"), structure.get("audit")
    if (not isinstance(smiles, str) or not smiles or not isinstance(fingerprint, str) or not fingerprint
            or not isinstance(audit, Mapping) or audit.get("status") != "passed"
            or audit.get("canonical_smiles") != smiles or audit.get("graph_fingerprint") != fingerprint):
        return None, None, "unbound_structure"
    molecule, fresh = canonical_molecule_from_smiles(smiles)
    if molecule is None or fresh.get("status") != "passed":
        return None, fresh, "invalid_structure"
    if fresh.get("canonical_smiles") != smiles or fresh.get("graph_fingerprint") != fingerprint:
        return None, fresh, "unbound_structure"
    return molecule, fresh, "available"


def _descriptors(molecule):
    from rdkit import Chem
    from rdkit.Chem import Descriptors, Lipinski

    single_fragment = len(Chem.GetMolFrags(molecule)) == 1
    values = {
        "molecular_weight": Descriptors.MolWt(molecule),
        "logp": Descriptors.MolLogP(molecule) if single_fragment else None,
        "tpsa": Descriptors.TPSA(molecule),
        "hbd": int(Lipinski.NumHDonors(molecule)),
        "hba": int(Lipinski.NumHAcceptors(molecule)),
        "rotatable_bonds": int(Lipinski.NumRotatableBonds(molecule)),
        "ring_count": int(Lipinski.RingCount(molecule)),
    }
    if not all(math.isfinite(value) for metric, value in values.items() if metric != "logp" or single_fragment):
        raise ValueError("Nonfinite calculated descriptor")
    return values


def _source_fields(row, locale):
    structure = row.get("structure") or {}
    assertions = row.get("source_assertions") or []
    assertions = [item for item in assertions if isinstance(item, Mapping)] if isinstance(assertions, list) else []
    titles = [str(item["title"]) for item in assertions if item.get("title")]
    urls = [str(structure["source_url"])] if isinstance(structure, Mapping) and structure.get("source_url") else []
    urls += [str(item["url"]) for item in assertions if item.get("url")]
    return "\n".join(dict.fromkeys(titles)) or _l("출처 제목 미기록", "Source title not recorded", locale), "\n".join(dict.fromkeys(urls))


def build_property_comparison(parent_smiles, parent_label, impurity_records, *, locale="ko") -> pd.DataFrame:
    """Keep every supplied row, including unavailable rows with missing values.

    Values are unrounded RDKit descriptors of all preserved graph fragments.
    cLogP is withheld for disconnected graphs; no mixture/salt partition model,
    composition or active-parent selection is inferred.
    Input order is retained and no name-to-structure inference is attempted.
    """
    records = impurity_records if isinstance(impurity_records, Sequence) and not isinstance(impurity_records, (str, bytes)) else []
    molecule, audit = canonical_molecule_from_smiles(parent_smiles)
    parent_status = "available" if molecule is not None and audit.get("status") == "passed" else ("missing_structure" if not parent_smiles else "invalid_structure")
    inputs = [("parent", 0, {}, str(parent_label or _l("현재 화합물", "Current compound", locale)), molecule, audit, parent_status)]
    for index, supplied in enumerate(records, 1):
        row = supplied if isinstance(supplied, Mapping) else {}
        name = (row.get("name_en") or row.get("name")) if locale == "en" else (row.get("name_ko") or row.get("name"))
        name = str(name or _l(f"참고 항목 {index}", f"Reference item {index}", locale))
        mol, fresh, status = _reference_graph(row)
        inputs.append((f"reference:{index}:{row.get('row_id', '')}", index, row, name, mol, fresh, status))
    output = []
    for identifier, index, source, name, mol, fresh, status in inputs:
        values = {metric: None for metric in METRICS}
        if status == "available":
            try:
                values = _descriptors(mol)
            except Exception:
                status = "descriptor_failed"
        parent = identifier == "parent"
        structure = source.get("structure") if isinstance(source.get("structure"), Mapping) else {}
        structure_status = structure.get("status") if isinstance(structure.get("status"), str) else ""
        fragments = fresh.get("summary", {}).get("fragment_count") if fresh and status == "available" else None
        logp_status = "disconnected_graph" if status == "available" and fragments > 1 else status
        scope = _l("입력된 현재 구조 · 물질 동일성 확인 아님", "Current supplied graph; substance identity not verified", locale) if parent else _l(*_SCOPES.get(structure_status, ("구조 범위 미확인", "Graph scope not established")), locale)
        if fragments is not None and fragments > 1:
            scope += _l(" · 보존된 전체 다단편 그래프; 개별 성분·혼합비·활성 모체를 선택하지 않음",
                        " · Whole preserved disconnected graph; no component, composition or active parent selected", locale)
        source_titles, source_urls = (_l("입력 구조 · RDKit 계산", "Supplied graph · RDKit calculation", locale), "") if parent else _source_fields(source, locale)
        role = _l("현재 화합물", "Current compound", locale) if parent else _l("참고·후보·가설 구조", "Reference/candidate/hypothesis", locale)
        output.append({"comparison_id": identifier, "source_row_id": str(source.get("row_id", "")), "source_index": index,
                       "series": "parent" if parent else "reference", "series_label": role, "name": name,
                       "chart_label": (_l("현재", "Current", locale) if parent else f"{index:02d}") + " · " + name,
                       "status": status, "status_label": _l(*_REASONS[status], locale), "structure_scope": scope,
                       "logp_status": logp_status, "logp_reason": _l(*_REASONS[logp_status], locale),
                       "identity_status": str(source.get("identity_status", "")), "source_titles": source_titles, "source_urls": source_urls,
                       "canonical_smiles": fresh.get("canonical_smiles") if fresh and status == "available" else None,
                       "graph_fingerprint": fresh.get("graph_fingerprint") if fresh and status == "available" else None,
                       "rdkit_version": fresh.get("rdkit_version") if fresh else None,
                       "fragment_count": fragments,
                       **values})
    frame = pd.DataFrame(output)
    for metric, config in METRICS.items():
        if config[3]:
            frame[metric] = pd.array(frame[metric], dtype="Int64")
    frame.attrs["method"] = "RDKit MolWt, TPSA and Lipinski graph descriptors on all preserved fragments; MolLogP only for a single connected graph. All charges/isotopes retained by strict-smiles.v1."
    frame.attrs["scope"] = "Calculated reference/candidate/hypothesis graph descriptors only; not measured properties, identity, formation, detection or toxicity findings."
    return frame


def build_property_chart(frame: pd.DataFrame, metric: str, selected_ids=None, *, locale="ko"):
    """One raw-value axis per descriptor; parent always retained, eight references maximum."""
    if metric not in METRICS:
        raise ValueError("unknown_property_metric")
    if frame.empty or not ((frame["series"] == "parent") & (frame["status"] == "available") & frame[metric].notna()).any():
        return None
    eligible = frame[(frame["series"] == "reference") & (frame["status"] == "available")]
    chosen = eligible["comparison_id"].tolist()[:MAX_REFERENCES] if selected_ids is None else [item for item in eligible["comparison_id"] if item in selected_ids][:MAX_REFERENCES]
    data = frame[(frame["series"] == "parent") | frame["comparison_id"].isin(chosen)].copy()
    data = data[(data["status"] == "available") & data[metric].notna()].copy()
    if data.empty or not all(math.isfinite(float(value)) for value in data[metric]):
        return None
    integer = METRICS[metric][3]
    value_format = "d" if integer else ".2f"
    data["plot_value"] = data[metric]
    tooltip = [alt.Tooltip("name:N", title=_l("화합물·참고 명칭", "Compound/reference name", locale)),
               alt.Tooltip("plot_value:Q", title=metric_label(metric, locale), format="d" if integer else ".6g"),
               alt.Tooltip("structure_scope:N", title=_l("구조의 범위", "Graph scope", locale)),
               alt.Tooltip("source_titles:N", title=_l("원문 출처", "Original sources", locale)),
               alt.Tooltip("source_urls:N", title=_l("출처 URL", "Source URLs", locale)),
               alt.Tooltip("canonical_smiles:N", title="SMILES")]
    base = alt.Chart(data).encode(
        y=alt.Y("chart_label:N", sort=data["chart_label"].tolist(), title=None, axis=alt.Axis(labelLimit=125, labelFontSize=13, labelPadding=6)),
        x=alt.X("plot_value:Q", title=metric_label(metric, locale), scale=alt.Scale(zero=True), axis=alt.Axis(tickCount=4, labelOverlap=True, tickMinStep=1, format="d") if integer else alt.Axis(tickCount=4, labelOverlap=True)),
        tooltip=tooltip,
    )
    bars = base.mark_bar(size=22, cornerRadiusEnd=3).encode(
        color=alt.Color("series_label:N", title=None, scale=alt.Scale(domain=[_l("현재 화합물", "Current compound", locale), _l("참고·후보·가설 구조", "Reference/candidate/hypothesis", locale)], range=["#168C94", "#849BAA"])))
    positive = base.transform_filter(alt.datum.plot_value >= 0).mark_text(align="left", dx=6, color="#213F4E", fontSize=13).encode(text=alt.Text("plot_value:Q", format=value_format))
    negative = base.transform_filter(alt.datum.plot_value < 0).mark_text(align="right", dx=-6, color="#213F4E", fontSize=13).encode(text=alt.Text("plot_value:Q", format=value_format))
    return ((bars + positive + negative).properties(height=max(140, len(data) * 43), padding={"left": 2, "right": 50, "top": 8, "bottom": 4})
            .configure_view(stroke=None).configure_axis(labelFontSize=13, titleFontSize=14, titlePadding=12, gridColor="#E6EEF1")
            .configure_legend(orient="top", columns=1, labelLimit=240, labelFontSize=13, titleFontSize=13))


def render_property_comparison(parent_smiles, parent_label, impurity_records, *, key_prefix="sar-properties") -> None:
    """Presentation-only selection and chart; assessment/export records are untouched."""
    locale = language()
    frame = build_property_comparison(parent_smiles, parent_label, impurity_records, locale=locale)
    st.caption(_l("RDKit 구조 기반 계산값 비교 · 실측 물성·표준품 동일성·실제 불순물 검출을 뜻하지 않습니다.",
                  "RDKit graph-derived comparison; not measured properties, reference-standard identity or detected impurities.", locale))
    disconnected = frame[(frame["status"] == "available") & (frame["fragment_count"] > 1)]
    if not disconnected.empty:
        st.info(_l("다단편 구조의 cLogP는 보류합니다. 혼합물·염의 분배계수 모델은 없으며, 나머지 물성은 보존된 전체 입력 그래프의 계산값입니다. 개별 성분·혼합비·활성 모체를 자동 선택하지 않습니다.",
                   "cLogP is withheld for disconnected graphs. No mixture/salt partition model is established; other descriptors describe the whole preserved input graph. Individual components, composition and an active parent are not selected automatically.", locale))
    eligible = frame[(frame["series"] == "reference") & (frame["status"] == "available")]
    options = eligible["comparison_id"].tolist()
    names = dict(zip(eligible["comparison_id"], eligible["chart_label"]))
    selection_key, metric_key = key_prefix + ":compounds", key_prefix + ":metric"
    if selection_key in st.session_state:
        st.session_state[selection_key] = [value for value in st.session_state[selection_key] if value in options][:MAX_REFERENCES]
    defaults = None if selection_key in st.session_state else options[:MAX_REFERENCES]
    chosen = st.multiselect(_l("비교할 참고·후보 구조 · 최대 8개", "Reference/candidate graphs to compare · up to eight", locale),
                            options, default=defaults, format_func=names.__getitem__, max_selections=MAX_REFERENCES, key=selection_key,
                            help=_l("현재 화합물은 항상 포함됩니다. 목록은 원본 기록 순서이며 위험 순위가 아닙니다.", "The current compound is always included. Options follow the original record order, not a risk ranking.", locale))
    if st.session_state.get(metric_key, "molecular_weight") not in METRICS:
        st.session_state[metric_key] = "molecular_weight"
    metric = localized_selectbox(_l("비교할 계산 물성", "Calculated property to compare", locale), tuple(METRICS),
                               format_func=lambda value: metric_label(value, locale), key=metric_key)
    chart = build_property_chart(frame, metric, chosen, locale=locale)
    if chart is not None:
        alt_text = _l("구조 기반 계산 물성 비교", "Graph-derived property comparison", locale) + " · " + metric + _l(" · 현재 구조와 참고·후보·가설 구조의 원값; 실측·독성 순위 아님", " · raw descriptor values for current and reference/candidate/hypothesis graphs; not measurements or toxicity rankings", locale)
        st.altair_chart(chart, width="stretch", key=key_prefix + ":chart", alt=alt_text)
    else:
        parent_disconnected = metric == "logp" and ((frame["series"] == "parent") & (frame["logp_status"] == "disconnected_graph")).any()
        st.info(_l("현재 입력은 다단편 구조이므로 cLogP 비교 차트를 보류합니다.", "The current input is a disconnected graph, so its cLogP comparison chart is withheld.", locale) if parent_disconnected else
                _l("현재 화합물 구조의 계산값을 확보하지 못해 비교 차트를 표시하지 않습니다.", "The current graph's descriptors are unavailable, so no comparison chart is displayed.", locale))
    unavailable = frame[(frame["status"] != "available") | frame[metric].isna()].copy()
    if not unavailable.empty:
        st.info(_l(f"구조·연결·물성 적용범위 미확인으로 {len(unavailable)}개 항목의 선택 물성을 보류했습니다. 0으로 대체하지 않습니다.", f"The selected descriptor is withheld for {len(unavailable)} entries because graph, binding or descriptor applicability is not established. Values are not replaced with zero.", locale))
        unavailable["metric_reason"] = unavailable["logp_reason"] if metric == "logp" else unavailable["status_label"]
        st.dataframe(unavailable[["name", "metric_reason", "source_titles"]].rename(columns={"name": _l("항목", "Entry", locale), "metric_reason": _l("계산하지 않은 이유", "Reason not calculated", locale), "source_titles": _l("출처", "Sources", locale)}), hide_index=True, width="stretch")
    label_note = _l("막대 라벨은 정수 개수입니다.", "Bar labels are integer counts.", locale) if METRICS[metric][3] else _l("막대 라벨은 소수 둘째 자리입니다.", "Bar labels use two decimal places.", locale)
    plotted_references = len(frame[(frame["series"] == "reference") & frame["comparison_id"].isin(chosen) & frame[metric].notna()]) if chart is not None else 0
    st.caption(_l(f"유효 참고 구조 {len(options)}개 중 선택 물성 {plotted_references}개 표시 · 값의 크기는 위험·적합성·실제 노출의 순위가 아닙니다. ",
                  f"Showing the selected descriptor for {plotted_references} of {len(options)} eligible reference graphs. Magnitudes do not rank risk, suitability or exposure. ", locale) + label_note +
               _l(" 원값은 아래 표에 보존합니다.", " Raw values remain in the table below.", locale))
    with st.expander(_l("원값·구조 범위·출처", "Raw values, graph scope and sources", locale)):
        shown = frame[(frame["series"] == "parent") | frame["comparison_id"].isin(chosen) | (frame["status"] != "available")]
        columns = ["name", *METRICS, "logp_reason", "status_label", "structure_scope", "canonical_smiles", "source_titles", "source_urls"]
        labels = {"name": _l("화합물·참고 명칭", "Compound/reference name", locale), "status_label": _l("계산 상태", "Calculation status", locale),
                  "logp_reason": _l("cLogP 상태·사유", "cLogP status and reason", locale), "structure_scope": _l("구조의 범위", "Graph scope", locale), "canonical_smiles": "SMILES", "source_titles": _l("출처 제목", "Source titles", locale), "source_urls": _l("출처 URL", "Source URLs", locale)}
        labels.update({metric: metric_label(metric, locale) for metric in METRICS})
        st.dataframe(shown[columns].rename(columns=labels), hide_index=True, width="stretch")
        versions = " / ".join(dict.fromkeys(str(value) for value in shown["rdkit_version"].dropna()))
        st.caption(_l("계산 방법: RDKit MolWt / TPSA / Lipinski. MolLogP는 단일 연결 그래프에서만 계산합니다. 염·전하·동위원소·분리 조각을 제거하지 않습니다. RDKit ",
                      "Methods: RDKit MolWt / TPSA / Lipinski. MolLogP is calculated only for a single connected graph. Salts, charges, isotopes and disconnected fragments are retained. RDKit ", locale) + versions)
