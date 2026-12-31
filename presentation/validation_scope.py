"""Separate implemented graph review from unsupported analytical decisions."""
from collections.abc import Mapping

import pandas as pd
import streamlit as st

from .i18n import t


def render_analysis_scope():
    st.caption(t(
        "입력 구조·근거 검토 도구 · HPLC/LC-MS/NMR 원자료의 시료 성분 확증·함량·유연물질 정량은 수행하지 않습니다.",
        "Graph and evidence review tool · physical-sample identification, assay and related-substance quantitation from HPLC/LC-MS/NMR raw data are not performed."))
    with st.expander(t("기능·밸리데이션 범위", "Function and validation scope"), icon=":material/fact_check:"):
        cards = [
            (t("구조 계산·출처 연결", "Graph calculation and source linkage"),
             t("기술 기능", "Technical function"), "blue",
             t("입력 그래프·분자식·계산 기술값과 참고 구조의 연결을 점검합니다. 물질 동일성이나 실측 물성의 확증은 아닙니다.",
               "Checks supplied graphs, formulae, calculated descriptors and reference linkage. Material identity and measured properties are not verified.")),
            (t("유전독성·QSAR·분해 검토", "Genotoxicity, QSAR and degradation review"),
             t("적용 범위 제한", "Limited scope"), "orange",
             t("확장 구조 규칙·별도 실행하는 로컬 QSAR 모델·공개 시험 요약·반응 가설을 구분합니다. 독립적 상보성 검증·전체 유전독성·최종 ICH M7 분류를 자동 확정하지 않습니다.",
               "Separates expanded structural rules, a separately run local QSAR model, public study summaries and reaction hypotheses. Independent complementarity, overall genotoxicity and final ICH M7 classification are not automatically established.")),
            (t("시료 성분 확증·정량", "Sample identification and quantitation"),
             t("미지원", "Not implemented"), "gray",
             t("피크 동정·면적 적분·검량선·RRF·LOD/LOQ·회수율을 통한 함량·불순물 정량 및 분석법 밸리데이션은 구현돼 있지 않습니다.",
               "Peak identification/integration, calibration, RRF, LOD/LOQ, recovery-based assay/impurity quantitation and analytical-method validation are not implemented.")),
        ]
        for column, (title, state, color, detail) in zip(st.columns(3), cards):
            with column, st.container(border=True):
                st.markdown("**" + title + "**")
                st.badge(state, color=color)
                st.caption(detail)
        st.caption(t("소프트웨어 회귀시험 통과는 독성 예측 성능·실험법·규제 적합성 검증 완료를 의미하지 않습니다.",
                     "Passing software regression checks does not validate toxicological predictive performance, analytical procedures or regulatory suitability."))


def render_source_quality_issues(result, *, key_prefix="assessment"):
    issues = result.get("source_quality_issues", []) if isinstance(result, Mapping) else []
    issues = [row for row in issues if isinstance(row, Mapping)] if isinstance(issues, list) else []
    if not issues:
        return
    st.warning(t("물질·출처 연결 오류가 확인된 로컬 기록 {count}건을 근거에서 제외했습니다. 제외는 음성 결과나 안전 판정이 아닙니다.",
                 "{count} local record(s) with identified identity/source errors were excluded from evidence. Exclusion is not a negative result or safety decision.", count=len(issues)))
    with st.expander(t("제외된 기록·출처 점검", "Excluded records and source review"), icon=":material/block:"):
        for index, issue in enumerate(issues):
            st.write(str(issue.get("recorded_name") or issue.get("compound_name") or issue.get("record_id") or "Reference record"))
            st.caption(t("원본 오류 사유(영문): {reason}", "Recorded error reason: {reason}", reason=str(issue.get("reason") or "Not recorded")))
            urls = issue.get("review_source_urls", [])
            for number, url in enumerate(urls if isinstance(urls, list) else []):
                if isinstance(url, str) and url.startswith("https://"):
                    st.link_button(t("검토 출처 {record}-{number}", "Review source {record}-{number}",
                                     record=index + 1, number=number + 1), url)
        st.caption(t("건수는 제외된 데이터 기록 수이며 독립 시험 수가 아닙니다. 잘못된 원자료는 감사용으로 보존하고 정상 시험 결과로 사용하지 않습니다.",
                     "Counts describe excluded data records, not independent studies. Invalid raw records remain available for audit and are not used as assay findings."))


def render_degradation_quality(audit):
    if not isinstance(audit, Mapping):
        st.warning(t("이 스냅샷에는 분해 규칙 격리 점검이 없습니다. 현재 기준으로 다시 분석해 주세요.",
                     "This snapshot lacks the degradation-rule exclusion review. Reassess using the current policy."))
        return
    st.info(t("정확성 문제로 제외된 규칙 {rules}개 · 이 입력에서 보류된 적용 {inputs}건 · 보류된 산물 조합 {outcomes}건. 생성물 0건은 안정성이나 불순물 부재의 증거가 아닙니다.",
              "Rules excluded for integrity errors: {rules} · applications withheld for this input: {inputs} · outcomes withheld: {outcomes}. Zero products do not establish stability or absence of impurities.",
              rules=audit.get("quarantined_rule_count", 0), inputs=audit.get("blocked_application_count", 0), outcomes=audit.get("blocked_outcome_count", 0)))
    with st.expander(t("반응 가설·보류 사유", "Reaction hypotheses and reasons for withholding"), icon=":material/policy:"):
        rows = [{"Rule": row.get("rule_name"), "Execution status": row.get("execution_status"),
                 "Recorded technical reason (English)": row.get("quarantine_reason") or "",
                 "Chemical prediction validated": False}
                for row in audit.get("rules", []) if isinstance(row, Mapping)]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     alt=t("실행·격리된 분해 규칙의 원본 기술 점검 기록", "Recorded technical review of executed and quarantined degradation rules"))
        st.caption(t("원자·동위원소·전하 보존은 필요한 기술 조건일 뿐, 실제 반응 경로·생성물 형성이나 예측 정확도의 검증이 아닙니다.",
                     "Atom/isotope/charge conservation is a necessary technical condition, not validation of a chemical pathway, product formation or predictive accuracy."))
