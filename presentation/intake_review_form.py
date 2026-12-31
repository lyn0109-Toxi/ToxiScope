"""Record explicit reviewer assertions without fetching or verifying studies."""
from copy import deepcopy
import hashlib
import json
import streamlit as st
from core.intake_review import RESULTS
from .i18n import t, selectbox

LABELS = {"not_reviewed": ("미검토", "Not reviewed"), "not_available": ("검토 범위에서 자료 없음", "Unavailable in the reviewed search scope"), "positive": ("양성", "Positive"), "negative": ("음성", "Negative"), "equivocal": ("불명확", "Equivocal"), "conflicting": ("자료 간 상충", "Conflicting evidence")}


def render_intake_review_form(review, *, is_current=True):
    saved, binding = review.get("request") or {}, review.get("input_binding") or {}
    result_labels = {value: t(*LABELS[value]) for value in RESULTS}
    key = "intake-form:" + hashlib.sha256(json.dumps([binding, review.get("catalogue_fingerprint")], sort_keys=True).encode()).hexdigest()[:18]
    with st.expander(t("근거와 노출 시나리오 기록", "Record evidence and an exposure scenario")):
        st.caption(t("입력 시험 결과는 검토자의 기록입니다. 앱이 원문 시험을 독립 검증한 결과는 아닙니다.", "Entered study findings are reviewer records, not studies independently verified by this app."))
        with st.form(key):
            request = {"input_binding": deepcopy(binding)}
            request["jurisdiction"] = selectbox(t("허용섭취량 검토 기관", "Intake reference authority"), ["FDA", "EMA"], index=int(saved.get("jurisdiction")=="EMA"), key=key+":authority")
            st.markdown(t("#### 단일 불순물 비교 시나리오", "#### Single-impurity comparison scenario"))
            st.caption(t("복용량 {dose} mg/day · 농도(ppm) × 복용량(mg/day) = 노출량(ng/day). 제품 적합 판정·규격 채택은 수행하지 않습니다.", "Dose {dose} mg/day · concentration (ppm) × dose (mg/day) = exposure (ng/day). No compliance or specification-adoption decision.", dose=binding.get("daily_dose_mg")))
            request["concentration_ppm"] = st.number_input(t("비교할 불순물 농도 (ppm, 선택 입력)", "Impurity concentration (ppm, optional)"), min_value=0.0, value=saved.get("concentration_ppm"), format="%.6f", key=key+":ppm")
            request["source_applicability_confirmed"] = st.checkbox(t("물질·권역·투여경로·치료기간의 공식 자료 적용 조건을 검토했습니다.", "I reviewed identity, jurisdiction, route and treatment-duration conditions for the official reference."), value=saved.get("source_applicability_confirmed",False), key=key+":scope")
            request["single_impurity_scope_confirmed"] = st.checkbox(t("단일 니트로사민 시나리오입니다(복수 성분 합산 미수행).", "This is a single-nitrosamine scenario (no combined-impurity calculation)."), value=saved.get("single_impurity_scope_confirmed",False), key=key+":single")
            st.markdown(t("#### ICH M7 분류 검토 근거", "#### Evidence for ICH M7 classification review"))
            for col, endpoint, labels in zip(st.columns(2), ("bacterial","carcinogenicity"), (("세균 복귀돌연변이 시험","Bacterial reverse-mutation study"),("발암성 자료","Carcinogenicity data"))):
                with col:
                    st.markdown("**"+t(*labels)+"**")
                    request[endpoint+"_result"] = selectbox(t("자료의 결과","Recorded finding"), RESULTS, index=RESULTS.index(saved.get(endpoint+"_result","not_reviewed")), format_func=result_labels.get, key=key+":"+endpoint+":result")
                    request[endpoint+"_source_url"] = st.text_input(t("원문·검색 보고서 URL (https)","Original study / search-report URL (https)"), value=saved.get(endpoint+"_source_url",""), key=key+":"+endpoint+":url")
                    request[endpoint+"_study_adequacy_confirmed"] = st.checkbox(t("대상 물질·시험조건·적정성 또는 자료 없음의 검색 범위를 검토했습니다.","I reviewed identity, conditions and study adequacy, or the search scope for unavailable data."), value=saved.get(endpoint+"_study_adequacy_confirmed",False), key=key+":"+endpoint+":adequacy")
            with st.expander(t("Class 4 관련 물질 비교","Class 4 reference-compound comparison")):
                request["analogue_smiles"] = st.text_input(t("비교 물질의 SMILES","Reference-compound SMILES"), value=saved.get("analogue_smiles",""), key=key+":analogue")
                request["analogue_source_url"] = st.text_input(t("비교 물질 음성 세균시험 출처 URL","Reference-compound negative bacterial-study URL"), value=saved.get("analogue_source_url",""), key=key+":analogue:url")
                request["analogue_negative_adequacy_confirmed"] = st.checkbox(t("비교 물질의 음성 시험과 적정성을 원문에서 검토했습니다.","I reviewed the reference compound's negative study and its adequacy."), value=saved.get("analogue_negative_adequacy_confirmed",False), key=key+":analogue:negative")
                request["same_alert_environment_confirmed"] = st.checkbox(t("모든 관련 경고의 위치·화학 환경이 비교 가능함을 검토했습니다.","I reviewed positions and chemical environments of all relevant alerts for comparability."), value=saved.get("same_alert_environment_confirmed",False), key=key+":analogue:environment")
            request["reviewer"] = st.text_input(t("검토자","Reviewer"), value=saved.get("reviewer",""), key=key+":reviewer")
            request["notes"] = st.text_area(t("검토 메모 · 자료명·시험조건·검색범위·한계","Review notes · documents, conditions, search scope and limitations"), value=saved.get("notes",""), key=key+":notes", height=100)
            request["human_review_confirmed"] = st.checkbox(t("입력 근거와 한계를 검토했으며, 출력이 최종 규제 분류나 제품 적합 판정이 아님을 확인합니다.","I reviewed the entered evidence and limitations; this is not a final regulatory classification or compliance decision."), value=saved.get("human_review_confirmed",False), key=key+":confirmed")
            submitted = st.form_submit_button(t("근거 검토 적용","Apply evidence review"), disabled=not is_current, key="intake_review_apply", icon=":material/fact_check:")
    return request if submitted else None
