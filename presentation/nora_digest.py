"""Context-bound NORA digest window with explicit, session-only source lookup."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from html import escape
import json
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st

from core.substance_sources import make_source_targets, lookup_substance_sources, target_fingerprint, validate_source_review
from presentation.i18n import language, t
from presentation.impurity_translations import study_text
from presentation.motion import motion_enabled
from presentation.nora_digest_graphics import (display_text, fact_html, launcher_html, plain, stage_html,
    story_card_html, story_lead_html)


_EXPORT_SCHEMA = "nora-digest-window-export.v1"
_STATE_KEY = "nora_digest_workspaces"
_ACTIVE_KEY = "nora_digest_active_context"
_EXPORT_KEY = "nora_digest_export"
_OPEN_KEY = "nora_digest_window_open"


def build_nora_digest(*args: Any, **kwargs: Any) -> dict[str, Any]:
    # Import at use time; importing this UI module does not build or fetch data.
    from core.nora_digest import build_nora_digest as build
    return build(*args, **kwargs)


def _json(value: Any) -> str | None:
    try:
        return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None


def _fingerprint(value: Any) -> str | None:
    encoded = _json(value)
    return hashlib.sha256(encoded.encode()).hexdigest() if encoded is not None else None


def _safe_url(value: Any) -> str | None:
    value = plain(value)
    if not value or any(character.isspace() or ord(character) < 32 for character in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
            return None
    except (ValueError, UnicodeError):
        return None
    return value


def _mappings(value: Any) -> list[Mapping[str, Any]]:
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def _lines(value: Any) -> list[str]:
    if isinstance(value, list):
        return [text for item in value if (text := display_text(item.get("text", item) if isinstance(item, Mapping) else item))]
    text = display_text(value)
    return [text] if text else []


def _label_name(value: Mapping[str, Any]) -> str:
    name = plain(value.get("name"))
    korean = plain(value.get("name_ko"))
    return (korean or name) if language() == "ko" else (name or korean)


def _substance_scope_label(value: Any, *, identity: bool = False) -> str:
    """Translate known display categories without promoting their evidence."""
    origins = {
        "parent": ("분석 대상 구조", "Assessed parent graph"),
        "official_reference": ("공식 자료의 명칭 연결", "Name linked in an official source"),
        "official_identity_candidate": ("공식 표기 연결 후보", "Official-designation identity candidate"),
        "legacy_local_reference": ("기존 로컬 참고 기록", "Legacy local reference"),
        "reaction_prediction": ("반응 규칙 예측", "Reaction-rule prediction"),
        "unclassified_reference": ("출처 항목 · 동일성 미확정", "Source item · identity unresolved"),
    }
    identities = {
        "submitted_graph_unverified": ("입력 그래프 · 물질 동일성 미검증", "Submitted graph · material identity unverified"),
        "reference_name_linked": ("참고 명칭 연결 · 동일성 미확인", "Reference name linked · identity not verified"),
        "source_linked_candidate": ("명칭·CAS 연결 후보 · 표준품 동일성 미확인", "Name/CAS-linked candidate · reference-standard identity not verified"),
        "unresolved_source_item": ("출처 표기만 확인 · 화학적 동일성 미확정", "Source designation only · chemical identity unresolved"),
        "legacy_unverified": ("로컬 기록 · 동일성 미검증", "Local record · identity unverified"),
        "identity_conflict": ("동일성 충돌 · 구조·시험 연결 보류", "Identity conflict · structure and study linkage withheld"),
        "predicted_graph": ("예측 구조 · 생성·검출 미확인", "Predicted graph · formation and detection not verified"),
        "unconfirmed_snapshot": ("저장 항목 연결 미확인 · 구조·시험 보류", "Snapshot linkage unconfirmed · structure and study linkage withheld"),
    }
    fallback = ("동일성 범위 미확인", "Identity scope unknown") if identity else ("자료 구분 미확인", "Source type unknown")
    return t(*(identities if identity else origins).get(plain(value), fallback))


def _status(value: Any) -> str:
    labels = {
        "loaded": t("불러온 자료", "Loaded record"),
        "discovery_link": t("탐색 링크 · 미조회", "Discovery link · not fetched"),
        "error": t("조회·연결 오류", "Lookup/linkage issue"),
        "local_unverified": t("로컬 기록 · 미검증", "Local record · unverified"),
        "quarantined": t("격리된 출처·동일성 기록 · 시험 근거에서 제외", "Quarantined source/identity record · excluded from assay evidence"),
        "model_reported": t("계산모델 보고 · 시험 관찰 아님", "Model-reported output · not an assay observation"),
        "model_withheld": t("계산모델 해석 보류 · 시험 결과 아님", "Model interpretation withheld · not an assay result"),
        "source_records_loaded": t("출처 기록 조회됨", "Source records retrieved"),
        "partial": t("일부 자료만 조회됨", "Partial retrieval"),
        "not_found": t("조회 결과 없음 · 음성 아님", "No records returned · not a negative result"),
        "lookup_error": t("조회 실패", "Lookup failed"),
        "binding_failed": t("구조 연결 실패", "Graph binding failed"),
        "ambiguous_identity": t("물질 연결 불명확", "Ambiguous identity binding"),
        "target_unavailable": t("조회할 구조 미확인", "Queryable graph unavailable"),
        "consent_required": t("외부 조회 미실행", "External lookup not performed"),
    }
    return labels.get(plain(value), plain(value) or t("상태 미기록", "Status not recorded"))


def _clear_active() -> None:
    st.session_state[_ACTIVE_KEY] = None
    st.session_state[_OPEN_KEY] = None
    st.session_state.pop(_EXPORT_KEY, None)
    for key in list(st.session_state):
        if isinstance(key, str) and key.startswith("nora_digest_consent_"):
            st.session_state[key] = False


def invalidate_nora_digest() -> None:
    """Hide this component's active export/consent after a main-context change.

    Historical source caches and window preferences remain session-local and
    hidden. No SAR, BE, NTR, locale or global motion state is changed.
    """
    _clear_active()


def _workspace(context_id: str) -> dict[str, Any]:
    workspaces = st.session_state.get(_STATE_KEY)
    if not isinstance(workspaces, dict):
        workspaces = {}
        st.session_state[_STATE_KEY] = workspaces
    state = workspaces.get(context_id)
    if not isinstance(state, dict):
        state = {"reviews": {}, "attempts": [], "ui_errors": {}}
        workspaces[context_id] = state
    for key, empty in (("reviews", {}), ("attempts", []), ("ui_errors", {})):
        if not isinstance(state.get(key), type(empty)):
            state[key] = empty
    return state


def _targets(name: Any, assessment: Any, inventory: Any) -> list[dict[str, Any]]:
    values = make_source_targets(name, assessment, inventory)
    return [dict(item) for item in values if isinstance(item, Mapping)] if isinstance(values, list) else []


def _accepted_reviews(state: Mapping[str, Any], targets: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    accepted, issues = [], []
    reviews = state.get("reviews")
    reviews = reviews if isinstance(reviews, Mapping) else {}
    for target in targets:
        fingerprint = target_fingerprint(target)
        if fingerprint not in reviews:
            continue
        review = reviews[fingerprint]
        try:
            valid = validate_source_review(review, target)
        except Exception:
            valid = False
        if valid:
            accepted.append(deepcopy(review))
        else:
            issues.append(_label_name(target) or plain(target.get("target_id")))
    return accepted, issues


def _shared_rule_limits(report: Mapping[str, Any]) -> list[str]:
    """Collect only exact inherited rule limits, retaining originals unchanged."""
    originals = report.get("originals")
    if not isinstance(originals, Mapping):
        return []
    assessments = [originals.get("assessment")]
    inventory = originals.get("inventory")
    if isinstance(inventory, Mapping):
        assessments.extend(row.get("rule_assessment") for row in _mappings(inventory.get("rows")))
    limits: list[str] = []
    for assessment in assessments:
        if isinstance(assessment, Mapping):
            for item in _lines(assessment.get("limitations")):
                if item not in limits:
                    limits.append(item)
    return limits


def _fact(value: Mapping[str, Any], *, study: Mapping[str, Any] | None = None, shared_limits: list[str] | None = None) -> None:
    text = display_text(value.get("text"))
    if not text:
        return
    qualifications = _lines(value.get("qualifications"))
    limits = _lines(value.get("limitations"))
    if shared_limits:
        limits = [item for item in limits if item not in shared_limits]
    if value.get("kind") == "limited_rule_screen":
        qualifications.insert(0, t("구현된 규칙 범위만 확인 · 규칙 미일치는 독성 음성·안전성 확인이 아닙니다.",
            "Implemented rules only · no rule match does not establish a negative toxicity result or safety."))
    if study is not None:
        qualifications = [study_text(study, "reporter_qualification", item) for item in qualifications]
        limits = [study_text(study, "limitations", item) for item in limits]
    conditions = value.get("conditions")
    if isinstance(conditions, Mapping):
        labels = {
            "test_system": t("시험계", "Test system"), "species": t("종", "Species"),
            "metabolic_activation": t("대사활성화", "Metabolic activation"), "route": t("경로", "Route"),
            "dose_text": t("용량·농도", "Dose/concentration"), "exposure_time": t("노출·채취", "Exposure/sampling"),
            "study_date": t("시험일 기록", "Recorded study date"),
        }
        for field, label in labels.items():
            raw = plain(conditions.get(field))
            if raw:
                displayed = study_text(study, field, raw) if study is not None else raw
                qualifications.append(label + ": " + displayed)
    qualifications += limits
    units = plain(value.get("units"))
    if units:
        qualifications.append(t("단위: ", "Units: ") + units)
    ids = value.get("source_ids")
    ids = [plain(item) for item in ids if plain(item)] if isinstance(ids, list) else []
    st.html(fact_html(text, kind=plain(value.get("kind")), qualifications=qualifications, source_ids=ids,
        reported_result=plain(value.get("reported_result"))))


def _facts(values: Any, *, limit: int | None = None, studies: Any = None, compact_provider_limits: bool = False,
           shared_rule_limits: list[str] | None = None) -> None:
    records = _mappings(values)
    known_studies = _mappings(studies)
    shared_limits = []
    if compact_provider_limits and records:
        shared_limits = [item for item in _lines(records[0].get("limitations"))
                         if all(item in _lines(record.get("limitations")) for record in records)]
    for value in records if limit is None else records[:limit]:
        study = next((item for item in known_studies if item.get("endpoint") == value.get("endpoint")
            and item.get("source_group_id") == value.get("source_group_id")
            and item.get("result_summary") == value.get("quoted_summary")), None)
        inherited_limits = shared_rule_limits if value.get("kind") == "limited_rule_screen" else shared_limits
        _fact(value, study=study, shared_limits=inherited_limits)
    if shared_limits:
        with st.expander(t("이 외부 조회 기록들의 공통 한계", "Shared limits of these external records"), expanded=False):
            for item in shared_limits:
                st.write(item)


def _source_controls(context_id: str, targets: list[dict[str, Any]], state: dict[str, Any]) -> None:
    with st.expander(t("선택한 구조의 외부 자료 확장", "Expand sources for selected graphs"), expanded=False, icon=":material/travel_explore:"):
        st.write(t("기존 자료 요약은 외부 조회 없이 사용할 수 있습니다. 아래 동의와 버튼을 함께 눌러야 PubChem 조회가 실행됩니다.",
                   "The loaded-record digest works without external lookup. A PubChem request runs only after the consent checkbox and action button below."))
        parent = next((target for target in targets if target.get("role") == "parent" and target.get("queryable") is True), None)
        related = [target for target in targets if target.get("role") == "related" and target.get("queryable") is True]
        by_id = {plain(target.get("target_id")): target for target in related if plain(target.get("target_id"))}
        choice_key = "nora_digest_targets_" + context_id[:20]
        if choice_key not in st.session_state:
            st.session_state[choice_key] = deepcopy(state.get("selected_target_ids", []))
        saved = st.session_state.get(choice_key, [])
        if not isinstance(saved, list) or any(item not in by_id for item in saved) or len(saved) > 3:
            st.session_state[choice_key] = []
        label_map = {identifier: _label_name(target) + " · " + identifier for identifier, target in by_id.items()}
        locale_key = "nora_digest_choice_locale_" + context_id[:20]
        if st.session_state.get(locale_key) != language() and choice_key in st.session_state:
            st.session_state[choice_key] = st.session_state[choice_key]
        st.session_state[locale_key] = language()
        selected_ids = st.multiselect(t("함께 조회할 관련 물질 · 최대 3개", "Related substances to query · up to 3"),
            list(by_id), key=choice_key, format_func=lambda identifier: label_map[identifier], max_selections=3,
            help=t("조회 가능한 참고·후보·예측 구조만 선택할 수 있습니다. 선택은 동일성·생성·검출 확인이 아닙니다.",
                   "Only queryable reference, candidate or predicted graphs can be selected. Selection does not establish identity, formation or detection."))
        state["selected_target_ids"] = list(selected_ids)
        selected = ([parent] if parent is not None else []) + [by_id[identifier] for identifier in selected_ids]
        selected_fingerprint = _fingerprint([target_fingerprint(target) for target in selected]) or "unavailable"
        token = context_id[:20] + "_" + selected_fingerprint[:16]
        if parent:
            st.write(t("부모 구조 포함: {name}", "Parent graph included: {name}", name=_label_name(parent)))
        else:
            st.warning(t("부모 구조는 현재 조회 조건에 맞지 않아 포함하지 않았습니다.", "The parent graph is unavailable for this lookup and is not included."))
        st.dataframe(pd.DataFrame([{
            t("대상", "Target"): _label_name(target), t("구분", "Role"): target.get("role"),
            "SMILES": target.get("canonical_smiles"), t("구조 지문", "Graph fingerprint"): target.get("graph_fingerprint"),
        } for target in selected]), hide_index=True, width="stretch",
            alt=t("명시적으로 선택한 외부 조회 대상과 PubChem에 전송할 SMILES", "Explicitly selected lookup targets and the SMILES to be sent to PubChem"))
        consent = st.checkbox(t("표시된 SMILES를 PubChem에 전송하는 데 동의합니다.", "I agree to send the displayed SMILES to PubChem."),
            value=False, key="nora_digest_consent_" + token,
            help=t("물질명·고객 문서는 전송하지 않습니다. 조회 결과와 실패 기록은 이 세션에만 보관합니다.",
                   "Names and customer documents are not sent. Retrieved records and failures are kept only in this session."))
        fetch = st.button(t("선택한 구조의 공개 자료 조회·새로고침", "Fetch or refresh public records for selected graphs"),
            key="nora_digest_fetch_" + token, disabled=not consent or not selected,
            icon=":material/cloud_download:")
        if fetch and consent and selected and st.session_state.get(_ACTIVE_KEY) == context_id:
            with st.spinner(t("선택한 SMILES로 PubChem 자료를 조회하고 있습니다.", "Fetching PubChem records for the selected SMILES.")):
                for target in selected:
                    fingerprint = target_fingerprint(target)
                    state["reviews"].pop(fingerprint, None)
                    state["ui_errors"].pop(fingerprint, None)
                    attempted = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    try:
                        review = lookup_substance_sources(deepcopy(target), allow_external=True)
                        if not validate_source_review(review, target):
                            raise ValueError(t("조회 결과의 대상·구조 연결을 확인하지 못했습니다.", "The returned target/graph binding could not be confirmed."))
                        state["reviews"][fingerprint] = deepcopy(review)
                        status = plain(review.get("status"))
                        error = None
                    except Exception as exc:
                        status = "lookup_error"
                        error = str(exc) or type(exc).__name__
                        state["ui_errors"][fingerprint] = {"target_id": target.get("target_id"), "target_fingerprint": fingerprint,
                            "attempted_at_utc": attempted, "error": error}
                    state["attempts"].append({"target_id": target.get("target_id"), "target_fingerprint": fingerprint,
                        "attempted_at_utc": attempted, "status": status, "error": error})
        unavailable = [target for target in targets if target.get("queryable") is not True]
        if unavailable:
            with st.expander(t("조회하지 않는 대상과 이유", "Unavailable targets and reasons"), expanded=False):
                for target in unavailable:
                    st.write((_label_name(target) or plain(target.get("target_id"))) + " · " + plain(target.get("unavailable_reason")))
        if state["attempts"]:
            st.write(t("이 세션의 실제 조회 시도", "Actual lookup attempts in this session"))
            st.dataframe(pd.DataFrame(deepcopy(state["attempts"])), hide_index=True, width="stretch",
                alt=t("선택한 대상별 실제 외부 조회 시각·상태·오류", "Actual external lookup times, status and errors for the selected targets"))
        st.write(t("세션 내 보관 · 창을 닫기 전 JSON을 내려받으세요. 닫기·언어·동작 변경은 새 조회를 실행하지 않습니다.",
                   "Session-only storage · download the JSON before ending the session. Closing, language changes and motion settings do not run new lookups."))


def _render_ledger(report: Mapping[str, Any]) -> None:
    sources = _mappings(report.get("sources"))
    st.markdown("### " + t("출처 원장", "Source ledger"))
    st.write(t("불러온 기록과 미조회 탐색 링크를 구분합니다. 연결·불러옴은 원시험 검증이나 독립 재현을 뜻하지 않습니다.",
               "Loaded records and unrequested discovery links are distinguished. Linkage or retrieval does not establish original-study verification or independent replication."))
    if not sources:
        st.info(t("표시할 출처 기록이 없습니다. 자료 부재나 음성 판정이 아닙니다.", "No source records are available for display. This is not proof of absence or a negative conclusion."))
    for source in sources:
        identifier = plain(source.get("id")) or plain(source.get("source_id"))
        state = plain(source.get("state"))
        record = source.get("record")
        portal_name = plain(record.get("name")) if state == "discovery_link" and isinstance(record, Mapping) else ""
        title = portal_name or display_text(source.get("title")) or display_text(source.get("label")) or identifier
        with st.container(border=True):
            st.html('<strong style="font-size:16px;line-height:1.65;overflow-wrap:anywhere;">' + escape(title) + '</strong>')
            st.write(_status(state) + " · " + identifier)
            checked = plain(source.get("source_checked_on")) or plain(source.get("fetched_at_utc"))
            if checked:
                st.write(t("기록에 저장된 확인·조회 시각: {date}", "Recorded source-check/retrieval time: {date}", date=checked))
            for qualification in _lines(source.get("qualifications")) + _lines(source.get("limitations")):
                st.write(qualification)
            url = _safe_url(source.get("url")) or _safe_url(source.get("source_url"))
            if url:
                st.link_button(t("탐색 경로 열기 · 미조회", "Open discovery route · not fetched") if state == "discovery_link"
                    else t("출처 링크 열기", "Open source link"), url, icon=":material/open_in_new:")
            with st.expander(t("원본 출처 기록", "Original source record"), expanded=False):
                payload = _json(source)
                if payload:
                    st.code(payload, language="json")


def _story_evidence(section: Mapping[str, Any], report: Mapping[str, Any], *, title: str) -> None:
    items = _mappings(section.get("items"))
    if not items:
        return
    sources = {plain(item.get("id")) or plain(item.get("source_id")): item for item in _mappings(report.get("sources"))}
    with st.expander(t("{title} · 원문·출처 확인", "{title} · original wording and sources", title=title), expanded=False):
        for index, item in enumerate(items, 1):
            st.markdown("**" + t("근거 {number}", "Evidence {number}", number=index) + "**")
            text = display_text(item.get("text"))
            if text:
                st.write(text)
            if item.get("quote_language") == "authored_curated_bilingual_paraphrase":
                st.caption(t("사전 작성 공개 라벨 참고 요약 · 출처의 직접 인용이나 자동 번역 아님",
                    "Authored public-label reference summary · not a direct quotation or automatic translation"))
            quote = plain(item.get("quote"))
            if quote:
                st.caption(t("보존된 기록의 원문 · 자동 번역하지 않음", "Retained record wording · without automatic translation"))
                # st.text avoids interpreting source Markdown or HTML as UI.
                st.text(quote)
            for qualification in _lines(item.get("qualifications")) + _lines(item.get("limitations")):
                st.write(qualification)
            conditions = item.get("conditions")
            if isinstance(conditions, Mapping) and conditions:
                st.write(t("이 기록의 제품·시험·노출 범위", "Product, assay and exposure scope for this record"))
                payload = _json(conditions)
                if payload:
                    st.code(payload, language="json")
            identifiers = item.get("source_ids")
            identifiers = [plain(value) for value in identifiers if plain(value)] if isinstance(identifiers, list) else []
            st.write(t("출처 ID: ", "Source IDs: ") + (", ".join(identifiers) or t("미기록", "Not recorded")))
            pointer = plain(item.get("original_ref"))
            if pointer:
                st.write(t("원자료 위치: ", "Original-data pointer: ") + pointer)
            for identifier in identifiers:
                source = sources.get(identifier, {})
                url = _safe_url(source.get("url")) or _safe_url(source.get("source_url"))
                if url:
                    st.link_button(t("출처 열기 · {id}", "Open source · {id}", id=identifier), url,
                        icon=":material/open_in_new:")
            references = item.get("underlying_references")
            references = [references] if isinstance(references, Mapping) else _mappings(references)
            for reference in references:
                url = _safe_url(reference.get("url")) or _safe_url(reference.get("URL"))
                label = (plain(reference.get("title")) or plain(reference.get("Name"))
                    or plain(reference.get("source_name")) or plain(reference.get("SourceName")))
                if url:
                    st.link_button(t("기록에 연결된 원출처 · ", "Record-linked underlying source · ") + (label or url), url,
                        icon=":material/open_in_new:")
            payload = _json(item)
            if payload:
                st.code(payload, language="json")


def _story_section(section: Mapping[str, Any], report: Mapping[str, Any], *, kind: str, title: str) -> None:
    items = _mappings(section.get("items"))
    text = display_text(section.get("text")) or t("이 물질에 직접 연결된 자료가 적재되지 않았습니다.",
        "No records directly linked to this substance are loaded.")
    # Individual assays keep their complete conditions together below. Picking
    # one result as a preview would give it prominence over the other outcomes.
    previews = [] if kind == "genotoxicity" else [item for item in items if plain(item.get("quote"))
        or item.get("quote_language") == "authored_curated_bilingual_paraphrase"][:2]
    st.html(story_card_html(display_text(section.get("title")) or title, text, section=kind,
        status=plain(section.get("status")) or "not_loaded", excerpts=previews,
        item_count=len(items)))
    _story_evidence(section, report, title=title)


def _render_story(substance: Mapping[str, Any], report: Mapping[str, Any]) -> None:
    narrative = substance.get("narrative")
    narrative = narrative if isinstance(narrative, Mapping) else {}
    lead = display_text(narrative.get("lead")) or t("이 성분은 현재 연결된 자료만으로 치료 용도·이상반응을 설명할 수 없습니다. 아래에서 자료가 있는 범위를 확인하세요.",
        "This ingredient has no loaded narrative of therapeutic uses or adverse effects. Review the available evidence scope below.")
    st.html(story_lead_html(lead, target_id=plain(substance.get("target_id")) or plain(substance.get("id"))))
    sections = narrative.get("sections")
    sections = sections if isinstance(sections, Mapping) else {}
    titles = {"uses": t("치료 용도·적응증", "Therapeutic uses and indications"),
        "adverse_effects": t("이상반응·부작용", "Adverse effects"),
        "synthesis": t("합성·생성 관련 특이사항", "Synthesis and formation notes"),
        "genotoxicity": t("유전독성 관련 특이사항", "Genotoxicity notes")}
    for pair in (("uses", "adverse_effects"), ("synthesis", "genotoxicity")):
        for column, kind in zip(st.columns(2), pair):
            with column:
                section = sections.get(kind)
                _story_section(section if isinstance(section, Mapping) else {}, report, kind=kind, title=titles[kind])


def _render_substances(report: Mapping[str, Any], *, context_id: str, state: dict[str, Any]) -> None:
    substances = _mappings(report.get("substances"))
    by_id = {plain(item.get("target_id")) or plain(item.get("id")): item for item in substances}
    by_id.pop("", None)
    if not by_id:
        st.info(t("연결된 물질 요약이 없습니다. 다시 분석하거나 원자료 범위를 확인하세요.", "No substance digest is linked. Reassess or review the original-data scope."))
        return
    key = "nora_digest_substance_" + context_id[:20]
    if key not in st.session_state and state.get("selected_substance") in by_id:
        st.session_state[key] = state["selected_substance"]
    labels = {identifier: _label_name(item) or identifier for identifier, item in by_id.items()}
    locale_key = "nora_digest_substance_locale_" + context_id[:20]
    if st.session_state.get(locale_key) != language() and key in st.session_state:
        st.session_state[key] = st.session_state[key]
    st.session_state[locale_key] = language()
    selected = st.selectbox(t("물질별 근거 선택", "Select a substance view"), list(by_id),
        format_func=lambda identifier: labels[identifier], key=key)
    state["selected_substance"] = selected
    for substance in [by_id[selected]]:
        with st.container(border=True):
            identity = _substance_scope_label(substance.get("identity_status"), identity=True)
            origin = _substance_scope_label(substance.get("origin_kind"))
            st.write(origin + " · " + identity)
            if substance.get("origin_kind") == "reaction_prediction":
                st.info(t("선택한 항목은 반응 규칙의 예측 구조입니다. 실제 생성·검출은 미확인이며 부모 성분의 치료 용도·부작용·용량을 이 구조에 적용하지 않습니다.",
                    "The selected item is a reaction-rule predicted graph. Formation and detection are unconfirmed; the parent's therapeutic uses, adverse effects and dose do not apply to this graph."))
            elif (plain(substance.get("target_id")) or plain(substance.get("id"))) != "parent":
                st.caption(t("선택한 관련 물질 자체의 기록 범위입니다. 부모 성분의 용도·용량을 상속하지 않습니다.",
                    "These records concern the selected related substance itself. The parent's uses and dose are not inherited."))
            _render_story(substance, report)
            with st.expander(t("이 물질의 구조·시험·외부 기록 상세", "Supporting structure, assay and external records for this substance"), expanded=False):
                points = substance.get("summary_points", substance.get("facts", []))
                _facts(points, studies=substance.get("studies"), shared_rule_limits=_shared_rule_limits(report))
                if _mappings(substance.get("external_facts")):
                    st.markdown("**" + t("외부 제공자 기록 · 계산값·요약", "External provider records · calculations and annotations") + "**")
                    st.write(t("PubChem이 제공한 계산값·주석입니다. 측정 시험 결과나 원출처의 독립 검증으로 바꾸어 해석하지 않습니다.",
                               "These are PubChem-provided calculations or annotations, not measured assay outcomes or independent verification of the original sources."))
                    _facts(substance.get("external_facts"), compact_provider_limits=True)
                for gap in _lines(substance.get("gaps")):
                    st.write(gap)
            with st.expander(t("연결한 원본·시험 조건", "Linked originals and assay conditions"), expanded=False):
                payload = _json(substance)
                if payload:
                    st.code(payload, language="json")


def _render_model_reviews(report: Mapping[str, Any]) -> None:
    reviews = _mappings(report.get("model_reviews"))
    if not reviews:
        return
    with st.expander(t("계산모델·시험자료 구분", "Computational models and assay evidence"), expanded=False):
        st.caption(t("저장된 모델 보고를 별도 방법으로 보여줍니다. 이 요약은 Java·모델 실행·외부 조회를 새로 수행하지 않으며, 모델 보고를 실험 결과나 시험 건수에 포함하지 않습니다.",
                     "Saved model reports are shown as a separate method. This digest does not execute Java/models or perform new lookups, and model reports are not counted as experimental studies."))
        for review in reviews:
            if review.get("verification_status") != "bound_report":
                st.warning(t("입력·버전·엔진 패킷 연결 미확인 · 모델 보고 해석 보류", "Input/version/engine-packet linkage unconfirmed · model interpretation withheld"))
                continue
            point = review.get("display_point")
            if isinstance(point, Mapping):
                _facts([point])
            for label, value in ((t("모델·버전(원문)", "Model/version (recorded)"),
                                  plain(review.get("model_id")) + " " + plain(review.get("model_version"))),
                                 (t("종말점(원문)", "Endpoint (recorded)"), plain(review.get("endpoint"))),
                                 (t("방법 유형(원문)", "Method kind (recorded)"), plain(review.get("method_kind")))):
                if value.strip():
                    st.caption(label + ": " + value)
            names = {"positive": t("모델 예측상 양성", "Model-predicted positive"),
                     "negative": t("모델 예측상 음성", "Model-predicted negative"),
                     "equivocal": t("모델 예측상 불명확", "Model-predicted equivocal")}
            recorded = plain(review.get("reported_prediction"))
            if recorded:
                st.caption(t("엔진 보고값(원문) · 실험 결과 아님: ", "Engine-reported value (recorded) · not an experimental result: ") + recorded)
            prediction = names.get(plain(review.get("usable_prediction")))
            st.write(prediction or t("적용범위·모델 신호 확인 미완료 · 예측 해석 보류", "Domain/model signal unconfirmed · prediction interpretation withheld"))
            applicability = review.get("applicability")
            applicability = applicability if isinstance(applicability, Mapping) else {}
            adi = applicability.get("adi")
            if type(adi) in (int, float) and 0 <= adi <= 1:
                st.metric(t("모델 보고 ADI · 0–1 지수", "Model-reported ADI · 0–1 index"), f"{adi:.3f}")
            st.caption(t("ADI는 모델 개발자의 적용범위 지원 지수이며 독성 확률·안전성 백분율이 아닙니다. 모델 예측으로 전체 유전독성·ICH M7 분류·허용섭취량을 확정하지 않습니다.",
                         "ADI is the developer's applicability-support index, not a toxicity probability or safety percentage. Model predictions do not establish overall genotoxicity, an ICH M7 class or acceptable intake."))
            verified = review.get("verified_snapshot")
            if isinstance(verified, Mapping):
                for limitation in _lines(verified.get("limitations")):
                    st.caption(t("모델 한계(원문): ", "Model limitation (recorded): ") + limitation)
            if review.get("stored_summary_recomputed"):
                st.info(t("저장된 요약 필드 대신 현재 어댑터로 재검증한 엔진 원본 보고를 사용했습니다. 저장 원본은 보존합니다.", "The saved engine packet was replayed through the current adapter instead of trusting stored summary fields. Originals are retained."))


def _render_method(report: Mapping[str, Any]) -> None:
    with st.expander(t("요약 방법·범위·한계", "Digest method, scope and limitations"), expanded=False):
        st.write(t("불러온 구조·시험·출처 기록을 정해진 필드로 압축한 자동 구조화·추출 요약입니다. 생성형 LLM이나 학습된 독성 모델을 실행한 결과가 아닙니다.",
                   "This is an automatic structured/extractive digest of loaded graph, study and source records. It is not output from a generative LLM or a trained toxicology model."))
        st.write(t("예측·후보·미검증 기록과 실제 시험별 보고를 구분하며, 양성·음성을 투표하거나 독성·안전성·규제 결론을 생성하지 않습니다.",
                   "Predictions, candidates and unverified records remain separate from individual reported assays. Outcomes are not voted together and no toxicity, safety or regulatory conclusion is generated."))
        if report.get("model_reviews"):
            st.write(t("계산모델 보고가 포함돼도 압축 요약 자체는 학습 독성 모델을 실행하지 않습니다. 모델 보고는 별도 출처로 유지하고 실제 시험·조건별 자료에 승계하지 않습니다.",
                       "Even when saved model reports are included, the digest itself does not execute a trained toxicology model. Model output remains a separate source and is not inherited as assay/condition-specific evidence."))
        for limitation in _lines(report.get("limitations")):
            st.write(limitation)
        inherited_limits = _shared_rule_limits(report)
        if inherited_limits:
            st.markdown("**" + t("규칙 화면에서 이어받은 공통 한계 · 원문", "Inherited rule-screen limits · original wording") + "**")
            for limitation in inherited_limits:
                st.write(limitation)
        payload = _json({"method": report.get("method"), "compression": report.get("compression")})
        if payload:
            st.code(payload, language="json")
    with st.expander(t("전체 원자료 스냅샷 · 원문 보존", "Complete original snapshot · wording preserved"), expanded=False):
        payload = _json(report.get("originals"))
        if payload:
            st.code(payload, language="json")


def _show_dialog(name: Any, assessment: Any, inventory: Any, *, structure_profile: Any,
                 context_label: Any, app_context: Any, context_id: str) -> None:
    def dismiss() -> None:
        if st.session_state.get(_OPEN_KEY) == context_id:
            st.session_state[_OPEN_KEY] = None

    @st.dialog(t("NORA · 근거 압축 보기", "NORA · evidence digest"), width="large", on_dismiss=dismiss)
    def window() -> None:
        if st.session_state.get(_ACTIVE_KEY) != context_id:
            st.warning(t("입력 범위가 바뀌었습니다. 현재 분석을 다시 실행한 후 NORA 창을 여세요.", "The input scope changed. Rerun the current analysis before reopening NORA."))
            return
        state = _workspace(context_id)
        targets = _targets(name, assessment, inventory)
        motion_key = "nora_digest_window_motion_" + context_id[:20]
        if motion_key not in st.session_state and type(state.get("window_motion")) is bool:
            st.session_state[motion_key] = state["window_motion"]
        local_motion = st.toggle(t("NORA 창 강조 효과", "NORA window accent motion"), value=True,
            key="nora_digest_window_motion_" + context_id[:20], disabled=not motion_enabled(),
            help=t("장식 효과는 최대 14초 후 멈춥니다. 본문은 처음부터 고정되어 보이며 움직임 줄이기 설정을 우선합니다.",
                   "Decoration settles within 14 seconds. Text is visible and stationary from the first frame. Reduced-motion preferences take priority."))
        state["window_motion"] = local_motion
        st.html(stage_html(name, motion=motion_enabled() and local_motion, context_label=context_label))
        # Populate this earlier container only after processing an explicitly
        # requested lookup, so the selected story precedes technical controls.
        story_slot = st.container()
        _source_controls(context_id, targets, state)
        reviews, rejected = _accepted_reviews(state, targets)
        for target_name in rejected:
            st.warning(t("대상·구조 연결을 확인하지 못한 세션 기록은 제외했습니다: {name}", "A session record with unconfirmed target/graph binding was excluded: {name}", name=target_name))
        for review in reviews:
            target = review.get("target")
            target = target if isinstance(target, Mapping) else {}
            label = _label_name(target) or plain(target.get("target_id"))
            status = plain(review.get("status"))
            line = label + " · " + _status(status)
            if status in {"lookup_error", "binding_failed", "ambiguous_identity", "target_unavailable"}:
                st.error(line)
            elif status == "partial":
                st.warning(line)
            elif status == "not_found":
                st.info(line)
            date = plain(review.get("fetched_at_utc"))
            if date:
                st.write(t("세션에 저장된 조회 스냅샷 · {name}: {date} · 다시 열어도 자동 갱신하지 않습니다.",
                           "Session-cached retrieval snapshot · {name}: {date} · reopening does not refresh it automatically.", name=label, date=date))
            if review.get("source_issues"):
                with st.expander(t("이 조회의 오류·제한 기록", "Issues and limitations of this lookup"), expanded=False):
                    for issue in _lines(review.get("source_issues")):
                        st.write(issue)
        for error in state["ui_errors"].values():
            st.error(t("외부 조회 오류 · {target}: {error}", "External lookup error · {target}: {error}", target=plain(error.get("target_id")), error=plain(error.get("error"))))
        try:
            report = build_nora_digest(name, assessment, inventory, structure_profile=structure_profile,
                context_label=context_label, source_reviews=reviews)
        except Exception as exc:
            st.error(t("NORA 요약을 구성하지 못했습니다: {error}", "The NORA digest could not be built: {error}", error=str(exc)))
            st.session_state.pop(_EXPORT_KEY, None)
            return
        with story_slot:
            _render_substances(report, context_id=context_id, state=state)
        _render_model_reviews(report)
        with st.expander(t("자료 범위·건수 · 요약 보조 정보", "Record scope and counts · supporting details"), expanded=False):
            _facts(report.get("summary_points"), shared_rule_limits=_shared_rule_limits(report))
            compression = report.get("compression")
            if isinstance(compression, Mapping) and any(type(compression.get(field)) is int and compression[field] > 0
                    for field in ("substances_omitted", "study_summaries_omitted", "external_fact_summaries_omitted", "text_fields_truncated")):
                st.write(t("표시 길이·건수를 줄인 항목이 있습니다. 전체 기록·조건은 원자료 스냅샷과 JSON에 보존합니다.",
                           "Some displayed text or record counts are capped. Complete records and conditions are retained in the original snapshot and JSON."))
        with st.expander(t("출처 원장 · 불러온 기록과 탐색 경로", "Source ledger · loaded records and discovery routes"), expanded=False):
            _render_ledger(report)
        with st.expander(t("남은 확인 · 자료·연결의 공백", "Review queue · evidence and linkage gaps"), expanded=False):
            _facts(report.get("review_queue"))
        _render_method(report)
        export = {"schema": _EXPORT_SCHEMA, "app_context": deepcopy(app_context), "scope_fingerprint": context_id,
            "digest": deepcopy(report), "source_reviews": deepcopy(reviews),
            "lookup_attempts": deepcopy(state["attempts"]), "ui_errors": deepcopy(state["ui_errors"])}
        encoded = _json(export)
        if encoded:
            st.session_state[_EXPORT_KEY] = deepcopy(export)
            st.download_button(t("NORA 요약·출처 JSON", "NORA digest and sources JSON"), encoded,
                file_name="nora-evidence-digest.json", mime="application/json", key="nora_digest_download_" + context_id[:20],
                icon=":material/download:")
        if st.button(t("창 닫기", "Close window"), key="nora_digest_close_" + context_id[:20]):
            st.session_state[_OPEN_KEY] = None
            st.rerun()
    window()


def render_nora_digest(compound_name: Any, assessment: Any, inventory: Any, *,
                       structure_profile: Any = None, context_label: Any = None,
                       context: dict[str, Any] | None = None, is_current: bool = False) -> None:
    """Render a local digest launcher, never querying a provider automatically."""
    if is_current is not True:
        _clear_active()
        st.html(launcher_html(compound_name, summary=t("이전 분석 스냅샷 · 현재 입력으로 다시 분석한 후 요약을 여세요.", "Earlier analysis snapshot · rerun the current inputs before opening the digest.")))
        st.button(t("NORA 요약 열기", "Open NORA digest"), disabled=True, key="nora_digest_open_stale")
        return
    try:
        local = build_nora_digest(compound_name, assessment, inventory, structure_profile=structure_profile, context_label=context_label)
        fingerprint = plain(local.get("input_context_fingerprint"))
        context_id = _fingerprint({"app_context": context, "input_context_fingerprint": fingerprint}) if fingerprint else None
    except Exception as exc:
        _clear_active()
        st.warning(t("NORA 자료 범위를 확인하지 못했습니다: {error}", "The NORA input scope could not be confirmed: {error}", error=str(exc)))
        return
    if context_id is None:
        _clear_active()
        st.warning(t("NORA 입력 연결이 JSON 형식으로 확인되지 않았습니다. 외부 조회를 실행하지 않습니다.", "The NORA input linkage could not be verified as JSON. No external lookup will run."))
        return
    previous = st.session_state.get(_ACTIVE_KEY)
    if previous != context_id:
        _clear_active()
    st.session_state[_ACTIVE_KEY] = context_id
    _workspace(context_id)
    st.html(launcher_html(compound_name, summary=t("불러온 자료의 요약·물질별 근거·남은 확인을 한 창에서 봅니다. 외부 조회는 선택 사항입니다.",
        "Review loaded-record summaries, substance evidence and remaining gaps in one window. External lookup is optional.")))
    if st.button(t("NORA 요약 열기", "Open NORA digest"), key="nora_digest_open_" + context_id[:20], icon=":material/auto_stories:"):
        st.session_state[_OPEN_KEY] = context_id
    if st.session_state.get(_OPEN_KEY) == context_id:
        _show_dialog(deepcopy(compound_name), deepcopy(assessment), deepcopy(inventory), structure_profile=deepcopy(structure_profile),
            context_label=deepcopy(context_label), app_context=deepcopy(context), context_id=context_id)
