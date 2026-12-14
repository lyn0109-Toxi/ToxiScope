"""Local, source-linked NTR review; legacy assessment stays optional and separate."""
from presentation.i18n import selectbox as localized_selectbox
import hashlib
import json
from typing import Any

import pandas as pd
import streamlit as st

from nora.evidence import extract_document
from nora.assertions import (
    extract_assertions_from_documents,
    assertion_table_rows,
    assertions_from_table_rows,
    REVIEW_STATUS_OPTIONS,
)
from nora.evidence_review import build_project_review
from presentation.ntr_visuals import render_ntr_charts
from presentation.i18n import t
from presentation.ntr_translations import source_kind_label, evidence_kind_label, option_formatter
from ntr_bridge import (
    empty_input,
    context_key,
    context_snapshot,
    reviewed_assessment,
    parse_review_input,
    build_review_export,
)


_SCOPE_KEYS = ("subject", "endpoint", "system", "exposure", "timepoint", "study_id")
_EVIDENCE_KINDS = ("unspecified", "observation", "prediction", "context")


def _workspace_key(project_id, name):
    return hashlib.sha256(json.dumps([project_id, name], ensure_ascii=False).encode()).hexdigest()


def _save_workspace(workspace_key):
    st.session_state.ntr_workspaces[workspace_key] = {
        "docs": st.session_state.ntr_docs,
        "assertions": st.session_state.ntr_assertions,
        "generation": st.session_state.ntr_generation,
        "manual_raw": st.session_state.get("ntr_manual_raw"),
        "evaluation": st.session_state.get("ntr_evaluation_state"),
    }


def _preserve_unbound_legacy(state, previous_context_key):
    """Retain legacy evidence without attaching it to an unproven project."""
    snapshot = {
        "previous_context_key": previous_context_key,
        "documents": [document.to_dict() for document in state.get("docs", [])],
        "assertions": [assertion.to_dict() for assertion in state.get("assertions", [])],
        "raw_manual_input": state.get("manual_raw"),
        "legacy_evaluation": state.get("evaluation"),
    }
    quarantine = st.session_state.setdefault("ntr_unbound_legacy_workspace", {
        "schema": "toxiscope-ntr-unbound-legacy.v1",
        "status": "Unbound legacy evidence; project assignment requires review",
        "workspaces": [],
        "limitations": ["The previous context could not be matched to the active project and compound. "
                        "These sources were retained without assigning them to the active project or applying their assertions."],
    })
    quarantine["workspaces"].append(snapshot)


def _activate_workspace(project_id, name, package):
    """Keep evidence per project/compound, independently of SAR package changes."""
    key = _workspace_key(project_id, name)
    workspaces = st.session_state.setdefault("ntr_workspaces", {})
    previous = st.session_state.get("ntr_active_workspace")
    if previous != key:
        if previous is not None:
            _save_workspace(previous)
        legacy_state = None
        if previous is None:
            candidate = {
                "docs": st.session_state.get("ntr_docs", []),
                "assertions": st.session_state.get("ntr_assertions", []),
                "generation": st.session_state.get("ntr_generation", 0) + 1,
                "manual_raw": st.session_state.get("ntr_manual_raw"),
                "evaluation": st.session_state.get("ntr_evaluation_state"),
            }
            if any(candidate.get(field) for field in ("docs", "assertions", "manual_raw", "evaluation")):
                previous_context_key = st.session_state.get("ntr_context_key")
                if previous_context_key == context_key(project_id, name, package) and key not in workspaces:
                    legacy_state = candidate
                else:
                    _preserve_unbound_legacy(candidate, previous_context_key)
        state = workspaces.get(key)
        if state is None:
            state = legacy_state or {
                "docs": [],
                "assertions": [],
                "generation": st.session_state.get("ntr_generation", 0) + 1,
            }
        st.session_state.ntr_docs = state.get("docs", [])
        st.session_state.ntr_assertions = state.get("assertions", [])
        st.session_state.ntr_generation = state.get("generation", 1)
        st.session_state.ntr_manual_raw = state.get("manual_raw")
        st.session_state.ntr_evaluation_state = state.get("evaluation")
        st.session_state.ntr_active_workspace = key
    return key


def _fingerprint(raw, assertions, documents, structural_context):
    snapshot = {
        "manual_input": raw,
        "assertions": [a.to_dict() for a in assertions],
        "documents": [d.to_dict() for d in documents],
        "structural_context": structural_context,
    }
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, default=str).encode()).hexdigest()


def _table_rows(rows):
    return [
        {key: json.dumps(value, ensure_ascii=False, default=str) if isinstance(value, (list, dict)) else value
         for key, value in row.items()}
        for row in rows
    ]


def _render_project_review(report, project_id, name, manual_input, assertions, docs, package, key_prefix):
    context = manual_input.get("context_of_use", {}) if isinstance(manual_input, dict) else {}
    endpoint = context.get("target_endpoint") if isinstance(context, dict) else None
    endpoint = endpoint if isinstance(endpoint, str) and endpoint.strip() else t("미지정", "Unspecified")
    st.caption(t("{project} / {compound} · 요청 범위: {endpoint}", "{project} / {compound} · Requested scope: {endpoint}",
        project=project_id or t("프로젝트 미지정", "Project unspecified"), compound=name or t("물질 미지정", "Compound unspecified"), endpoint=endpoint))
    summary = report.get("summary", {})
    with st.container(horizontal=True, wrap=True, gap="small"):
        st.metric(t("자료", "Documents"), len(docs), width=170, border=True,
                  help=t("업로드 문서 수. 독립 연구 수가 아닙니다.", "Uploaded documents, not independent studies."))
        st.metric(t("주장", "Assertions"), len(assertions), width=170, border=True,
                  help=t("제안·승인·수정·거절 상태를 모두 포함합니다.", "Includes proposed, approved, edited and rejected assertions."))
        st.metric(t("검토된 주장", "Reviewed"), sum(a.review_status in {"승인", "수정"} for a in assertions),
                  width=170, border=True, help=t("사용자가 승인·수정한 주장 수. 과학적 검증을 뜻하지 않습니다.", "User-approved or edited assertions; not scientific validation."))
        st.metric(t("값 차이 후보", "Value differences"), summary.get("possible_conflicts", 0), width=170, border=True,
                  help=t("동일 필드에서 비교 대상으로 남은 서로 다른 단일 값의 후보 수. 전체 검토 항목 수나 확정된 과학적 충돌 수가 아닙니다.", "Different scalar values retained for comparison within the same field; not the total review-item count or confirmed scientific conflicts."))
        st.metric(t("미확인 필드", "Unconfirmed"), summary.get("coverage_gaps", 0), width=170, border=True,
                  help=t("현재 추출·검토 자료의 연결이 확인되지 않은 필드 수.", "Fields without a confirmed link to the current extracted/reviewed evidence."))
    render_ntr_charts(report, assertions, docs, key_prefix=key_prefix)

    findings = report.get("findings", [])
    if findings:
        finding_map = {finding["finding_id"]: finding for finding in findings}
        revision = hashlib.sha256(json.dumps(list(finding_map), sort_keys=True).encode()).hexdigest()[:12]
        kind_labels = {"possible_conflict": t("값 차이 후보", "Possible value difference"), "source_issue": t("출처 확인", "Source check"),
            "scope_review": t("범위 확인", "Scope check"), "scope_difference": t("범위 차이", "Scope difference"),
            "project_scope_mismatch": t("프로젝트 범위", "Project scope"), "coverage_gap": t("필드 근거", "Field evidence"),
            "extraction_limit": t("추출 한계", "Extraction limit"), "out_of_scope": t("지원 범위 밖", "Outside supported scope"),
            "input_issue": t("입력 확인", "Input check"), "possible_value_difference": t("목록 차이", "List difference")}
        finding_labels = {item: f"{kind_labels.get(finding.get('kind'), t('검토 항목', 'Review item'))} · {finding.get('field_path') or t('문서', 'Document')}"
                          for item, finding in finding_map.items()}
        selected = localized_selectbox(t("상세 검토 항목", "Review item details"), list(finding_map),
            format_func=finding_labels.__getitem__,
            key="ntr_finding:" + key_prefix + ":" + revision)
        finding = finding_map[selected]
        with st.expander(t("선택 항목 · 근거와 범위", "Selected item · evidence and scope"), expanded=False):
            st.write(finding.get("detail", ""))
            st.caption(finding.get("uncertainty", "Expert review required."))
            st.json({"finding_id": finding.get("finding_id"), "scope": finding.get("scope", {}),
                     "provenance": finding.get("provenance", []),
                     "review_state": finding.get("review_state", "needs_expert_review")}, expanded=False)
    with st.expander(t("근거·방법·한계", "Evidence, methods and limitations"), expanded=False):
        st.caption(t("전문가 검토 필요 · 자동 추출의 빈칸은 음성 결과가 아닙니다.", "Expert review required · empty extraction is not a negative finding."))
        st.caption(t("Endpoint는 요청된 검토 범위이며 관찰된 독성 결과가 아닙니다. 수동 입력과 템플릿 필드는 출처가 연결된 관찰로 집계하지 않습니다.",
                    "The endpoint is the requested review scope, not an observed toxicity finding. Manual input values and template fields do not count as source-linked observations."))
        st.caption(t("연구용 시제품: 결정론적 근거 검토이며 독성 예측이나 규제 수용 판정이 아닙니다. 관찰·예측·참고 맥락·미검토 주장을 구분합니다. 추출 실패·빈 결과는 독성이나 근거의 부재를 확정하지 않습니다.",
                   "Research prototype: deterministic evidence review, not toxicity prediction or regulatory acceptance. "
                   "Observation, prediction, reference context and unreviewed assertions remain distinct. "
                   "Empty or failed extraction does not establish absence of toxicity or evidence."))
        st.json(report.get("scope", {}), expanded=False)
        if report.get("coverage"):
            st.dataframe(pd.DataFrame(_table_rows(report["coverage"])), hide_index=True, width="stretch",
                         column_config={"field_path": t("평가 필드 경로", "Field path"), "review_state": t("검토 상태", "Review state"),
                                        "assertion_ids": t("주장 ID", "Assertion IDs"), "source_locations": t("출처 위치", "Source locations"),
                                        "detail": t("상세", "Details")},
                         alt=t("주장 ID와 출처 위치를 포함한 입력 필드 검토 범위", "Intake field coverage with assertion identifiers and source locations"))
        if findings:
            st.dataframe(pd.DataFrame(_table_rows([
                {key: finding.get(key, "") for key in
                 ("kind", "field_path", "title", "detail", "uncertainty", "review_state")}
                for finding in findings
            ])), hide_index=True, width="stretch",
                column_config={"kind": t("항목 유형", "Finding kind"), "field_path": t("평가 필드 경로", "Field path"),
                    "title": t("제목", "Title"), "detail": t("상세", "Details"), "uncertainty": t("불확실성", "Uncertainty"),
                    "review_state": t("검토 상태", "Review state")},
                alt=t("전문가 검토가 필요한 출처 연결 항목 전체", "All source-linked findings requiring expert review"))
        for limitation in report.get("limitations", []):
            st.caption(limitation)
        st.caption(t("ToxiScope 결과는 고객 관찰과 별도로 유지하며 NAM/AI 결과를 채우지 않습니다.", "ToxiScope results stay separate from customer observations. They do not populate NAM/AI outcomes."))
        st.json(context_snapshot(project_id, name, package), expanded=False)
        st.json(report, expanded=False)


def render_ntr_panel(project_id, name, package):
    from presentation.result_guide import render_result_guide

    st.subheader(t("NTR · 프로젝트 근거 검토", "NTR · project evidence review"))
    st.caption(t("검토 지원 · 독성/규제 판정 아님", "Review support · no toxicity or regulatory determination"))
    render_result_guide("evidence")
    download_slot = st.empty()
    key = _activate_workspace(project_id, name, package)
    st.session_state.ntr_context_key = context_key(project_id, name, package)
    quarantine = st.session_state.get("ntr_unbound_legacy_workspace")
    if quarantine:
        st.warning(t("기존 근거를 현재 프로젝트·물질에 연결하지 못했습니다. 활성 검토와 별도로 다운로드할 수 있도록 보존했습니다. 재사용 전에 프로젝트 배정을 확인하세요.",
                   "Legacy evidence could not be matched to this project and compound. It remains separate from the active review and is preserved for download; verify its project assignment before reuse."))
        with st.expander(t("미배정 기존 근거와 출처", "Unbound legacy evidence and provenance")):
            st.json(quarantine, expanded=False)
            st.download_button(t("미배정 기존 근거·출처 다운로드", "Download unbound legacy evidence + provenance"),
                json.dumps(quarantine, ensure_ascii=False, indent=2, default=str),
                "toxiscope-ntr-unbound-legacy.json", "application/json", key="ntr_unbound_download")
    overview_slot = st.container()
    prefix = key + ":" + str(st.session_state.ntr_generation)
    docs = st.session_state.ntr_docs
    assertions = st.session_state.ntr_assertions
    with st.expander(t("자료 추가·출처 분류", "Add documents and classify sources"), expanded=False):
        st.caption(t("허용된 자료만 업로드하세요. 서버 내 처리 · 세션 내 보관 · 닫기 전 다운로드 · OCR 없음 · 추출 실패는 근거 부재가 아닙니다.", "Upload authorized documents only. Server-side processing · session storage · download before closing · no OCR · extraction failure does not establish missing evidence."))
        source_options = ["unclassified", "customer_evidence", "external_reference"]
        source_labels = option_formatter(source_options, source_kind_label)
        source_kind = localized_selectbox(t("출처 유형", "Source type"), source_options, format_func=source_labels, key="ntr_source:" + prefix)
        uploads = st.file_uploader(t("PDF, DOCX, CSV, XLSX, JSON 또는 TXT", "PDF, DOCX, CSV, XLSX, JSON or TXT"), accept_multiple_files=True,
            type=["pdf", "docx", "csv", "xlsx", "json", "txt"], key="ntr_upload:" + prefix)
        if st.button(t("서버 내 추출", "Extract locally"), key="ntr_extract:" + prefix):
            for upload in uploads or []:
                if upload.size > 10 * 1024 * 1024:
                    st.error(t("최대 문서 크기: 10 MB.", "Maximum document size: 10 MB."))
                    continue
                document = extract_document(upload.getvalue(), upload.name, upload.type)
                document.source_kind = source_kind
                if any(d.sha256 == document.sha256 for d in docs):
                    st.info(t("중복 파일 제외: {name}", "Duplicate file skipped: {name}", name=document.name))
                    continue
                docs.append(document)
                assertions.extend(extract_assertions_from_documents([document]))
            _save_workspace(key)
            st.rerun()
        for document in docs:
            document.source_kind = localized_selectbox(document.name + t(" · 출처 분류", " · source classification"), source_options,
                index=source_options.index(document.source_kind) if document.source_kind in source_options else 0,
                format_func=source_labels,
                key="kind:" + document.document_id)
            for warning in document.warnings:
                st.warning(warning)
            with st.expander(document.name + t(" · 출처", " · provenance")):
                st.json(document.to_dict(), expanded=False)
        if st.button(t("NTR 작업 공간 비우기", "Clear NTR workspace"), key="ntr_clear"):
            st.session_state.ntr_docs = []
            st.session_state.ntr_assertions = []
            st.session_state.ntr_generation += 1
            st.session_state.ntr_manual_raw = None
            st.session_state.ntr_evaluation_state = None
            _save_workspace(key)
            st.rerun()
    with st.expander(t("주장 검토 · 값/유형/범위", "Review assertions · value/kind/scope"), expanded=False):
        st.caption(t("정규식 추출은 주장 후보만 제안합니다. 인용 발췌를 읽은 뒤 승인·수정하세요. 근거 유형과 범위를 직접 지정하세요. 어떤 주장도 관찰 사실로 자동 승인하지 않습니다. 값·유형·범위 변경 시 재승인이 필요합니다. 외부 참고자료와 미분류 출처는 고객 사실로 승격하지 않습니다.",
                   "Regex extraction proposes claims only. Approve/edit after reading the cited excerpt. "
                   "Choose evidence kind and scope explicitly; no claim is automatically an observation. "
                   "Changing a value, evidence kind or scope requires renewed approval. "
                   "External references and unclassified sources cannot become customer facts."))
        if assertions:
            rows = assertion_table_rows(assertions)
            # Streamlit retains editor deltas by widget key. Revision the key
            # when stored review rows change so a prior approval delta cannot
            # overwrite a semantic edit's reset to pending on the next rerun.
            editor_revision = hashlib.sha256(json.dumps(
                rows, sort_keys=True, ensure_ascii=False, default=str,
            ).encode()).hexdigest()[:16]
            editable = {"제안/수정 값", "검토 상태", "검토 메모", "Evidence kind"}
            editable.update("Scope " + field for field in _SCOPE_KEYS)
            column_config = {
                "검토 상태": st.column_config.SelectboxColumn(t("검토 상태", "Review status"), options=REVIEW_STATUS_OPTIONS, format_func=option_formatter(REVIEW_STATUS_OPTIONS)),
                "Evidence kind": st.column_config.SelectboxColumn(t("근거 유형", "Evidence kind"), options=list(_EVIDENCE_KINDS), format_func=option_formatter(_EVIDENCE_KINDS, evidence_kind_label)),
            }
            labels = {"Assertion ID": ("주장 ID", "Assertion ID"), "분류": ("분류", "Category"),
                "평가 필드": ("평가 필드", "Assessment field"), "Field Path": ("필드 경로", "Field path"),
                "제안/수정 값": ("제안/수정 값", "Proposed/edited value"), "Original extracted value": ("최초 추출 값", "Original extracted value"),
                "형식": ("형식", "Value type"), "출처 문서": ("출처 문서", "Source document"), "출처 위치": ("출처 위치", "Source location"),
                "근거 발췌": ("근거 발췌", "Source excerpt"), "Extraction heuristic (uncalibrated)": ("추출 휴리스틱 (미보정)", "Extraction heuristic (uncalibrated)"),
                "검토 메모": ("검토 메모", "Reviewer note")}
            column_config.update({column: st.column_config.Column(t(*label)) for column, label in labels.items()})
            for column in ("분류", "평가 필드"):
                options = list(dict.fromkeys(row[column] for row in rows))
                column_config[column] = st.column_config.SelectboxColumn(t(*labels[column]),
                    options=options, format_func=option_formatter(options), disabled=True)
            scope_labels = {"subject": ("대상", "Subject"), "endpoint": ("Endpoint", "Endpoint"), "system": ("시험계", "System"),
                            "exposure": ("노출", "Exposure"), "timepoint": ("시점", "Timepoint"), "study_id": ("연구 ID", "Study ID")}
            column_config.update({"Scope " + field: st.column_config.TextColumn(t("범위 · {field}", "Scope · {field}", field=t(*scope_labels[field])))
                                  for field in _SCOPE_KEYS})
            edited = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch",
                alt=t("추출된 주장·근거 유형·연구 범위 검토", "Review extracted assertions, evidence kinds and study scopes"),
                disabled=[c for c in rows[0] if c not in editable], column_config=column_config,
                key="ntr_review:" + prefix + ":" + ":".join(a.assertion_id for a in assertions) + ":" + editor_revision)
            assertions = assertions_from_table_rows(edited.to_dict("records"), assertions)
            st.session_state.ntr_assertions = assertions
        else:
            st.info(t("제안된 주장이 없습니다. 아래에 검토한 데이터를 입력할 수 있습니다. 빈 추출 결과는 음성 결과가 아닙니다.", "No proposed assertions. You may enter reviewed data below; absent extraction is not a negative finding."))
    with st.expander(t("고급 입력 · 요청 범위와 수동 JSON", "Advanced input · requested scope and manual JSON"), expanded=False):
        st.caption(t("수동 입력은 사용자가 제공한 값이며 독립적으로 검증하지 않았습니다. 기본 AI/NAM 스트림은 꺼져 있습니다. 활성 필드·출처·사용 맥락을 모두 검토하고 템플릿 값을 관찰로 해석하지 마세요.",
                   "Manual entries are user-supplied, not independently verified. Default AI/NAM streams are disabled. Review every enabled field, source and use context; do not treat template values as observations."))
        initial_raw = st.session_state.get("ntr_manual_raw")
        if initial_raw is None:
            initial_raw = json.dumps(empty_input(name).to_dict(), ensure_ascii=False, indent=2)
        raw = st.text_area(t("검토된 NTR 입력 (JSON)", "Reviewed NTR input (JSON)"), initial_raw, height=300, key="ntr_input:" + prefix)
        st.session_state.ntr_manual_raw = raw
    manual_input, input_error = None, None
    try:
        manual_input = json.loads(raw)
        if not isinstance(manual_input, dict):
            raise ValueError("Reviewed input must be a JSON object.")
    except (ValueError, TypeError) as exc:
        input_error = str(exc)
        manual_input = None
    if manual_input is not None:
        try:
            parse_review_input(manual_input, compound_name=name)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            input_error = str(exc)
    if input_error:
        st.warning(t("수동 입력을 수정해야 합니다. 출처 연결 프로젝트 검토와 내보내기는 계속 사용할 수 있습니다: {error}", "Manual input requires correction. Source-linked project review and export remain available: {error}", error=input_error))
    report = build_project_review(assertions, docs, project_id=project_id, compound_name=name,
                                  assessment_input=manual_input)
    st.session_state.ntr_project_review = report
    with overview_slot:
        _render_project_review(report, project_id, name, manual_input, assertions, docs, package, prefix)
    structural_context = context_snapshot(project_id, name, package)
    fingerprint = _fingerprint(raw, assertions, docs, structural_context)
    cached: dict[str, Any] | None = st.session_state.get("ntr_evaluation_state")
    if cached and cached.get("fingerprint") != fingerprint:
        st.session_state.ntr_evaluation_state = None
        cached = None
        st.info(t("입력·근거 검토·출처 또는 구조 맥락이 변경되어 이전 규칙 평가 결과를 지웠습니다.", "Previous legacy assessment output was cleared because the inputs, evidence review, sources or structural context changed."))
    with st.expander(t("시나리오 · 기존 규칙 평가 (미보정)", "Scenario · legacy rule assessment (uncalibrated)"), expanded=False):
        st.caption(t("기존 고정 규칙 평가는 선택 사항이며 초기 간독성만 지원합니다. 다른 Endpoint는 평가할 수 없습니다(R0). R0–R5는 미보정 근거 역할 표지이며 안전 점수가 아닙니다. 관찰·해석이라는 필드명도 규칙 엔진 출력이며 독립적으로 관찰된 사실이 아닙니다.",
                   "The original fixed-rule assessment is optional and supports early hepatotoxicity only; "
                   "other endpoints remain unevaluable (R0). R0–R5 are uncalibrated evidence-role labels, not safety scores. "
                   "Its fields labelled observations and interpretations are rule-engine output, not independently observed facts."))
        if st.button(t("근거 공백 검토", "Review evidence gaps"), key="ntr_evaluate:" + prefix, type="primary"):
            cached = {"fingerprint": fingerprint, "manual_input": manual_input,
                      "reviewed_input": None, "result": None, "evaluation_error": None}
            try:
                if input_error:
                    raise ValueError(input_error)
                if any(finding.get("kind") == "project_scope_mismatch" for finding in report.get("findings", [])):
                    raise ValueError("Candidate context review required: source or manual input identity differs from the active compound.")
                inp = parse_review_input(manual_input, compound_name=name)
                updated, result = reviewed_assessment(inp, assertions, docs)
                cached.update({"manual_input": inp.to_dict(), "reviewed_input": updated.to_dict(),
                               "result": result.to_dict()})
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                cached["evaluation_error"] = str(exc)
            st.session_state.ntr_evaluation_state = cached
        evaluation_error = cached.get("evaluation_error") if cached else None
        if evaluation_error:
            st.error(t("평가 차단: {error}", "Evaluation blocked: {error}", error=evaluation_error))
        legacy_result = cached.get("result") if cached else None
        if legacy_result:
            a, b, c = st.columns(3)
            a.metric(t("기존 근거 역할 (미보정)", "Legacy evidence role (uncalibrated)"), legacy_result.get("evidence_role_code", t("미평가", "Not evaluated")))
            b.metric(t("기존 데이터 공백 항목", "Legacy data-gap prompts"), len(legacy_result.get("data_gaps", [])))
            c.metric(t("기존 활성 근거 표지", "Legacy enabled evidence flags"), legacy_result.get("evidence_stream_count", 0))
            st.warning(t("선택적 기존 결과는 미보정 규칙 엔진 출력입니다. 관찰된 독성·안전·규제 수용을 확정하지 않습니다.", "This optional legacy result is uncalibrated rule-engine output. It does not establish observed toxicity, safety, or regulatory acceptance."))
            if legacy_result.get("data_gaps"):
                st.dataframe(pd.DataFrame(_table_rows(legacy_result["data_gaps"])), hide_index=True, width="stretch",
                             column_config={"code": t("코드", "Code"), "title": t("제목", "Title"),
                                 "description": t("설명", "Description"), "criticality": t("검토 우선도", "Review priority"),
                                 "rule_id": t("규칙 ID", "Rule ID"), "effect": t("영향", "Effect"),
                                 "recommendation": t("권고", "Recommendation")},
                             alt=t("선택적 기존 규칙 엔진의 데이터 공백 항목", "Optional legacy rule-engine data-gap prompts"))
            with st.expander(t("기존 규칙·불확실성·전체 결과", "Legacy rules, uncertainty & full result")):
                st.json(legacy_result, expanded=False)
    export = build_review_export(report, docs, assertions, project_id=project_id, compound_name=name,
        package=package, manual_input=manual_input,
        reviewed_input=cached.get("reviewed_input") if cached else None,
        result=cached.get("result") if cached else None,
        evaluation_error=cached.get("evaluation_error") if cached else input_error,
        raw_manual_input=raw)
    export["review_fingerprint"] = fingerprint
    st.session_state.ntr_review_export = export
    with download_slot:
        st.download_button(t("검토·출처 다운로드", "Download review + provenance"), json.dumps(export, ensure_ascii=False, indent=2, default=str),
                           "toxiscope-ntr-review.json", "application/json", key="ntr_download:" + prefix, width="content")
    _save_workspace(key)
