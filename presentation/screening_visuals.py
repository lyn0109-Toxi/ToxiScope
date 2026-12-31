"""Labelled graphics for recorded rule execution and descriptive structure."""
from html import escape
import math
from collections.abc import Mapping

import streamlit as st

from .icons import svg_icon, icon_heading, note
from .screening_data import executed_rule_coverage, structural_feature_counts, evidence_record_composition
from .i18n import t
from core.structure import audit_rule_atoms


_DESCRIPTIVE_STYLES = """<style>
.tg-evidence-inventory{color:#203b47;font-family:inherit;margin:12px 0 6px;line-height:1.65}
.tg-evidence-inventory .tg-evidence-total{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:13px}
.tg-evidence-inventory .tg-evidence-total span{font-size:15px;color:#49616e}
.tg-evidence-inventory .tg-evidence-total b{font-size:19px;font-weight:650;color:#203f4e}
.tg-evidence-composition{display:flex;width:100%;height:20px;gap:0;overflow:hidden;border-radius:7px;background:#edf1f4;box-sizing:border-box}
.tg-evidence-segment{display:block;position:relative;isolation:isolate;flex:0 0 auto;height:100%;min-width:0}
.tg-evidence-segment+.tg-evidence-segment{box-shadow:inset 2px 0 #fff}
.tg-evidence-inventory .tg-evidence-composition[data-inventory-state="empty"]{border:1px dashed #aabac4;background:#f5f8fa}
.tg-evidence-inventory .tg-evidence-empty{font-size:15px;color:#49616e;margin:11px 0 0;line-height:1.7}
.tg-evidence-inventory .tg-record-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:20px}
.tg-evidence-inventory .tg-record{padding:20px;border:1px solid #d4e0e7;border-radius:14px;background:#fff;min-width:0}
.tg-evidence-inventory .tg-evidence-record-heading{display:flex;align-items:center;gap:9px;margin:0 0 18px}
.tg-evidence-inventory .tg-record .tg-icon{flex:0 0 22px;margin:0}
.tg-evidence-inventory .tg-record p{font-size:15px;font-weight:550;line-height:1.65;color:#3d5564;margin:0;overflow-wrap:anywhere}
.tg-evidence-inventory .tg-record strong{font-size:30px;line-height:1.25;font-weight:650;color:#203f4e;display:block}
.tg-evidence-inventory .tg-evidence-swatch{display:inline-block;width:10px;height:10px;border-radius:3px;flex:0 0 10px}
.tg-evidence-segment[data-bucket-id="rule_screen"],.tg-evidence-inventory .tg-evidence-swatch[data-bucket-id="rule_screen"]{background:#587f9f}
.tg-evidence-segment[data-bucket-id="unverified_local"],.tg-evidence-inventory .tg-evidence-swatch[data-bucket-id="unverified_local"]{background:#9386ac}
.tg-evidence-segment[data-bucket-id="other"],.tg-evidence-inventory .tg-evidence-swatch[data-bucket-id="other"]{background:#9caab5}
.tg-feature-grid.tg-descriptor-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:16px}
.tg-descriptor-grid .tg-feature{display:flex;align-items:center;gap:15px;padding:20px;border:1px solid #d5e1e7;border-radius:14px;background:#fff;min-width:0}
.tg-descriptor-grid .tg-feature-symbol{display:grid;place-items:center;flex:0 0 46px;width:46px;height:46px;border:1px solid #d6e6ea;border-radius:12px;background:#f1f7f9}
.tg-descriptor-grid .tg-feature-symbol .tg-icon{display:block;margin:0}
.tg-descriptor-grid .tg-feature-copy{min-width:0}
.tg-descriptor-grid .tg-feature b{display:block;font-size:26px;font-weight:650;line-height:1.25;color:#203f4e;margin-bottom:5px}
.tg-descriptor-grid .tg-feature-copy span{font-size:15px;line-height:1.65;color:#3d5564;overflow-wrap:anywhere}
@media(max-width:800px){.tg-evidence-inventory .tg-record-grid{gap:12px}.tg-evidence-inventory .tg-record{padding:18px 16px}.tg-evidence-inventory .tg-evidence-record-heading{gap:7px;flex-wrap:wrap}.tg-feature-grid.tg-descriptor-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){.tg-evidence-inventory .tg-record-grid,.tg-feature-grid.tg-descriptor-grid{grid-template-columns:minmax(0,1fr)}.tg-evidence-inventory .tg-record{display:flex;align-items:center;justify-content:space-between;gap:16px}.tg-evidence-inventory .tg-evidence-record-heading{margin:0}.tg-evidence-inventory .tg-record strong{font-size:27px}.tg-descriptor-grid .tg-feature{padding:18px}.tg-evidence-inventory .tg-evidence-total b{font-size:18px}}
</style>"""


def _rule_label(value, *, rule_id=None, rule_labels=None):
    """Use only labels saved with this rule's execution snapshot.

    Missing metadata retains the recorded name; no current catalogue or
    name-only lookup is used to relabel an older result.
    """
    label = rule_labels.get(rule_id) if isinstance(rule_labels, Mapping) and isinstance(rule_id, str) else None
    if not isinstance(label, Mapping):
        return value
    ko, en = label.get("ko"), label.get("en")
    return t(ko if isinstance(ko, str) and ko.strip() else value,
             en if isinstance(en, str) and en.strip() else value)


def _feature_display(row):
    return {
        "aromatic_rings": (t("방향족 고리", "Aromatic rings"), t("RDKit 고리 기저에서 모든 결합이 방향족인 고리 수", "Rings whose bonds are all aromatic in RDKit's ring basis")),
        "amide": (t("아미드 결합", "Amide bonds"), t("C(=O)–N 단일 결합 수; 요소·다중 아미드는 결합별 계산", "C(=O)–N single-bond count; urea and multiple amides are counted per bond")),
        "hydroxyl": (t("OH기", "OH groups"), t("중성 2가 O에 H가 하나인 기; 알코올·페놀·카복실산 OH 포함", "Neutral divalent O with one H; includes alcohol, phenol, and carboxylic-acid OH")),
    }.get(row.get("feature_id"), (row["구조 특징"], row["정의"]))


def _ttc_text(value):
    """Localize exact app-authored metadata; preserve unknown/source text."""
    pairs = {
        "User-entered drug daily dose; product/impurity and mass basis are not independently verified": "사용자 입력 일일 약물 용량 · 제품·불순물 및 질량 기준은 독립적으로 확인되지 않았습니다",
        "Generic reference calculation only; not a substance-specific acceptable intake, product specification, control decision or dosing recommendation.": "일반 참고 환산일 뿐 물질별 허용섭취량, 제품 규격, 관리 결정 또는 용량 권고가 아닙니다.",
        "The existing 30/365/3650-day cutoffs approximate month/year treatment categories; the entered duration and intended dosing schedule require qualified review.": "기존 30/365/3650일 구분은 월·연 단위 기간 범주의 근사값이며 입력 기간과 투여 일정은 전문가 확인이 필요합니다.",
        "ICH M7 scope, impurity identity, compound-specific evidence and high-potency exceptions are not established by this limited structural screen.": "이 제한적 구조 선별로 ICH M7 적용 범위, 불순물 동일성, 물질별 근거 또는 고역가 예외를 확정하지 않습니다.",
        "Concentration is expressed relative to the entered drug-dose mass basis. No measured impurity concentration or actual exposure has been supplied.": "농도는 입력한 약물 용량의 질량 기준에 대한 값입니다. 실측 불순물 농도나 실제 노출 자료는 제공되지 않았습니다.",
        "Values from an earlier or missing calculation_version must be recalculated; the legacy ppm conversion omitted a factor of 1000.": "이전 형식이거나 계산 버전이 없는 값은 재계산해야 합니다. 기존 ppm 환산에는 계수 1000이 누락되어 있었습니다.",
    }
    return t(pairs[value], value) if isinstance(value, str) and value in pairs else value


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
        heading = t("구조·강조 기록 확인 필요", "Structure / highlight records need review") if atom_status == "failed" else t("실행 범위 확인이 필요합니다", "Execution coverage needs review")
        description = t("저장된 원자·규칙 기록을 확인하지 못해 강조를 보류했습니다. 다시 분석해 주세요.", "Highlights are withheld because stored atom and rule records could not be confirmed. Run the analysis again.")
    elif status == "completed":
        heading = t("실행 규칙 {completed}개 · 일치 {count}개", "{completed} rules executed · {count} matched", completed=len(completed), count=count)
        description = t("변이원성 미확정 · ICH M7 분류는 전문가 검토 필요", "Mutagenicity undetermined · ICH M7 classification requires expert review")
    else:
        heading = t("규칙 실행 {completed}/{total}개 · 추가 확인 필요", "{completed}/{total} rules executed · further review needed", completed=len(completed), total=len(coverage))
        description = t("일부 규칙의 실행이 확인되지 않아 전체 미일치 결과를 확정할 수 없습니다.", "Some rule executions are unconfirmed; a complete no-match finding cannot be established.")
    records = result.get("evidence_objects")
    record_count = str(len(records)) if isinstance(records, list) else t("미확인", "Unknown")
    atoms = rule_atom_audit.get("trusted_highlight_atoms")
    atom_label = t("규칙 강조 원자 {count}", "{count} rule-highlight atoms", count=len(atoms)) if atom_status == "passed" and isinstance(atoms, list) else t("규칙 강조 보류", "Rule highlights withheld")
    st.html(f'''<section class="tg-result" aria-label="{escape(t("구조 선별 요약", "Structural screening summary"), quote=True)}">
<span class="tg-result-symbol">{svg_icon("scan", 27)}</span>
<div class="tg-result-copy"><p class="tg-eyebrow">{escape(t("구조 규칙 선별", "STRUCTURAL RULE SCREEN"))}</p>
<h2>{escape(heading)}</h2><p>{escape(description)}</p></div>
<div class="tg-result-meta"><span>{escape(atom_label)}</span><span>{escape(t("패키지 기록 {count}", "Package records: {count}", count=record_count))}</span></div>
</section>''')
    return coverage


def render_structure_features(smiles):
    frame = structural_feature_counts(smiles)
    if frame.empty:
        st.caption(t("구조 특징을 계산하지 못했습니다.", "Structural features could not be calculated."))
        return frame
    icons = {"aromatic_rings": "molecule", "amide": "layers", "hydroxyl": "flask"}
    cells = "".join(
        '<div class="tg-feature" data-feature-id="' + escape(str(row.get("feature_id", "")), quote=True) + '">'
        '<span class="tg-feature-symbol" aria-hidden="true">' + svg_icon(icons.get(row.get("feature_id"), "molecule"), 25) + '</span>'
        '<div class="tg-feature-copy"><b>' + str(int(row["개수"])) + '</b><span>' +
        escape(_feature_display(row)[0]) + '</span></div></div>'
        for row in frame.to_dict("records")
    )
    st.html(_DESCRIPTIVE_STYLES + '<div class="tg-feature-grid tg-descriptor-grid" aria-label="' +
            escape(t("계산된 구조 특징", "Calculated structural features"), quote=True) + '">' + cells + '</div>')
    st.caption(t("RDKit 구조 기술 · 독성 점수 아님", "RDKit structural descriptors · not toxicity scores"))
    with st.popover(t("구조 특징의 정의", "Structural feature definitions"), icon=":material/info:"):
        for row in frame.to_dict("records"):
            name, definition = _feature_display(row)
            st.write(f'**{name}** · {definition}')
    return frame


def render_rule_coverage(coverage, features):
    icon_heading(t("확인한 규칙", "Rules checked"), "scan")
    if coverage.empty:
        st.info(t("실행 범위 미확인 · 재분석이 필요합니다.", "Execution coverage unconfirmed · run the analysis again."))
        return
    rows = []
    recorded_labels = coverage.attrs.get("rule_labels")
    for row in coverage.to_dict("records"):
        state, count = row["실행 상태"], row["일치 수"]
        if state == "completed":
            label, tone = (t("일치 · {count}", "Matched · {count}", count=int(count)), "matched") if count > 0 else (t("미일치 · 0", "No match · 0"), "")
        else:
            label, tone = (t("실행 오류", "Execution failed") if state == "failed" else t("미실행", "Not executed")), ""
        name = _rule_label(row["규칙"], rule_id=row["rule_id"], rule_labels=recorded_labels)
        rows.append(f'<div class="tg-rule"><span class="tg-rule-label">{svg_icon("scan", 16)}'
                    f'<span title="{escape(name, quote=True)}">{escape(name)}</span></span>'
                    f'<span class="tg-rule-state {tone}">{escape(label)}</span></div>')
    st.html(f'<div class="tg-rule-list" aria-label="{escape(t("기록된 규칙별 실행 결과", "Recorded execution results by rule"), quote=True)}">' + "".join(rows) + '</div>')
    st.caption(t("실행한 SMARTS 패턴의 범위 · 전체 독성의 평가 범위는 미검증", "Executed SMARTS pattern scope · overall toxicity coverage is unvalidated"))
    if not features.empty:
        amide = features[features["feature_id"] == "amide"]
        amine = coverage[(coverage["규칙"] == "Aromatic Amine") & (coverage["실행 상태"] == "completed")]
        if not amide.empty and int(amide.iloc[0]["개수"]) > 0 and not amine.empty:
            rule = amine.iloc[0]
            if rule["일치 수"] == 0 and any(exclusion in rule["SMARTS"] for exclusion in ("!$(NC=O)", "!$(N-C(=O))", "!$([N]-C(=O))")):
                note(t("아미드 결합이 확인됩니다. 현재 방향족 아민 규칙에는 NC=O 질소를 제외하는 조건이 포함됩니다.", "An amide bond is present. The current aromatic-amine rule excludes nitrogen in NC=O."), "molecule")
                st.caption(t("구조와 규칙 정의의 설명 · 생물학적 시험 결과 아님", "Explanation of structure and rule definitions · not a biological test result"))
    with st.expander(t("규칙 원문·실행 기록", "Rule definitions and execution records"), icon=":material/code:"):
        st.caption(t("기록된 규칙 집합: {version} · 현재 규칙을 과거 결과에 덧붙이지 않습니다.", "Recorded ruleset: {version} · current rules are not retrofitted onto past results.", version=coverage.attrs.get("ruleset_version", t("미기록", "Not recorded"))))
        view = coverage.drop(columns=["matched_atoms"], errors="ignore").copy(deep=True)
        view["규칙"] = [_rule_label(name, rule_id=identifier, rule_labels=recorded_labels)
                        for name, identifier in zip(view["규칙"], view["rule_id"])]
        states = {"completed": t("실행 완료", "Completed"), "failed": t("실행 오류", "Failed"), "not_performed": t("미실행", "Not executed")}
        view["실행 상태"] = view["실행 상태"].map(lambda value: states.get(value, value))
        st.dataframe(view, hide_index=True, width="stretch",
                     column_config={"규칙": t("규칙", "Rule"), "실행 상태": t("실행 상태", "Execution status"), "일치 수": t("일치 수", "Matches"), "rule_id": t("규칙 ID", "Rule ID")},
                     alt=t("현재 결과에 함께 기록된 각 SMARTS 규칙의 실행 상태와 실제 일치 수", "Execution status and actual match count for each SMARTS rule stored with this result"))


def render_record_inventory(result, *, show_heading=True):
    if show_heading:
        icon_heading(t("근거 기록의 출처", "Origins of evidence records"), "layers")
    frame = evidence_record_composition(result)
    if frame.attrs.get("availability") != "available":
        st.info(t("패키지 기록을 확인할 수 없습니다.", "Package records are unavailable."))
        return
    icons = {"rule_screen": "scan", "unverified_local": "document", "other": "layers"}
    labels = {"rule_screen": t("규칙 스크리닝 기록", "Rule-screening records"), "unverified_local": t("미검증 로컬 기록", "Unverified local records"), "other": t("기타 기록", "Other records")}
    counts = {key: int(value) for key, value in zip(frame["bucket_id"], frame["기록 수"])}
    total = int(frame.attrs["total_records"])
    state = "empty" if total == 0 else "available"
    # Widths describe the supplied record slots only. They are not risk,
    # confidence, probability, independent-study counts or verified observations.
    segments = "".join(
        '<span class="tg-evidence-segment" data-bucket-id="' + escape(key, quote=True) +
        '" data-record-count="' + str(counts.get(key, 0)) + '" aria-hidden="true" style="width:' +
        format(100 * counts.get(key, 0) / total, ".10f").rstrip("0").rstrip(".") + '%"></span>'
        for key in labels if total > 0 and counts.get(key, 0) > 0
    )
    summary = " · ".join(label + " " + str(counts.get(key, 0)) for key, label in labels.items())
    cards = "".join(
        '<article class="tg-record" data-bucket-id="' + escape(key, quote=True) +
        '" data-record-count="' + str(counts.get(key, 0)) + '"><div class="tg-evidence-record-heading">'
        '<span class="tg-evidence-swatch" data-bucket-id="' + escape(key, quote=True) + '" aria-hidden="true"></span>' +
        svg_icon(icons.get(key, "document")) + '<p>' + escape(label) + '</p></div><strong>' +
        str(counts.get(key, 0)) + '</strong></article>'
        for key, label in labels.items()
    )
    empty_note = ('<p class="tg-evidence-empty">' +
                  escape(t("확인된 빈 기록 목록입니다.", "The supplied record list is confirmed empty.")) + '</p>') if total == 0 else ""
    st.html(_DESCRIPTIVE_STYLES + '<section class="tg-evidence-inventory" data-inventory-state="' + state +
            '" aria-label="' + escape(t("현재 패키지의 기록 분류", "Record categories in the current package"), quote=True) + '">'
            '<div class="tg-evidence-total"><span>' + escape(t("현재 패키지의 기록 구성", "Record composition of the current package")) +
            '</span><b>' + escape(t("총 {count}건", "Total {count} records", count=total)) + '</b></div>'
            '<div class="tg-evidence-composition" data-inventory-state="' + state + '" data-total-records="' + str(total) +
            '" role="img" aria-label="' + escape(summary, quote=True) + '">' + segments + '</div>' + empty_note +
            '<div class="tg-record-grid">' + cards + '</div></section>')
    st.caption(t("현재 패키지의 기록 수 · 앱 생성 로그는 독립된 시험 근거가 아닙니다.", "Current package record counts · app-generated logs are not independent experimental evidence."))


def render_review_next_step():
    st.html(f'<div class="tg-next">{svg_icon("route", 28)}<div><strong>{escape(t("다음 검토 · 시험자료와 출처 연결", "Next review · connect study material to sources"))}</strong>'
            f'<p>{escape(t("연결된 자료의 관찰·예측 구분과 비교 범위를 확인하세요.", "Check observation versus prediction and the comparison scope of linked material."))}</p></div></div>')


def render_reference_calculation(ttc, expected_version):
    icon_heading(t("일반 참고값 · 단위 환산", "Generic reference · unit conversion"), "scale")
    if not isinstance(ttc, dict) or ttc.get("calculation_version") != expected_version:
        st.info(t("이전 계산 형식입니다. 다시 분석한 뒤 참고값을 확인하세요.", "This is an older calculation format. Rerun the analysis before viewing reference values."))
        return
    if ttc.get("calculation_status") == "withheld_cohort_of_concern":
        if ttc.get("cohort_review_unavailable"):
            st.warning(t("고역가 예외 구조의 점검을 완료하지 못해 일반 TTC 섭취량·ppm 환산을 보류했습니다. 입력 용량의 오류나 음성 결과를 뜻하지 않습니다.",
                         "Generic TTC intake and ppm conversion are withheld because the high-potency exception review was unavailable. This is not an invalid-dose finding or a negative result."))
            return
        st.warning(t("N-니트로소·알킬 아족시 등 고역가 우려 구조가 확인되어 일반 TTC 섭취량·ppm 환산을 보류했습니다. 물질별 근거와 해당 규제기관의 기준을 검토해야 합니다.",
                     "Generic TTC intake and ppm conversion are withheld for the recognised N-nitroso/alkyl-azoxy cohort context. Review substance-specific evidence and the applicable authority's framework."))
        st.caption(t("CPCA 범주·허용섭취량·실측 노출은 산출하지 않습니다. 구조 규칙이나 일반 Ames 모델의 미일치·음성 예측으로 이 보류를 해제하지 않습니다.",
                     "No CPCA category, acceptable intake or measured exposure is calculated. A rule no-match or a negative general Ames-model prediction does not release this withholding."))
        for number, url in enumerate(ttc.get("cohort_source_urls", []), 1):
            if isinstance(url, str) and url.startswith("https://"):
                st.link_button(t("고역가·니트로사민 검토 출처 {n}", "High-potency/nitrosamine review source {n}", n=number), url)
        return
    if ttc.get("calculation_status") != "calculated":
        st.warning(t("유효한 입력 용량이 없어 참고농도를 계산하지 않았습니다.", "No reference concentration was calculated because the entered dose is invalid."))
        return
    dose, limit, ppm = ttc.get("daily_dose_mg"), ttc.get("limit_ug_day"), ttc.get("limit_ppm_unrounded")
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0 for value in (dose, limit, ppm)):
        st.info(t("계산 입력과 단위를 확인해야 합니다.", "Check the calculation inputs and units."))
        return
    if not math.isclose(ppm, limit * 1000 / dose, rel_tol=1e-12):
        st.warning(t("단위 환산값과 입력 스냅샷이 일치하지 않습니다. 다시 분석해 주세요.", "The conversion and input snapshot disagree. Rerun the analysis."))
        return
    a, b, c = st.columns(3)
    a.metric(t("입력 용량 스냅샷", "Entered dose snapshot"), f"{dose:g} mg/day", icon=":material/edit_note:")
    b.metric(t("일반 참고 섭취량", "Generic reference intake"), f"{limit:g} µg/day", icon=":material/table_chart:")
    c.metric(t("단위 환산값", "Converted concentration"), f"{ppm:.8g} ppm", icon=":material/calculate:")
    st.code(f"{limit:g} µg/day × 1000 ÷ {dose:g} mg/day = {ppm:.8g} µg/g (ppm)", language="text")
    st.caption(t("계산에 사용한 기간: {days} 투여일 · 일반 표의 기간 구분을 근사한 기존 기본값 · 실제 투여기간 미확인", "Duration used: {days} dosing days · legacy default approximating the generic table's categories · actual dosing duration unconfirmed", days=ttc.get("duration_days", t("미기록", "Not recorded"))))
    st.caption(t("불순물의 물질별 허용섭취량·제품 규격·실측 농도·용량 권고를 정한 결과가 아닙니다.", "This does not establish an impurity-specific acceptable intake, product specification, measured concentration, or dose recommendation."))
    with st.expander(t("환산 근거·적용 조건", "Conversion basis and applicability"), icon=":material/menu_book:"):
        st.write(_ttc_text(ttc.get("dose_basis")))
        for limitation in ttc.get("limitations", []):
            st.write("• " + _ttc_text(limitation))
        st.caption(ttc.get("calculation_version"))
        if ttc.get("reference_source_url"):
            st.link_button(t("ICH M7(R2) 일반 표 · 참고 원문", "ICH M7(R2) generic table · source"), ttc["reference_source_url"], icon=":material/open_in_new:")
