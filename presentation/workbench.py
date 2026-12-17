"""Visual review shell. Counts describe supplied records, not biomedical risk."""
from __future__ import annotations

from collections import Counter
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from presentation.data import screening_rule_table, finding_pareto
from presentation.icons import install_visual_styles, svg_icon, icon_heading
from presentation.i18n import t
from presentation.motion import motion_asset_uri, motion_enabled

INK, TEAL, AMBER, SLATE = "#172B3A", "#168C94", "#B77824", "#8796A5"


def install_brand():
    install_visual_styles()
    st.html("""<style>
.tg-brand{display:flex;align-items:center;gap:12px;margin-bottom:10px;color:#172B3A}
.tg-mark{display:grid;grid-template-columns:repeat(2,9px);gap:3px;transform:rotate(-12deg)}
.tg-mark i{display:block;width:9px;height:9px;border-radius:3px;background:#168C94}
.tg-mark i:last-child{background:#B77824}
.tg-brand-name{font-weight:750;font-size:20px;letter-spacing:-.8px}
.tg-brand-kicker{font-size:11px;letter-spacing:2px;color:#617383;margin-left:8px}
.tg-heading{font-size:clamp(26px,3vw,40px);font-weight:650;letter-spacing:-1.5px;line-height:1.22;margin:0 0 8px;color:#172B3A}
.tg-heading-compact{font-size:clamp(24px,2.3vw,30px);margin-bottom:3px}
.tg-subtitle{color:#3D5564;font-size:16px;margin:0 0 20px;line-height:1.75}
.tg-flow{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;margin:10px 0 18px;padding:6px;border:1px solid #DFE8ED;border-radius:14px;background:#FFFFFF;box-shadow:0 4px 16px #172B3A05}
.tg-step{position:relative;isolation:isolate;padding:11px 12px;border-bottom:2px solid #D9E3E9;border-radius:9px;color:#3D5564;font-size:14px;font-weight:550;min-width:0;line-height:1.65}
.tg-step b{font-size:14px;margin-right:7px;color:#496575;font-weight:550;white-space:nowrap}
.tg-step.active{border-color:#168C94;color:#105E66;background:linear-gradient(120deg,#E7F5F3,#F0F8F8);box-shadow:inset 0 0 0 1px #168C9412}
.tg-flow-compact{margin:0 0 8px}.tg-flow-compact .tg-step{padding-top:5px;padding-bottom:6px}
[data-testid="stSidebar"] .tg-flow{grid-template-columns:minmax(0,1fr);margin:0;padding:5px;gap:5px;}
[data-testid="stSidebar"] .tg-step{padding:8px 10px;}
[data-testid="stSidebar"] .tg-step b{display:inline;margin:0 8px 0 0;}
.tg-snapshot{display:flex;align-items:center;gap:8px;flex-wrap:wrap;color:#3D5564;font-size:14px;line-height:1.65;margin:5px 0 14px;overflow-wrap:anywhere}
.tg-snapshot span{min-width:0}.tg-snapshot b{color:#375767;font-weight:550}
.tg-molecule-stage{width:100%;display:flex;justify-content:center;align-items:center;background:#FFF;border:1px solid #DCE4EB;border-radius:12px;overflow:hidden}
.tg-molecule-stage svg{display:block;width:100%;height:100%}
.tg-search-preview{display:flex;width:100%;aspect-ratio:500/230;background:#FFF;border:1px solid #DCE4EB;border-radius:12px;overflow:hidden}
.tg-search-preview svg{display:block;width:100%;height:100%}
.tg-group-strip{display:flex;gap:7px;flex-wrap:wrap;margin:2px 0}
.tg-group-chip{display:inline-flex;gap:8px;padding:6px 11px;border:1px solid #BCDAD9;border-radius:7px;background:#F0F7F6;color:#24515A;font-size:14px;line-height:1.6}
.tg-group-chip b{font-weight:650}.tg-origin{display:flex;flex-direction:column;gap:6px;padding:14px 16px;border-left:3px solid #15868D;background:#F1F7F7;border-radius:0 9px 9px 0}
.tg-origin span{font-size:14px;line-height:1.65;letter-spacing:.4px;color:#3D5965}.tg-origin strong{font-size:16px;line-height:1.65;color:#254650;overflow-wrap:anywhere}
.tg-heading-small{font-size:19px;line-height:1.5;letter-spacing:-.5px;font-weight:650;color:#172B3A;margin:7px 0}
.tg-chip{display:inline-block;padding:6px 11px;font-size:14px;line-height:1.6;color:#6A4B1B;background:#FCF2E1;border-radius:6px}
.tg-empty{min-height:165px;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:10px;padding:18px;text-align:center;background:#FFFFFF;border:1px solid #D5E0E6;border-radius:16px;color:#3D5564;font-size:14px;line-height:1.7;margin-top:8px}
.tg-empty b{font-size:18px;color:#172B3A;font-weight:550}
.tg-brand-hero{position:relative;isolation:isolate;overflow:hidden;box-sizing:border-box;min-height:250px;display:flex;align-items:center;padding:24px 32px;border:1px solid #285563;border-radius:22px;background:#081E2D;box-shadow:0 12px 32px #071C2B12,inset 0 1px 0 #B5EEEE14;margin:0 0 14px;}
.tg-hero-art{position:absolute;inset:-6% -4% -6% 58%;z-index:0;pointer-events:none;background-image:radial-gradient(ellipse at 85% 40%,#208F9A66 0%,transparent 55%),linear-gradient(125deg,#0A2435 20%,#123E4A 60%,#0F677166);background-size:cover;background-position:center right;opacity:.58;}
.tg-brand-hero::after{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;background:linear-gradient(90deg,#081E2D 0%,#081E2D 54%,#081E2DEB 70%,#081E2DBF 100%);}
.tg-hero-content{position:relative;z-index:2;width:100%;min-width:0;display:grid;grid-template-columns:minmax(0,1fr) 220px;align-items:center;gap:22px;}
.tg-hero-copy{min-width:0;position:relative;z-index:2;padding:12px 14px 12px 0;background:#081E2D;border-radius:12px;box-shadow:16px 0 24px 8px #081E2D;}
.tg-hero-character{position:relative;z-index:3;min-width:0;width:220px;height:210px;display:grid;place-items:center;justify-self:end;pointer-events:none;}
.tg-hero-character .tg-nora-scene{max-width:100%;max-height:100%;}
.tg-brand-hero .tg-brand{color:#F7FBFC;margin:0 0 15px;}
.tg-brand-hero .tg-brand-name{color:#F7FBFC;letter-spacing:-.6px;}
.tg-brand-hero .tg-brand-kicker{color:#D0E7EB;font-size:10px;letter-spacing:2px;}
.tg-brand-hero .tg-mark i{background:#65D1D0;}.tg-brand-hero .tg-mark i:last-child{background:#CFAB72;}
.tg-brand-hero .tg-heading{color:#F7FBFC;margin:0 0 14px;max-width:720px;font-size:clamp(27px,3vw,41px);font-weight:650;letter-spacing:-.8px;line-height:1.3;text-wrap:balance;}
.tg-brand-hero .tg-subtitle{color:#DFECF0;max-width:680px;font-size:15px;line-height:1.7;margin:0;}
.tg-brand-hero[data-compact="true"]{min-height:124px;padding:12px 26px;border-radius:20px;margin-bottom:13px;background:radial-gradient(ellipse at 94% 40%,#154A58 0%,#081E2D 54%);}
.tg-brand-hero[data-compact="true"] .tg-hero-content{grid-template-columns:minmax(0,1fr) 118px;gap:18px;}
.tg-brand-hero[data-compact="true"] .tg-hero-character{width:118px;height:100px;}
.tg-brand-hero[data-compact="true"] .tg-nora-scene{height:100%;aspect-ratio:auto;}
.tg-brand-hero[data-compact="true"] .tg-hero-copy{padding:3px 10px 3px 0;}
.tg-brand-hero[data-compact="true"] .tg-brand{margin-bottom:5px;gap:10px;}
.tg-brand-hero[data-compact="true"] .tg-brand-name{font-size:16px;}
.tg-brand-hero[data-compact="true"] .tg-brand-kicker{font-size:10px;letter-spacing:1.4px;}
.tg-brand-hero[data-compact="true"] .tg-mark{grid-template-columns:repeat(2,6px);gap:2px;}
.tg-brand-hero[data-compact="true"] .tg-mark i{width:6px;height:6px;border-radius:2px;}
.tg-brand-hero[data-compact="true"] .tg-heading{font-size:clamp(23px,2.3vw,29px);line-height:1.2;margin:0;letter-spacing:-.9px;}
.tg-record,.tg-result,.tg-next{box-shadow:0 5px 20px #172B3A05;}
.tg-note:focus-within,.tg-record:focus-within,.tg-next:focus-within,.tg-result:focus-within{outline:2px solid #168C94;outline-offset:3px;}
@media(max-width:760px){.tg-hero-content{grid-template-columns:minmax(0,1fr) 166px;gap:16px;}.tg-hero-character{width:166px;height:180px;}.tg-brand-hero .tg-brand-kicker{letter-spacing:1px;font-size:9px;}}
@media(max-width:640px){.tg-brand-kicker{display:none}.tg-flow{gap:3px;padding:4px;border-radius:11px;}.tg-step{padding:9px 4px;font-size:14px;word-break:keep-all}.tg-step b{display:block;margin-bottom:4px}.tg-heading{letter-spacing:-.7px}}
@media(max-width:640px){.tg-brand-hero{min-height:230px;padding:22px 18px;border-radius:17px;}.tg-hero-content{grid-template-columns:minmax(0,1fr) 104px;gap:10px;}.tg-hero-character{width:104px;height:150px;}.tg-hero-art{left:62%;opacity:.38;}.tg-brand-hero::after{background:linear-gradient(90deg,#081E2D 0%,#081E2D 55%,#081E2DD9 100%);}.tg-hero-copy{padding:8px 0;box-shadow:10px 0 14px 6px #081E2D;}.tg-brand-hero .tg-heading{font-size:28px;letter-spacing:-.7px;}.tg-brand-hero .tg-subtitle{font-size:14px;line-height:1.7;}.tg-brand-hero[data-compact="true"]{padding:12px 16px;min-height:112px;}.tg-brand-hero[data-compact="true"] .tg-hero-content{grid-template-columns:minmax(0,1fr) 82px;gap:10px;}.tg-brand-hero[data-compact="true"] .tg-hero-character{width:82px;height:86px;}.tg-brand-hero[data-compact="true"] .tg-heading{font-size:22px;}}
</style>""")


def brand_header(title=None, subtitle=None, *, compact=False):
    from presentation.nora_character import nora_character_html

    title = t("근거를 한눈에.", "Evidence, at a glance.") if title is None else title
    subtitle = t("데이터의 상태, 신호의 차이, 다음 검토를 연결합니다.", "Connect data status, differences in signals, and the next review.") if subtitle is None else subtitle
    description = "" if compact else f'<p class="tg-subtitle">{escape(subtitle)}</p>'
    compact_class = " tg-heading-compact" if compact else ""
    asset = motion_asset_uri()
    background = f' style="background-image:url(\'{escape(asset, quote=True)}\')"' if asset else ""
    motion = "true" if motion_enabled() else "false"
    size = "true" if compact else "false"
    character = nora_character_html(compact=compact)
    st.html(f"""<header class="tg-brand-hero" data-motion-enabled="{motion}" data-compact="{size}"><div class="tg-hero-art" data-decorative="true" aria-hidden="true"{background}></div><div class="tg-hero-content"><div class="tg-hero-copy"><div class="tg-brand"><span class="tg-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span><span class="tg-brand-name">TOxiScope</span><span class="tg-brand-kicker">{escape(t("시각적 근거 워크벤치", "VISUAL EVIDENCE WORKBENCH"))}</span></div><h1 class="tg-heading{compact_class}">{escape(title)}</h1>{description}</div><div class="tg-hero-character">{character}</div></div></header>""")


def analysis_flow(active=0, *, compact=False):
    labels = [t("문제 정의", "Define"), t("데이터 품질", "Data quality"), t("비교·차이", "Compare"), t("시나리오", "Scenarios"), t("검토", "Review")]
    icons = ["document", "layers", "scan", "chart", "route"]
    steps = "".join(f'<div class="tg-step {"active" if n == active else ""}"><b>{svg_icon(icons[n], 13)} {n+1:02d}</b>{label}</div>' for n, label in enumerate(labels))
    motion = "true" if motion_enabled() else "false"
    st.html(f'<div class="tg-flow{" tg-flow-compact" if compact else ""}" data-motion-enabled="{motion}" aria-label="{escape(t("분석 흐름: 문제 정의, 데이터 품질, 비교와 차이, 시나리오, 검토", "Analysis flow: define, data quality, compare differences, scenarios, review"), quote=True)}">{steps}</div>')


def snapshot_bar(project_id, compound_name, dose=None):
    dose_label = t("{dose:g} mg/day · 입력값", "{dose:g} mg/day · entered value", dose=dose) if isinstance(dose, (int, float)) and not isinstance(dose, bool) else t("용량 미기록", "Dose not recorded")
    st.html(f'<div class="tg-snapshot">{svg_icon("clock", 15)}<b>{escape(t("분석 스냅샷", "Analysis snapshot"))}</b>'
            f'<span>{escape(str(project_id or t("프로젝트 미연결", "Project unlinked")))} / {escape(str(compound_name or t("제출 구조", "Submitted structure")))}</span>'
            f'<span>· {escape(dose_label)}</span></div>')


def empty_signal():
    st.html(f'<div class="tg-empty"><span style="display:flex;align-items:center;gap:17px;color:#11777F">{svg_icon("molecule",42)}{svg_icon("arrow",20)}{svg_icon("scan",38)}</span><b>{escape(t("분자에서 근거까지", "From molecules to evidence"))}</b><span>{escape(t("구조를 입력하면 일치 규칙과 근거 지도를 표시합니다.", "Enter a structure to see rule matches and the evidence map."))}</span></div>')


def render_rule_chart(result):
    data = screening_rule_table(result)
    if data.empty:
        st.info(t("일치 규칙 없음 · 변이원성 미확정", "No matched rule · mutagenicity undetermined"))
        return
    from presentation.screening_visuals import _rule_label

    data = data.copy(deep=True)
    data["규칙"] = data["규칙"].map(_rule_label)
    base = alt.Chart(data).encode(y=alt.Y("규칙:N", sort="-x", title=None, axis=alt.Axis(labelLimit=210)),
        x=alt.X("일치 수:Q", title=t("SMARTS 패턴 일치 수", "SMARTS pattern matches"), axis=alt.Axis(tickMinStep=1)),
        tooltip=[alt.Tooltip("규칙:N", title=t("규칙", "Rule")), alt.Tooltip("일치 수:Q", title=t("일치 수", "Matches")), alt.Tooltip("일치 원자 수:Q", title=t("일치 원자 수", "Matched atoms"))])
    bars = base.mark_bar(color=TEAL, cornerRadiusEnd=4, size=18)
    labels = base.mark_text(align="left", dx=7, color=INK).encode(text="일치 수:Q")
    chart = (bars + labels).properties(height=max(100, len(data)*42)).configure_view(stroke=None)
    st.altair_chart(chart, width="stretch", key="sar_rule_chart", alt=t("입력 분자에서 실제 일치한 SMARTS 규칙별 패턴 수; 독성 확률이 아님", "Actual SMARTS pattern matches in the submitted molecule; not toxicity probabilities"))
    st.caption(t("패턴 일치 수 · 독성 확률이나 독립된 실험 수가 아닙니다.", "Pattern-match counts are neither toxicity probabilities nor independent experiments."))


def _evidence_label(value):
    labels = {
        "structural rule match": t("구조 규칙 일치", "Structural rule match"),
        "structural screening observation": t("구조 선별 기록", "Structural screening record"),
        "unverified local assay assertion": t("미확인 로컬 시험 주장", "Unverified local assay assertion"),
        "unverified local historical assertion": t("미확인 로컬 이력 주장", "Unverified local historical assertion"),
        "unverified identity lookup candidate": t("미확인 물질 검색 후보", "Unverified identity lookup candidate"),
        "unverified local impurity reference": t("미확인 로컬 불순물 참고", "Unverified local impurity reference"),
        "predicted degradation product": t("예측 분해산물", "Predicted degradation product"),
    }
    return labels.get(value, value)


def _finding_label(value):
    labels = {
        "가능한 불일치": t("가능한 불일치", "Possible disagreement"),
        "범위 차이": t("범위 차이", "Scope difference"),
        "근거 연결·검토 공백": t("근거 연결·검토 공백", "Evidence linkage / review gap"),
        "출처·연결 확인": t("출처·연결 확인", "Source / linkage check"),
        "비교 범위 미정": t("비교 범위 미정", "Comparison scope unspecified"),
        "값 차이 검토": t("값 차이 검토", "Value difference review"),
        "예측·관찰 차이": t("예측·관찰 차이", "Prediction / observation difference"),
        "프로젝트 범위 차이": t("프로젝트 범위 차이", "Project scope difference"),
        "상세 평가 범위 밖": t("상세 평가 범위 밖", "Outside detailed assessment scope"),
        "추출 한계": t("추출 한계", "Extraction limitation"),
        "비교 한계": t("비교 한계", "Comparison limitation"),
        "입력 형식 확인": t("입력 형식 확인", "Input format check"),
        "기타 검토 항목": t("기타 검토 항목", "Other review items"),
        "유형 미기재": t("유형 미기재", "Type not recorded"),
    }
    return labels.get(value, value)


def evidence_mix_chart(evidence):
    counts = Counter(_evidence_label(str(e.get("evidence_type"))) if e.get("evidence_type") else t("미분류", "Unclassified") for e in evidence or [])
    if not counts:
        st.caption(t("현재 분석의 근거 항목이 없습니다.", "No evidence records are attached to this analysis."))
        return
    frame = pd.DataFrame([{"근거 유형": key, "항목 수": value} for key, value in counts.items()])
    chart = alt.Chart(frame).mark_bar(color=TEAL, cornerRadiusEnd=3).encode(
        x=alt.X("항목 수:Q", title=t("기록 수", "Record count"), axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("근거 유형:N", title=None, sort="-x", axis=alt.Axis(labelLimit=230)),
        tooltip=[alt.Tooltip("근거 유형:N", title=t("근거 유형", "Evidence type")), alt.Tooltip("항목 수:Q", title=t("항목 수", "Items"))],
    ).properties(height=max(130,len(frame)*35)).configure_view(stroke=None)
    st.altair_chart(chart, width="stretch", key="sar_evidence_chart", alt=t("근거 유형별 실제 기록 수; 과학적 타당성이나 독립성의 점수가 아님", "Actual record counts by evidence type; not scores of scientific validity or independence"))


def render_summary(results, degradants, be_result, ntr_report, project_id):
    icon_heading(t("프로젝트의 다음 질문", "The project's next questions"), "route", level=2)
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric(t("구조 규칙 일치", "Structural rule matches"), len(results.get("expert_alerts", [])) if results and results.get("status") != "error" else "—", border=True)
    with c2:
        st.metric(t("근거 연결·검토 공백", "Evidence linkage / review gaps"), ntr_report.get("summary", {}).get("coverage_gaps", "—") if ntr_report else "—", border=True)
    with c3:
        st.metric(t("용출 f2 · 기술 통계", "Dissolution f2 · descriptive"), be_result.f2 if be_result else "—", border=True)
    left, right = st.columns([1.05,1])
    with left:
        with st.container(border=True):
            st.markdown("#### 01 / " + t("근거가 어디에 모여 있나", "Where the evidence records are"))
            evidence_mix_chart(results.get("evidence_objects", []) if results else [])
    with right:
        with st.container(border=True):
            st.markdown("#### 02 / " + t("어떤 검토가 남아 있나", "What still needs review"))
            pareto = finding_pareto(ntr_report)
            if pareto.empty:
                st.caption(t("이 프로젝트·화합물의 근거 검토를 실행하면 확인 항목을 표시합니다.", "Run the evidence review for this project and compound to see review items."))
            else:
                pareto = pareto.copy(deep=True)
                pareto["항목"] = pareto["항목"].map(_finding_label)
                chart = alt.Chart(pareto).mark_bar(color=AMBER,cornerRadiusEnd=3).encode(
                    x=alt.X("건수:Q",title=t("검토 항목 수", "Review item count"),axis=alt.Axis(tickMinStep=1)),
                    y=alt.Y("항목:N",title=None,sort="-x"),tooltip=[alt.Tooltip("항목:N", title=t("항목", "Item")), alt.Tooltip("건수:Q", title=t("건수", "Count"))],
                ).properties(height=max(150,len(pareto)*32)).configure_view(stroke=None)
                st.altair_chart(chart,width="stretch",key="project_finding_chart",alt=t("활성 프로젝트 근거 검토에서 생성된 유형별 확인 항목 수", "Review item counts by type from the active project's evidence review"))
    st.caption(t("— 미실행·미연결 · 모든 지표는 기술적 요약이며 안전성·규제 승인을 뜻하지 않습니다.", "— Not run or unlinked · all metrics are descriptive summaries, not safety findings or regulatory approval."))
    with st.expander(t("검토 루프 · 발견과 다음 확인", "Review loop · findings and next checks")):
        st.text_area(t("관찰한 차이", "Differences observed"), key=f"learning_observation:{project_id}", placeholder=t("자료에서 직접 확인한 차이를 기록하세요.", "Record differences directly identified in the supplied material."))
        st.text_area(t("다음에 확인할 근거", "Evidence to check next"), key=f"learning_next:{project_id}", placeholder=t("필요한 자료·조건·전문가 검토를 기록하세요.", "Record the materials, conditions, or expert review needed next."))
        st.caption(t("사용자 작성 메모 · 전문가의 승인이나 관찰 사실을 자동 생성하지 않습니다.", "User-authored notes · expert approval and observed facts are not generated automatically."))
