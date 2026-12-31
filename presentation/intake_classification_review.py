"""Input-bound intake references and classification evidence, without a verdict."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from html import escape
import math
from numbers import Real
from urllib.parse import urlsplit

import altair as alt
import pandas as pd
import streamlit as st

from .genotox_dashboard import dashboard_asset_uri
from .i18n import language, t
from .icons import svg_icon
from .motion import motion_enabled

SCHEMA = "intake-classification-visuals.v1"
_COMPARISONS = {"below_reference", "at_reference", "above_reference"}
_CODES = {
    "individual_impurity_graph_unconfirmed": ("혼합 단편·동위원소 입력의 개별 불순물 분류는 이 흐름에서 자동 검토하지 않습니다.", "Individual-impurity classification of disconnected or isotope-labelled inputs is not automated in this workflow."),
    "bacterial_positive": ("세균 변이원성 양성 근거 검토", "Bacterial-mutagenicity positive evidence reviewed"),
    "bacterial_negative": ("세균 변이원성 음성 근거 검토", "Bacterial-mutagenicity negative evidence reviewed"),
    "carcinogenicity_positive": ("발암성 양성 근거 검토", "Carcinogenicity-positive evidence reviewed"),
    "reviewer_attestation": ("검토자 확인", "Reviewer attestation"),
    "structural_alert": ("현재 구조 경고", "Current structural alert"),
    "bacterial_data_absence_reviewed": ("세균 변이원성 자료 없음 검토", "Bacterial-data absence reviewed"),
    "carcinogenicity_data_absence_reviewed": ("발암성 자료 없음 검토", "Carcinogenicity-data absence reviewed"),
    "analogue_bacterial_negative": ("관련 물질의 음성 근거 검토", "Negative reference-compound evidence reviewed"),
    "same_alert_environment": ("동일 경고 환경 확인", "Same alert environment attested"),
    "reviewer_attestation_missing": ("검토자 확인이 필요합니다.", "Reviewer attestation is needed."),
    "rule_snapshot_unconfirmed": ("현재 규칙 실행 기록을 확인해야 합니다.", "The current rule-execution snapshot needs review."),
    "bacterial_evidence_not_qualified": ("세균 변이원성 자료의 출처·적절성·검토자 확인이 필요합니다.", "Bacterial evidence needs source, adequacy and reviewer attestations."),
    "carcinogenicity_evidence_not_qualified": ("발암성 자료의 출처·적절성·검토자 확인이 필요합니다.", "Carcinogenicity evidence needs source, adequacy and reviewer attestations."),
    "nitrosamine_specific_followup_needed": ("니트로사민·고역가 우려 구조에 대한 별도 전문가 검토가 필요합니다.", "Nitrosamine/high-potency context requires specialist follow-up."),
    "conflicting_or_equivocal_evidence": ("상충하거나 불명확한 근거를 검토해야 합니다.", "Conflicting or equivocal evidence requires review."),
    "local_qsar_not_experimental_or_complementarity_evidence": ("로컬 QSAR 결과는 실험 결과나 독립적 상보성 근거가 아닙니다.", "Local QSAR output is not an experimental result or independent-complementarity evidence."),
    "reference_not_project_adoption": ("공식표 참고값의 프로젝트 적용은 확정하지 않습니다.", "An official-table reference is not an adopted project intake."),
    "single_impurity_lifetime_reference_only": ("단일 불순물의 평생 노출 참고값 범위입니다.", "The reference concerns lifetime exposure to a single impurity."),
    "no_automatic_ltl_adjustment": ("단기 투여 기간에 따른 자동 보정은 수행하지 않습니다.", "Less-than-lifetime adjustments are not automated."),
    "no_automatic_cpca": ("CPCA 범주·효력을 자동 산출하지 않습니다.", "CPCA categories or potency are not automatically calculated."),
    "no_final_class_or_compliance": ("최종 분류나 적합 판정을 생성하지 않습니다.", "No final classification or compliance verdict is generated."),
    "user_evidence_not_independently_verified": ("사용자가 연결한 시험 근거는 독립적으로 검증되지 않았습니다.", "User-linked study evidence has not been independently verified."),
    "source_snapshot_requires_currency_review": ("로컬 출처 기록의 최신성·적용 조건을 확인해야 합니다.", "The currency and applicability of the local source snapshot require review."),
    "ambiguous_authority_reference": ("관할 내 참고값이 여러 개여서 선택을 보류했습니다.", "Multiple authority references prevent an unambiguous selection."),
    "intake_catalogue_unavailable": ("공식 참고값 자료를 확인하지 못했습니다.", "The official-reference catalogue is unavailable."),
    "saved_review_stale_or_unbound": ("저장된 검토의 버전·입력·출처 연결이 현재 기록과 다릅니다.", "The saved review's version, input or source binding differs from current records."),
    "evidence_not_reviewed": ("분류 근거를 아직 검토하지 않았습니다.", "Classification evidence has not been reviewed."),
    "input_binding_unconfirmed": ("평가 구조와 검토 요청의 연결을 확인하지 못했습니다.", "The assessment and review-request bindings are unconfirmed."),
}


def _text(value):
    return value if isinstance(value, str) else ""


def _l(ko, en, locale):
    return en if locale == "en" else ko


def _localized(value, locale):
    return _text(value.get(locale)) if isinstance(value, Mapping) else ""


def _number(value, *, positive=False):
    if not isinstance(value, Real) or isinstance(value, bool):
        return None
    number = float(value)
    return number if math.isfinite(number) and (number > 0 if positive else number >= 0) else None


def _url(value):
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.netloc and not parsed.username and not parsed.password else ""
    except ValueError:
        return ""


def _codes(value):
    return list(value) if isinstance(value, list) and all(isinstance(v, str) and v for v in value) else None


def code_label(code, locale="ko"):
    """Unknown technical codes stay out of the main reading view."""
    return _l(*_CODES[code], locale) if code in _CODES else _l("추가 근거 확인", "Additional evidence review", locale)


def build_intake_classification_visuals(assessment, review, locale="ko"):
    """Replay a detached snapshot before exposing any number or candidate class."""
    locale = "en" if locale == "en" else "ko"
    assessment = assessment if isinstance(assessment, Mapping) else {}
    review = review if isinstance(review, Mapping) else {}
    try:
        from core.intake_review import SCHEMA as REVIEW_SCHEMA, VERSION, replay_intake_review

        replayed = replay_intake_review(deepcopy(dict(assessment)), deepcopy(dict(review)))
        current = bool(isinstance(replayed, Mapping) and replayed.get("schema") == REVIEW_SCHEMA
                       and replayed.get("version") == VERSION and replayed.get("status") == "current")
    except Exception:
        replayed, current = {}, False
    replayed = replayed if isinstance(replayed, Mapping) else {}
    intake = replayed.get("intake") if current and isinstance(replayed.get("intake"), Mapping) else {}
    classification = replayed.get("classification") if current and isinstance(replayed.get("classification"), Mapping) else {}
    reference = intake.get("reference")
    reference = reference if isinstance(reference, Mapping) else {}
    required_metadata = ("id", "name", "cas", "basis", "source_section", "source_date", "retrieved_on")
    ai = _number(reference.get("ai_ng_day"), positive=True)
    reference_ok = bool(intake.get("status") == "reference_identified" and ai is not None
                        and all(_text(reference.get(k)).strip() for k in required_metadata)
                        and _url(reference.get("source_url")) and _text(intake.get("jurisdiction")))
    comparison = _text(intake.get("comparison_status")) if reference_ok else "withheld"
    exposure = _number(intake.get("exposure_ng_day")) if comparison in _COMPARISONS else None
    ratio = _number(intake.get("ratio")) if exposure is not None and comparison in _COMPARISONS else None
    ppm = _number(intake.get("reference_limit_ppm"), positive=True) if reference_ok and comparison != "withheld" else None
    rows = []
    raw_matrix = classification.get("matrix")
    raw_matrix = raw_matrix if isinstance(raw_matrix, list) else []
    by_class = {r.get("class"): r for r in raw_matrix if isinstance(r, Mapping) and type(r.get("class")) is int}
    for number in range(1, 6):
        row = by_class.get(number, {})
        required, met, missing = (_codes(row.get(k)) for k in ("required", "met", "missing"))
        counts_ok = bool(required is not None and met is not None and missing is not None
                         and len(set(required)) == len(required) and len(set(met)) == len(met)
                         and len(set(missing)) == len(missing) and not set(met).intersection(missing)
                         and set(met).union(missing) <= set(required))
        state = _text(row.get("status")) if current else "unconfirmed"
        if state not in {"supported_review_path", "evidence_missing", "blocked_scope", "conflicting"}:
            state = "unconfirmed"
        rows.append({"class": number, "title": _localized(row.get("title"), locale), "status": state,
                     "required": required if counts_ok else None, "met": met if counts_ok else None,
                     "missing": missing if counts_ok else None, "required_count": len(required) if counts_ok else None,
                     "met_count": len(met) if counts_ok else None, "missing_count": len(missing) if counts_ok else None})
    candidate = classification.get("candidate_class")
    candidate = candidate if current and classification.get("status") == "conditional_candidate" and type(candidate) is int and 1 <= candidate <= 5 else None
    binding = replayed.get("input_binding")
    binding = binding if current and isinstance(binding, Mapping) else {}
    return {"schema": SCHEMA, "locale": locale, "status": "current" if current else "withheld",
            "input_binding": deepcopy(dict(binding)), "reference_status": "reference_identified" if reference_ok else "no_reference" if intake.get("status") == "no_reference" else "withheld",
            "reference": deepcopy(dict(reference)) if reference_ok else None,
            "jurisdiction": _text(intake.get("jurisdiction")) if current else "",
            "reference_ai_ng_day": ai if reference_ok else None, "reference_limit_ppm": ppm,
            "exposure_ng_day": exposure, "exposure_ratio": ratio, "comparison_status": comparison,
            "decision": "expert_review_required", "adopted_ai_ng_day": None,
            "classification_status": _text(classification.get("status")) if current else "unconfirmed",
            "candidate_class": candidate, "final_class": None, "matrix": rows,
            "nitrosamine_scope": classification.get("nitrosamine_scope") is True if current else None,
            "high_potency_scope": classification.get("high_potency_scope") is True if current else None,
            "evidence": deepcopy(classification.get("evidence")) if isinstance(classification.get("evidence"), list) else [],
            "gaps": _codes(classification.get("gaps")) or [], "limitations": _codes(replayed.get("limitations")) or [],
            "source_urls": [u for u in replayed.get("source_urls", []) if _url(u)] if current and isinstance(replayed.get("source_urls"), list) else [],
            "catalogue_version": _text(replayed.get("catalogue_version")) if current else "",
            "originals_unchanged": True,
            "scope": "Reference matching, user-attested evidence and conditional arithmetic; not an adopted intake, safety verdict or final ICH M7 class."}


def intake_comparison_chart(view):
    """Two observed/reference quantities share ng/day; neither is a probability."""
    ai, exposure = view.get("reference_ai_ng_day"), view.get("exposure_ng_day")
    if view.get("status") != "current" or view.get("comparison_status") not in _COMPARISONS or _number(ai, positive=True) is None or _number(exposure) is None or _number(view.get("exposure_ratio")) is None:
        return None
    locale = view.get("locale", "ko")
    values = pd.DataFrame([
        {"kind": _l("공식표 참고값", "Official-table reference", locale), "ng_day": ai, "role": "reference"},
        {"kind": _l("입력 노출량 · 조건부", "Entered exposure · conditional", locale), "ng_day": exposure, "role": "exposure"},
    ])
    return alt.Chart(values).mark_bar(size=25).encode(
        x=alt.X("ng_day:Q", title="ng/day", scale=alt.Scale(zero=True)),
        y=alt.Y("kind:N", title=None, sort=list(values["kind"]), axis=alt.Axis(labelLimit=220)),
        color=alt.Color("role:N", scale=alt.Scale(domain=["reference", "exposure"], range=["#7c919e", "#24828c"]), legend=None),
        tooltip=[alt.Tooltip("kind:N", title=_l("구분", "Quantity", locale)), alt.Tooltip("ng_day:Q", title="ng/day", format=".6g")],
    ).properties(height=110)


def classification_criteria_chart(view):
    """Count supplied evidence criteria, never risk, confidence or class severity."""
    if view.get("status") != "current":
        return None
    locale = view.get("locale", "ko")
    data = []
    for row in view.get("matrix", []):
        for count, label in ((row.get("met_count"), _l("근거 입력됨", "Evidence entered", locale)),
                             (row.get("missing_count"), _l("추가 자료 필요", "Additional evidence needed", locale))):
            if type(count) is int and count > 0:
                data.append({"class": "Class " + str(row["class"]), "state": label, "count": count})
    if not data:
        return None
    states = [_l("근거 입력됨", "Evidence entered", locale), _l("추가 자료 필요", "Additional evidence needed", locale)]
    return alt.Chart(pd.DataFrame(data)).mark_bar(size=20).encode(
        x=alt.X("count:Q", title=_l("근거 기준 수 · 위험도 아님", "Number of evidence criteria · not risk", locale), axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("class:N", title=None, sort=["Class " + str(i) for i in range(1, 6)]),
        color=alt.Color("state:N", scale=alt.Scale(domain=states, range=["#557e94", "#e1e8ed"]), legend=alt.Legend(title=None)),
        tooltip=[alt.Tooltip("class:N", title="ICH M7"), alt.Tooltip("state:N", title=_l("근거 상태", "Evidence state", locale)),
                 alt.Tooltip("count:Q", title=_l("기준 수", "Criteria", locale), format="d")],
    ).properties(height=190)


_STYLES = """<style>
.tg-intake-review{color:#203e4d;font-family:inherit;line-height:1.7;margin:22px 0 16px}
.tg-intake-review .tg-intake-head{display:flex;align-items:center;justify-content:space-between;gap:24px;padding:23px 25px;border:1px solid #cddfe5;border-radius:18px;background:linear-gradient(120deg,#f0f7fa,#fff)}
.tg-intake-review h3{font-size:23px;line-height:1.45;margin:0 0 8px;color:#173f51}.tg-intake-review p{font-size:15px;margin:0;color:#42616e;overflow-wrap:anywhere}
.tg-intake-review .tg-intake-art{flex:0 0 24%;max-width:280px;pointer-events:none}.tg-intake-art img{display:block;width:100%;height:auto}
.tg-intake-overview{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:16px 0}
.tg-intake-step{position:relative;padding:20px;border:1px solid #d1dfe5;border-radius:16px;background:white;min-width:0}
.tg-intake-step h4{display:flex;gap:9px;align-items:center;font-size:16px;line-height:1.5;margin:0 0 13px;color:#365a6b}
.tg-intake-step strong{display:block;font-size:23px;font-weight:650;line-height:1.4;margin:0 0 8px;color:#20485b;overflow-wrap:anywhere}
.tg-intake-step::after{content:"";position:absolute;inset:0;border:2px solid #408d98;border-radius:inherit;opacity:0;pointer-events:none}
.tg-intake-review[data-motion-enabled="true"] .tg-intake-step::after{animation:tg-intake-guide 1s ease-out 1 both}.tg-intake-step:nth-child(2)::after{animation-delay:.8s!important}.tg-intake-step:nth-child(3)::after{animation-delay:1.6s!important}
@keyframes tg-intake-guide{0%,100%{opacity:0}35%,65%{opacity:.75}}
.tg-intake-review[data-motion-enabled="false"] .tg-intake-step::after{animation:none!important;opacity:0!important}
.tg-m7-matrix{display:grid;gap:12px;margin:17px 0}.tg-m7-row{display:grid;grid-template-columns:minmax(165px,.75fr) minmax(0,2fr);gap:18px;padding:18px 20px;border:1px solid #d1dfe5;border-radius:15px;background:#fff;line-height:1.6}
.tg-m7-row[data-candidate="true"]{border-color:#6b95a8;box-shadow:inset 4px 0 #6b95a8}.tg-m7-row h4{font-size:17px;margin:0 0 6px;color:#244e60}.tg-m7-row p{font-size:15px;color:#496471;margin:0}.tg-m7-row .tg-m7-status{display:inline-block;font-size:13px;padding:4px 9px;border-radius:7px;background:#edf3f6;color:#355b6b;margin-top:9px}
.tg-m7-criteria{display:flex;flex-wrap:wrap;gap:8px;align-content:center}.tg-m7-criterion{display:inline-flex;align-items:center;gap:7px;border:1px solid #d8e3e9;border-radius:9px;padding:7px 10px;font-size:14px;color:#43606e;background:#f6f9fb}.tg-m7-criterion[data-state="entered"]{background:#eaf2f6;border-color:#cadde7;color:#2e5365}.tg-m7-criterion b{font-weight:650}.tg-intake-identity{font-size:14px;line-height:1.7;color:#496575;margin:13px 2px 0}
@media(max-width:850px){.tg-intake-overview{grid-template-columns:minmax(0,1fr)}.tg-intake-step strong{font-size:22px}.tg-intake-review .tg-intake-art{max-width:210px;flex-basis:28%}.tg-m7-row{grid-template-columns:minmax(145px,.75fr) minmax(0,2fr);gap:12px}}
@media(max-width:560px){.tg-intake-review .tg-intake-head{padding:20px;display:block}.tg-intake-review .tg-intake-art{max-width:170px;margin:15px 0 0}.tg-m7-row{grid-template-columns:minmax(0,1fr)}.tg-intake-review h3{font-size:21px}}
@media(prefers-reduced-motion:reduce){.tg-intake-review .tg-intake-step::after{animation:none!important;opacity:0!important}}
</style>"""


def _format(value):
    return format(value, ".6g") if _number(value) is not None else "—"


def intake_overview_html(view, *, enabled=False, asset_uri=None):
    locale = view.get("locale", "ko")
    l = lambda ko, en: _l(ko, en, locale)
    ai = view.get("reference_ai_ng_day")
    reference = _format(ai) + " ng/day" if ai is not None else l("연결된 참고값 없음", "No linked reference") if view.get("reference_status") == "no_reference" else l("참고값 확인 보류", "Reference check withheld")
    candidate = view.get("candidate_class")
    candidate_text = l("검토 후보 미정", "Review candidate undetermined") if candidate is None else l("검토 후보 · Class ", "Review candidate · Class ") + str(candidate)
    cards = [
        ("scale", l("허용섭취량 · 공식표 참고값", "Acceptable intake · official-table reference"), reference,
         l("프로젝트에 채택한 허용섭취량이 아닙니다.", "Not an acceptable intake adopted for this project.")),
        ("document", l("ICH M7 근거 검토", "ICH M7 evidence review"), candidate_text,
         l("후보와 최종 분류를 구분합니다. 최종 분류는 미결정입니다.", "A candidate is separate from a final class. The final class remains unassigned.")),
        ("molecule", l("동일 구조 연결", "Same-graph linkage"), l("입력 구조 연결 확인", "Input-graph linkage checked") if view.get("status") == "current" else l("연결 미확인", "Linkage unconfirmed"),
         l("구조 연결은 원료·제품의 실제 동일성을 입증하지 않습니다.", "Graph linkage does not establish actual material or product identity.")),
    ]
    content = "".join('<article class="tg-intake-step"><h4>' + svg_icon(icon, 22) + escape(title) + '</h4><strong>' + escape(value) + '</strong><p>' + escape(detail) + '</p></article>' for icon, title, value, detail in cards)
    image = '<div class="tg-intake-art" data-decorative="true"><img src="' + escape(asset_uri, quote=True) + '" alt="" aria-hidden="true"></div>' if isinstance(asset_uri, str) and asset_uri.startswith('data:image/png;base64,') else ""
    return _STYLES + '<section class="tg-intake-review" data-motion-enabled="' + ('true' if enabled is True else 'false') + '" aria-label="' + escape(l("허용섭취량과 분류 근거 검토", "Intake and classification evidence review"), quote=True) + '"><div class="tg-intake-head"><div><h3>' + escape(l("공식 허용섭취량 · ICH M7 근거 검토", "Official intake references · ICH M7 evidence review")) + '</h3><p>' + escape(l("공식표의 값, 입력 노출량과 분류 근거를 구분해 읽습니다. AI는 허용섭취량을 뜻하며 인공지능 점수나 QSAR의 ADI가 아닙니다.", "Read official-table values, entered exposure and classification evidence separately. AI means acceptable intake, distinct from artificial intelligence or a QSAR ADI.")) + '</p></div>' + image + '</div><div class="tg-intake-overview">' + content + '</div></section>'


def classification_matrix_html(view):
    locale = view.get("locale", "ko")
    states = {"supported_review_path": _l("검토 경로에 근거 입력됨", "Evidence entered for this review path", locale),
              "evidence_missing": _l("추가 자료 필요", "Additional evidence needed", locale),
              "blocked_scope": _l("적용 범위 검토 필요", "Scope review needed", locale),
              "conflicting": _l("상충 근거 검토 필요", "Conflicting evidence needs review", locale),
              "unconfirmed": _l("근거 상태 미확인", "Evidence state unconfirmed", locale)}
    rows = []
    for row in view.get("matrix", []):
        criteria = []
        for key, symbol, state in (("met", "+", "entered"), ("missing", "?", "missing")):
            for code in row.get(key) or []:
                criteria.append('<span class="tg-m7-criterion" data-state="' + state + '"><b aria-hidden="true">' + symbol + '</b>' + escape(code_label(code, locale)) + '</span>')
        if not criteria:
            criteria.append('<p>' + escape(_l("기준별 자료 연결 미확인", "Criterion-level records unconfirmed", locale)) + '</p>')
        number = row["class"]
        title = row.get("title") or _l("근거 확인 필요", "Evidence review needed", locale)
        rows.append('<article class="tg-m7-row" data-class="' + str(number) + '" data-candidate="' + ('true' if view.get("candidate_class") == number else 'false') + '"><div><h4>Class ' + str(number) + '</h4><p>' + escape(title) + '</p><span class="tg-m7-status">' + escape(states.get(row.get("status"), states["unconfirmed"])) + '</span></div><div class="tg-m7-criteria">' + ''.join(criteria) + '</div></article>')
    return '<div class="tg-m7-matrix" aria-label="' + escape(_l("ICH M7 다섯 분류의 근거 매트릭스", "Evidence matrix for five ICH M7 classes", locale), quote=True) + '">' + ''.join(rows) + '</div>'


def render_intake_classification_review(assessment, review, *, key_prefix="intake-classification-review"):
    """Render replayed references and evidence; preserve the caller's snapshots."""
    view = build_intake_classification_visuals(assessment, review, language())
    st.html(intake_overview_html(view, enabled=motion_enabled(), asset_uri=dashboard_asset_uri()))
    if view["status"] != "current":
        st.warning(t("저장된 입력·버전·근거 연결을 확인하지 못했습니다. 참고값·노출 비교·분류 후보의 해석을 보류합니다.", "The saved input, version or evidence linkage is unconfirmed. Reference values, exposure comparisons and classification candidates are withheld."))
    reference = view["reference"]
    if reference:
        st.markdown(t("#### 공식표 참고값과 적용 범위", "#### Official-table reference and applicability"))
        columns = st.columns(3)
        columns[0].metric(t("공식표 허용섭취량 참고값", "Official-table acceptable-intake reference"), _format(view["reference_ai_ng_day"]) + " ng/day", border=True)
        columns[1].metric(t("관할 기준", "Jurisdiction"), view["jurisdiction"], border=True)
        columns[2].metric(t("물질 일치 범위", "Identity-match scope"), t("동일 입력 그래프", "Same submitted graph"), border=True)
        st.caption(t("공식표 참고값이며 프로젝트 적용·규격·관리 적합성을 확정하지 않습니다. 출처의 조건과 물질 동일성은 전문가가 확인해야 합니다.", "This is an official-table reference; it does not establish project applicability, a specification or acceptable control. Source conditions and substance identity require expert review."))
        st.write(t("기록된 물질명 / CAS: ", "Recorded substance / CAS: ") + reference["name"] + " / " + reference["cas"])
        date_cols = st.columns(2)
        date_cols[0].caption(t("출처 기준일: {date}", "Source as of: {date}", date=reference["source_date"]))
        date_cols[1].caption(t("로컬 자료 확인일: {date}", "Local source checked on: {date}", date=reference["retrieved_on"]))
        if _text(reference.get("source_document_date")):
            st.caption(t("문서 머리말 일자(원문): {date} · {reference}", "Document-header date (recorded): {date} · {reference}", date=reference["source_document_date"], reference=_text(reference.get("source_document_reference"))))
        st.caption(t("출처 위치(원문): {section}", "Source section (recorded): {section}", section=reference["source_section"]))
        basis = {"compound_specific": t("공식표의 물질별 근거", "Compound-specific basis reported by the official table"), "cpca": t("공식표의 CPCA 기반 참고값", "CPCA-based reference reported by the official table")}.get(reference.get("basis"))
        if basis:
            st.caption(basis)
        if type(reference.get("potency_category")) is int and 1 <= reference["potency_category"] <= 5:
            st.caption(t("공식표 CPCA 효력 범주(기재값): {category} · 본 앱의 계산값이나 ICH M7 불순물 분류가 아닙니다.", "Official-table CPCA potency category (recorded): {category} · not calculated by this app and not an ICH M7 impurity class.", category=reference["potency_category"]))
        st.link_button(t("선택한 공식 출처 열기", "Open the selected official source"), reference["source_url"])
        chart = intake_comparison_chart(view)
        if chart is not None:
            st.markdown(t("#### 입력 노출량 · 조건부 참고 비교", "#### Entered exposure · conditional reference comparison"))
            st.altair_chart(chart, width="stretch", key=key_prefix + "-exposure")
            metric_cols = st.columns(3)
            metric_cols[0].metric(t("입력 노출량 · 검증 전", "Entered exposure · unverified"), _format(view["exposure_ng_day"]) + " ng/day", border=True)
            metric_cols[1].metric(t("노출량 / 공식표 참고값", "Exposure / official-table reference"), _format(view["exposure_ratio"]) + "×", border=True)
            if view["reference_limit_ppm"] is not None:
                metric_cols[2].metric(t("조건부 참고 농도", "Conditional reference concentration"), _format(view["reference_limit_ppm"]) + " ppm", border=True)
            comparison_names = {"below_reference": t("입력값이 참고값보다 작음", "Entered value is below the reference"), "at_reference": t("입력값이 참고값과 같음", "Entered value equals the reference"), "above_reference": t("입력값이 참고값보다 큼", "Entered value is above the reference")}
            st.write(comparison_names[view["comparison_status"]])
            st.caption(t("사용자가 확인한 적용 조건·단일 불순물·정량 입력을 전제로 한 산술 비교입니다. 비율은 독성 확률·안전성 백분율이 아니며 적합·부적합 판정이 아닙니다.", "This arithmetic comparison is conditional on user-confirmed applicability, single-impurity scope and quantitative inputs. The ratio is not a toxicity probability, safety percentage or compliance verdict."))
        else:
            st.info(t("정량 노출량과 적용 조건의 연결이 확인되지 않아 노출 비교 그래프를 표시하지 않습니다. 노출이 0이라는 뜻이 아닙니다.", "No exposure-comparison graph is shown because quantitative exposure and applicability conditions are unconfirmed. This does not mean zero exposure."))
    elif view["reference_status"] == "no_reference":
        st.info(t("현재 구조·관할 조건에 연결된 공식표 참고값이 없습니다. 허용섭취량이 없거나 노출이 허용된다는 결론이 아닙니다.", "No official-table reference is linked for the current graph and jurisdiction. This does not establish absence of an acceptable intake or permitted exposure."))
    st.markdown(t("#### ICH M7 · 다섯 분류의 근거 지도", "#### ICH M7 · evidence map for five classes"))
    st.caption(t("기준별 자료의 입력 여부를 보여줍니다. 기준 수·막대 길이는 위험도·독성 강도·확률이 아닙니다. 사용자 연결 자료는 독립적으로 확인된 원시험과 구분합니다.", "This shows whether criterion-level records were entered. Criterion counts and bar lengths are not risk, toxicity severity or probabilities. User-linked records remain distinct from independently reviewed original studies."))
    st.caption(t("지원하는 검토 경로만 표시합니다. 발암성 음성 근거 및 외부 상보적 QSAR를 이용하는 일부 Class 5 경로는 이 흐름에서 자동 평가하지 않습니다.", "Only supported review paths are shown. Some Class 5 paths involving negative carcinogenicity evidence or external complementary QSAR are not automatically assessed in this workflow."))
    chart = classification_criteria_chart(view)
    if chart is not None:
        st.altair_chart(chart, width="stretch", key=key_prefix + "-criteria")
    st.html(classification_matrix_html(view))
    if view["nitrosamine_scope"] or view["high_potency_scope"]:
        st.info(t("니트로사민·고역가 우려 문맥에서는 일반 Ames 모델이나 구조 경고만으로 Class 4·5 후보나 물질별 허용섭취량을 자동 확정하지 않습니다.", "In a nitrosamine/high-potency context, a general Ames model or structural alert alone does not automatically establish a Class 4/5 candidate or a substance-specific acceptable intake."))
    st.caption(t("최종 ICH M7 분류: 미결정 · 프로젝트에 채택한 허용섭취량: 미결정", "Final ICH M7 class: unassigned · project-adopted acceptable intake: unassigned"))
    with st.expander(t("검토 공백·근거 기록·기술 상세", "Review gaps, evidence records and technical details"), expanded=False):
        for code in dict.fromkeys(view["gaps"] + view["limitations"]):
            st.write(code_label(code, view["locale"]))
        if reference:
            st.caption(t("참고값 산정 근거(원문): {basis}", "Reference basis (recorded): {basis}", basis=_text(reference.get("basis"))))
            for item in reference.get("limitations", []) if isinstance(reference.get("limitations"), list) else []:
                if isinstance(item, str):
                    st.caption(t("출처 한계(원문): {value}", "Source limitation (recorded): {value}", value=item))
        if view["evidence"]:
            st.caption(t("사용자 연결 근거 · 독립 검증 없음", "User-linked evidence · not independently verified"))
            st.json(view["evidence"])
        st.json({"input_binding": view["input_binding"], "catalogue_version": view["catalogue_version"], "classification_status": view["classification_status"], "gap_codes": view["gaps"], "limitation_codes": view["limitations"], "matrix": view["matrix"]})
        for number, url in enumerate(dict.fromkeys(view["source_urls"]), 1):
            st.link_button(t("공식 검토 출처 {number}", "Official review source {number}", number=number), url)
    return view
