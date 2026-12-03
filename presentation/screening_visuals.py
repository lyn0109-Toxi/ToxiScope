"""Labelled graphics for recorded rule execution and descriptive structure."""
from html import escape
import math

import streamlit as st

from .icons import svg_icon, icon_heading, note
from .screening_data import executed_rule_coverage, structural_feature_counts, evidence_record_composition
from core.structure import audit_rule_atoms


_RULE_LABELS = {
    "Aromatic Amine": "방향족 아민",
    "Fused-Ring Aromatic Amine": "융합고리 방향족 아민",
    "Nitro Group": "니트로기",
    "Epoxide / Aziridine": "에폭사이드 · 아지리딘",
    "Alkyl Halide / Acyl Halide": "알킬 · 아실 할라이드",
}


def render_screening_banner(result, *, rule_atom_audit=None):
    rule_atom_audit = audit_rule_atoms(result) if rule_atom_audit is None else rule_atom_audit
    coverage = executed_rule_coverage(result)
    atom_status = rule_atom_audit.get("status")
    if atom_status in {"failed", "unavailable"}:
        coverage = executed_rule_coverage(None)
    status = coverage.attrs.get("execution_status")
    completed = coverage[coverage["실행 상태"] == "completed"] if not coverage.empty else coverage
    count = int((completed["일치 수"] > 0).sum()) if not completed.empty else 0
    if coverage.empty:
        heading = "구조·강조 기록 확인 필요" if atom_status == "failed" else "실행 범위 확인이 필요합니다"
        description = "저장된 원자·규칙 기록을 확인하지 못해 강조를 보류했습니다. 다시 분석해 주세요."
    elif status == "completed":
        heading = f"실행 규칙 {len(completed)}개 · 일치 {count}개"
        description = "변이원성 미확정 · ICH M7 분류는 전문가 검토 필요"
    else:
        heading = f"규칙 실행 {len(completed)}/{len(coverage)}개 · 추가 확인 필요"
        description = "일부 규칙의 실행이 확인되지 않아 전체 미일치 결과를 확정할 수 없습니다."
    records = result.get("evidence_objects")
    record_count = str(len(records)) if isinstance(records, list) else "미확인"
    atoms = rule_atom_audit.get("trusted_highlight_atoms")
    atom_label = f"규칙 강조 원자 {len(atoms)}" if atom_status == "passed" and isinstance(atoms, list) else "규칙 강조 보류"
    st.html(f'''<section class="tg-result" aria-label="구조 선별 요약">
<span class="tg-result-symbol">{svg_icon("scan", 27)}</span>
<div class="tg-result-copy"><p class="tg-eyebrow">STRUCTURAL RULE SCREEN</p>
<h2>{escape(heading)}</h2><p>{escape(description)}</p></div>
<div class="tg-result-meta"><span>{escape(atom_label)}</span><span>패키지 기록 {escape(record_count)}</span></div>
</section>''')
    return coverage


def render_structure_features(smiles):
    frame = structural_feature_counts(smiles)
    if frame.empty:
        st.caption("구조 특징을 계산하지 못했습니다.")
        return frame
    cells = "".join(f'<div class="tg-feature"><b>{int(row["개수"])}</b>{escape(row["구조 특징"])}</div>'
                    for row in frame.to_dict("records"))
    st.html(f'<div class="tg-feature-grid" aria-label="계산된 구조 특징">{cells}</div>')
    st.caption("RDKit 구조 기술 · 독성 점수 아님")
    with st.popover("구조 특징의 정의", icon=":material/info:"):
        for row in frame.to_dict("records"):
            st.write(f'**{row["구조 특징"]}** · {row["정의"]}')
    return frame


def render_rule_coverage(coverage, features):
    icon_heading("확인한 규칙", "scan")
    if coverage.empty:
        st.info("실행 범위 미확인 · 재분석이 필요합니다.")
        return
    rows = []
    for row in coverage.to_dict("records"):
        state, count = row["실행 상태"], row["일치 수"]
        if state == "completed":
            label, tone = (f"일치 · {int(count)}", "matched") if count > 0 else ("미일치 · 0", "")
        else:
            label, tone = ("실행 오류" if state == "failed" else "미실행"), ""
        name = _RULE_LABELS.get(row["규칙"], row["규칙"])
        rows.append(f'<div class="tg-rule"><span class="tg-rule-label">{svg_icon("scan", 16)}'
                    f'<span title="{escape(row["규칙"], quote=True)}">{escape(name)}</span></span>'
                    f'<span class="tg-rule-state {tone}">{escape(label)}</span></div>')
    st.html('<div class="tg-rule-list" aria-label="기록된 규칙별 실행 결과">' + "".join(rows) + '</div>')
    st.caption("실행한 SMARTS 패턴의 범위 · 전체 독성의 평가 범위는 미검증")
    if not features.empty:
        amide = features[features["feature_id"] == "amide"]
        amine = coverage[(coverage["규칙"] == "Aromatic Amine") & (coverage["실행 상태"] == "completed")]
        if not amide.empty and int(amide.iloc[0]["개수"]) > 0 and not amine.empty:
            rule = amine.iloc[0]
            if rule["일치 수"] == 0 and "!$(NC=O)" in rule["SMARTS"]:
                note("아미드 결합이 확인됩니다. 현재 방향족 아민 규칙에는 NC=O 질소를 제외하는 조건이 포함됩니다.", "molecule")
                st.caption("구조와 규칙 정의의 설명 · 생물학적 시험 결과 아님")
    with st.expander("규칙 원문·실행 기록", icon=":material/code:"):
        st.caption(f'기록된 규칙 집합: {coverage.attrs.get("ruleset_version", "미기록")} · 현재 규칙을 과거 결과에 덧붙이지 않습니다.')
        st.dataframe(coverage.drop(columns=["matched_atoms"], errors="ignore"), hide_index=True, width="stretch",
                     alt="현재 결과에 함께 기록된 각 SMARTS 규칙의 실행 상태와 실제 일치 수")


def render_record_inventory(result):
    icon_heading("근거 기록의 출처", "layers")
    frame = evidence_record_composition(result)
    if frame.attrs.get("availability") != "available":
        st.info("패키지 기록을 확인할 수 없습니다.")
        return
    icons = {"rule_screen": "scan", "unverified_local": "document", "other": "layers"}
    labels = {"rule_screen": "규칙 스크리닝 기록", "unverified_local": "미검증 로컬 기록", "other": "기타 기록"}
    counts = dict(zip(frame["bucket_id"], frame["기록 수"]))
    cards = "".join(f'<article class="tg-record">{svg_icon(icons.get(row["bucket_id"], "document"))}'
                    f'<p>{escape(row["근거 구분"])}</p><strong>{int(row["기록 수"])}</strong></article>'
                    for row in [{"bucket_id": key, "근거 구분": label, "기록 수": counts.get(key, 0)} for key, label in labels.items()])
    st.html(f'<div class="tg-record-grid" aria-label="현재 패키지의 기록 분류">{cards}</div>')
    st.caption("현재 패키지의 기록 수 · 앱 생성 로그는 독립된 시험 근거가 아닙니다.")


def render_review_next_step():
    st.html(f'<div class="tg-next">{svg_icon("route", 28)}<div><strong>다음 검토 · 시험자료와 출처 연결</strong>'
            '<p>연결된 자료의 관찰·예측 구분과 비교 범위를 확인하세요.</p></div></div>')


def render_reference_calculation(ttc, expected_version):
    icon_heading("일반 참고값 · 단위 환산", "scale")
    if not isinstance(ttc, dict) or ttc.get("calculation_version") != expected_version:
        st.info("이전 계산 형식입니다. 다시 분석한 뒤 참고값을 확인하세요.")
        return
    if ttc.get("calculation_status") != "calculated":
        st.warning("유효한 입력 용량이 없어 참고농도를 계산하지 않았습니다.")
        return
    dose, limit, ppm = ttc.get("daily_dose_mg"), ttc.get("limit_ug_day"), ttc.get("limit_ppm_unrounded")
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0 for value in (dose, limit, ppm)):
        st.info("계산 입력과 단위를 확인해야 합니다.")
        return
    if not math.isclose(ppm, limit * 1000 / dose, rel_tol=1e-12):
        st.warning("단위 환산값과 입력 스냅샷이 일치하지 않습니다. 다시 분석해 주세요.")
        return
    a, b, c = st.columns(3)
    a.metric("입력 용량 스냅샷", f"{dose:g} mg/day", icon=":material/edit_note:")
    b.metric("일반 참고 섭취량", f"{limit:g} µg/day", icon=":material/table_chart:")
    c.metric("단위 환산값", f"{ppm:.8g} ppm", icon=":material/calculate:")
    st.code(f"{limit:g} µg/day × 1000 ÷ {dose:g} mg/day = {ppm:.8g} µg/g (ppm)", language="text")
    st.caption(f'계산에 사용한 기간: {ttc.get("duration_days", "미기록")} dosing days · 일반 표의 기간 구분을 근사한 기존 기본값 · 실제 투여기간 미확인')
    st.caption("불순물의 물질별 허용섭취량·제품 규격·실측 농도·용량 권고를 정한 결과가 아닙니다.")
    with st.expander("환산 근거·적용 조건", icon=":material/menu_book:"):
        st.write(ttc.get("dose_basis"))
        for limitation in ttc.get("limitations", []):
            st.write("• " + limitation)
        st.caption(ttc.get("calculation_version"))
        if ttc.get("reference_source_url"):
            st.link_button("ICH M7(R2) 일반 표 · 참고 원문", ttc["reference_source_url"], icon=":material/open_in_new:")
