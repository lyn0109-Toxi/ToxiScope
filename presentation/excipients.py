"""Source-linked excipient browsing and project-scoped human review."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json

import pandas as pd
import streamlit as st

from core.excipients import (
    CHECKLIST,
    MAX_PDF_BYTES,
    build_review_export,
    extract_source_pdf,
    load_catalogue,
    search_excipients,
    search_pdf_pages,
    source_matches_reference,
)
from .i18n import language, selectbox as localized_selectbox, t
from .excipient_materials import render_material_profile, render_material_comparison
from .excipient_charts import render_excipient_charts
from .excipient_roles import render_role_overview
from .excipient_role_comparison import render_role_comparison


def _local(value):
    if isinstance(value, dict):
        return str(value.get(language()) or value.get("en") or value.get("ko") or "")
    return str(value or "")


def _name(record):
    return record["name_en"] if language() == "en" else record["name_ko"]


def _reference(ref):
    if ref.get("kind") == "external":
        return f"[{ref['title']}]({ref['url']})"
    parts = [t("인쇄 p. {page}", "Print p. {page}", page=ref["printed_page"]),
             t("PDF p. {page}", "PDF p. {page}", page=ref["pdf_page"])]
    if ref.get("chapter"):
        parts.append(t("장 {chapter}", "Chapter {chapter}", chapter=ref["chapter"]))
    if ref.get("table"):
        parts.append(str(ref["table"]))
    if ref.get("label"):
        parts.append(_local(ref["label"]))
    return " · ".join(parts)


def _restore(key, default):
    # Republish even a retained key. A browser can remount this widget with its
    # empty default while the server still holds the reviewed value. Explicit
    # SessionState assignment sends set_value and keeps both views consistent.
    st.session_state[key] = deepcopy(st.session_state.get(key, default))


def _save_review_widget(project_key, record_id, section, field, widget_key):
    """Persist edits before a view or selected-record change removes widgets."""
    workspace = st.session_state["_excipient_workspaces"][project_key]
    review = workspace["reviews"][record_id]
    value = st.session_state[widget_key]
    if section == "context" and review[section].get(field, "") != value:
        previous_context = deepcopy(review[section])
        previous_checks = deepcopy(review["checks"])
        review[section][field] = value
        review["checks"] = {identifier: False for identifier in CHECKLIST}
        record_prefix = widget_key.rsplit(":", 1)[0] + ":"
        for identifier in CHECKLIST:
            st.session_state[record_prefix + "check:" + identifier] = False
        # Initial context entry has no previous review marks to invalidate.
        # Once a reviewed context changes, retain that event even after rechecks.
        if any(previous_checks.values()) or review.get("context_change_notice"):
            event = {
                "code": "context_changed_checklist_cleared",
                "changed_field": field,
                "changed_at": datetime.now(timezone.utc).isoformat(),
                "previous_context": previous_context,
                "current_context": deepcopy(review[section]),
                "previous_checklist": previous_checks,
                "meaning": "Previous checklist marks were cleared when the review context changed. Current marks are subsequent user-recorded review actions.",
            }
            review["context_change_notice"] = event
            review.setdefault("context_change_history", []).append(deepcopy(event))
        return
    if section:
        review[section][field] = value
    else:
        review[field] = value


def _pdf_error(code):
    messages = {
        "empty_pdf": ("빈 파일입니다.", "The file is empty."),
        "pdf_too_large": ("최대 문서 크기는 10 MB입니다.", "The maximum document size is 10 MB."),
        "invalid_pdf": ("PDF 파일 형식을 확인하세요.", "Check that this is a PDF file."),
        "encrypted_pdf": ("암호로 보호된 PDF는 연결할 수 없습니다.", "Password-protected PDFs cannot be connected."),
        "pdf_page_limit": ("PDF 페이지 수가 처리 범위를 벗어났습니다.", "The PDF page count exceeds the processing limit."),
        "pdf_text_limit": ("추출 텍스트가 처리 한도를 초과했습니다.", "Extracted text exceeds the processing limit."),
        "pdf_parse_failed": ("PDF를 읽지 못했습니다. 원본 파일을 확인하세요.", "Unable to read the PDF. Check the original file."),
    }
    return t(*messages.get(code, messages["pdf_parse_failed"]))


def _source_panel(workspace, source, references, prefix):
    book_references = [ref for ref in references if "pdf_page" in ref]
    with st.expander(t("원문 PDF 연결·페이지 검색", "Connect source PDF and search pages")):
        st.write(source["title"])
        if references and not book_references:
            st.caption(t("선택한 부형제는 외부 물성 자료에 근거합니다. 이 도서의 페이지 출처를 연결하지 않습니다. PDF 연결·검색은 별도로 사용할 수 있습니다.",
                         "This excipient is based on external material sources. No book-page citations are assigned to it. PDF connection and search remain available separately."))
        st.caption(t("{year}년판 · 원문 파일은 앱에 포함되지 않습니다. 권한이 있는 PDF를 연결하면 서버에서 텍스트를 읽습니다. OCR은 지원하지 않습니다.",
                     "{year} edition · the original file is not bundled. Connect an authorized PDF to read its text on the app server. OCR is not supported.", year=source["year"]))
        upload = st.file_uploader(t("검토할 PDF · 최대 10 MB", "PDF to review · maximum 10 MB"),
                                  type=["pdf"], max_upload_size=MAX_PDF_BYTES // (1024 * 1024),
                                  key=prefix + "pdf_upload")
        if upload is not None:
            pending_digest = hashlib.sha256(upload.getvalue()).hexdigest()
            if workspace.get("pending_pdf_digest") != pending_digest:
                workspace["pending_pdf_digest"] = pending_digest
                workspace["source_pdf"] = None
            if st.button(t("PDF 텍스트 연결", "Connect PDF text"), key=prefix + "pdf_connect"):
                try:
                    with st.spinner(t("PDF 텍스트를 읽는 중...", "Reading PDF text...")):
                        parsed = extract_source_pdf(upload.getvalue())
                    parsed["filename"] = upload.name
                    workspace["source_pdf"] = parsed
                except ValueError as error:
                    st.error(_pdf_error(str(error)))
        parsed = workspace.get("source_pdf")
        if not parsed:
            st.caption(t("원문을 연결하지 않아도 부형제 요약과 출처 페이지를 검토할 수 있습니다.",
                         "Excipient summaries and source page references are available without connecting the original PDF."))
            return None
        parsed["matches_reference"] = source_matches_reference(parsed, source)
        st.caption(t("연결된 PDF: {name} · {count}쪽 · 현재 세션에 보관",
                     "Connected PDF: {name} · {count} pages · retained in this session",
                     name=parsed.get("filename", "PDF"), count=parsed["page_count"]))
        if parsed["matches_reference"]:
            st.success(t("기준 도서의 파일 해시와 일치합니다. 아래 원문 페이지와 요약의 출처를 대조하세요.",
                         "The file hash matches the reference book. Compare the source pages below with the summaries."))
            page_options = sorted({int(ref["pdf_page"]) for ref in book_references})
            if page_options:
                page_key = prefix + "source_page"
                if st.session_state.get(page_key) not in page_options:
                    st.session_state[page_key] = page_options[0]
                page_labels = {value: t("PDF p. {page}", "PDF p. {page}", page=value) for value in page_options}
                page = localized_selectbox(t("선택 부형제의 원문 페이지", "Source page for the selected excipient"),
                    page_options, format_func=page_labels.__getitem__, key=page_key)
                page_text = parsed["pages"][page - 1]
                if page_text.strip():
                    st.text(page_text[:18000])
                else:
                    st.info(t("이 페이지에서 텍스트를 추출하지 못했습니다. 원문 PDF의 표·이미지를 직접 확인하세요.",
                              "No text was extracted from this page. Inspect the original PDF tables and images."))
        else:
            st.warning(t("기준 도서와 다른 파일입니다. 부형제 요약의 인쇄·PDF 페이지를 이 파일에 연결하지 않습니다. 아래 검색 결과는 연결한 PDF의 페이지 번호입니다.",
                         "This is a different file. The summaries' print/PDF citations are not applied to it. Search results below use this uploaded PDF's own page numbers."))
        st.caption(t("텍스트 추출은 표의 열·행과 그림을 완전히 보존하지 않습니다. 원문 레이아웃을 함께 확인하세요.",
                     "Text extraction does not fully preserve table rows, columns or figures. Check the original layout as well."))
        query_key = prefix + "pdf_query"
        _restore(query_key, workspace.get("pdf_query", ""))
        query = st.text_input(t("연결한 PDF 전체에서 검색", "Search the connected PDF"),
                              key=query_key, max_chars=200,
                              placeholder=t("lactose, magnesium stearate, compatibility", "lactose, magnesium stearate, compatibility"))
        workspace["pdf_query"] = query
        if query.strip():
            hits = search_pdf_pages(parsed["pages"], query, limit=1000)
            st.caption(t("일치 페이지 {count}개", "{count} matching pages", count=len(hits)))
            if not hits:
                st.info(t("추출된 텍스트에서 일치하는 페이지가 없습니다. 이미지·스캔 또는 다른 표기를 확인하세요.",
                          "No matching page was found in the extracted text. Check images, scans or alternate spellings."))
            else:
                hit_pages = [hit["pdf_page"] for hit in hits]
                hit_key = prefix + "pdf_hit_page"
                if st.session_state.get(hit_key) not in hit_pages:
                    st.session_state[hit_key] = hit_pages[0]
                hit_labels = {value: t("PDF p. {page}", "PDF p. {page}", page=value) for value in hit_pages}
                hit_page = localized_selectbox(t("일치 페이지 선택", "Choose a matching page"), hit_pages,
                    format_func=hit_labels.__getitem__, key=hit_key)
                st.text(parsed["pages"][hit_page - 1][:18000])
        if st.button(t("PDF 연결 해제", "Disconnect PDF"), key=prefix + "pdf_disconnect"):
            workspace["source_pdf"] = None
            st.rerun()
        return {key: deepcopy(value) for key, value in parsed.items() if key != "pages"}


def _comparison(records, workspace, prefix):
    st.markdown(t("### 부형제 비교", "### Compare excipients"))
    by_id = {record["id"]: record for record in records}
    compare_key = prefix + "compare"
    _restore(compare_key, workspace.get("compare", []))
    if workspace.get("compare_locale") != language() and compare_key in st.session_state:
        st.session_state[compare_key] = st.session_state[compare_key]
    workspace["compare_locale"] = language()
    labels = {identifier: _name(record) for identifier, record in by_id.items()}
    chosen = st.multiselect(t("비교할 부형제 · 최대 5개", "Excipients to compare · up to five"), list(by_id),
                            format_func=labels.__getitem__, max_selections=5,
                            key=compare_key)
    workspace["compare"] = list(chosen)
    if len(chosen) < 2:
        st.caption(t("현재 1종의 참고값·환경 상태입니다. 위에서 2–5종을 선택하면 호환 조건의 수치와 환경 상태를 나란히 비교합니다.",
                     "Showing reference values and environmental states for one material. Choose 2–5 above to compare compatible values and environmental states."))
        identifier = chosen[0] if chosen else workspace.get("selected")
        if identifier in by_id:
            render_excipient_charts([by_id[identifier]], prefix + "charts:",
                                    initial_variant_indices=workspace.get("material_variants", {}))
        return
    rows = []
    for identifier in chosen:
        record = by_id[identifier]
        rows.append({
            t("부형제", "Excipient"): _name(record),
            t("기능", "Functions"): " / ".join(_local(item) for item in record["functions"]),
            t("제형 맥락", "Dosage-form context"): " / ".join(_local(item) for item in record["dosage_forms"]),
            t("등급·특성", "Grade and properties"): _local(record["grade_note"]),
            t("검토사항", "Review points"): " ".join(_local(item) for item in record["review_points"]),
            t("출처", "Sources"): " / ".join(_reference(ref) for ref in record["references"]),
        })
    selected_records = [by_id[identifier] for identifier in chosen]
    render_role_comparison(selected_records, key_prefix=prefix + "roles:")
    render_excipient_charts(selected_records, prefix + "charts:",
                            initial_variant_indices=workspace.get("material_variants", {}))
    with st.expander(t("기존 조건별 카드·상세 비교", "Condition-specific cards and detailed comparison")):
        render_material_comparison(selected_records, prefix)
    with st.expander(t("기능·제형·출처 비교표", "Function, form and source table")):
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(t("동일 기능의 부형제도 등급·제조사·공정에 따라 성능이 달라질 수 있습니다. 이 표는 대체 가능성이나 우열을 판정하지 않습니다.",
                 "Performance can differ by grade, supplier and process even for the same function. This table does not establish interchangeability or rank materials."))


def _review(record, workspace, project_id, source_info, prefix):
    st.markdown(t("### 이 부형제의 프로젝트 검토", "### Project review for this excipient"))
    st.caption(t("프로젝트 {project} · {name} · 입력 내용은 선택한 부형제에만 연결됩니다.",
                 "Project {project} · {name} · entries apply only to this selected excipient.",
                 project=project_id or t("미지정", "unspecified"), name=_name(record)))
    reviews = workspace.setdefault("reviews", {})
    review = reviews.setdefault(record["id"], {"context": {}, "checks": {}, "notes": ""})
    project_key = hashlib.sha256(project_id.encode()).hexdigest()[:16]
    record_prefix = prefix + "review:" + record["id"] + ":"
    current_fingerprint = record["material_profile_fingerprint"]
    previous_fingerprint = review.get("material_profile_fingerprint")
    if (previous_fingerprint != current_fingerprint
            and (previous_fingerprint is not None or any(review["checks"].values()))):
        event = {
            "code": "material_sources_changed_checklist_cleared",
            "changed_at": datetime.now(timezone.utc).isoformat(),
            "previous_material_profile_fingerprint": previous_fingerprint,
            "current_material_profile_fingerprint": current_fingerprint,
            "previous_checklist": deepcopy(review["checks"]),
            "meaning": "Material reference data changed or the prior reference version was unknown; previous marks were cleared. Current marks are subsequent user review actions.",
        }
        review["source_change_notice"] = event
        review.setdefault("source_change_history", []).append(deepcopy(event))
        review["checks"] = {identifier: False for identifier in CHECKLIST}
        for identifier in CHECKLIST:
            st.session_state[record_prefix + "check:" + identifier] = False
    review["material_profile_fingerprint"] = current_fingerprint
    fields = (
        ("api_name", t("함께 검토할 API", "API under review")),
        ("route", t("예정 투여경로", "Intended route")),
        ("dosage_form", t("예정 제형", "Intended dosage form")),
        ("grade", t("부형제 등급·제조사", "Excipient grade and supplier")),
    )
    columns = st.columns(2)
    for index, (field, label) in enumerate(fields):
        key = record_prefix + field
        _restore(key, review["context"].get(field, ""))
        with columns[index % 2]:
            review["context"][field] = st.text_input(label, key=key, max_chars=500,
                on_change=_save_review_widget, args=(project_key, record["id"], "context", field, key))
    if review.get("context_change_notice"):
        st.warning(t("검토 맥락이 변경되어 이전 확인 표시를 해제했습니다. 변경된 조건에서 다시 검토하세요. 현재 확인 표시는 변경 후 사용자가 기록한 값이며, 맥락 변경 이력은 내보내기에 보존됩니다.",
                     "The review context changed and previous checklist marks were cleared. Review the changed conditions. Current marks are user actions recorded after the change; context-change history is retained in the export."))
    if review.get("source_change_notice"):
        st.warning(t("물성·출처 자료가 변경되었거나 이전 자료 버전을 확인할 수 없어 이전 확인 표시를 해제했습니다. 메모는 보존했습니다. 현재 자료를 다시 검토하세요. 변경 이력은 내보내기에 보존됩니다.",
                     "Material/source data changed or the previous reference version could not be established, so previous checklist marks were cleared. Notes are preserved. Review the current data; change history is retained in the export."))
    st.caption(t("확인 표시 = 사용자의 검토 기록 · 자동 검증이나 최종 적합 판정이 아닙니다.",
                 "A check records the user's review; it does not establish automatic validation or final suitability."))
    for identifier, label in CHECKLIST.items():
        key = record_prefix + "check:" + identifier
        _restore(key, bool(review["checks"].get(identifier, False)))
        review["checks"][identifier] = st.checkbox(_local(label), key=key,
            on_change=_save_review_widget, args=(project_key, record["id"], "checks", identifier, key))
    notes_key = record_prefix + "notes"
    _restore(notes_key, review.get("notes", ""))
    review["notes"] = st.text_area(t("검토 메모·추가 확인", "Review notes and follow-up"), key=notes_key,
        max_chars=10000, height=130,
        on_change=_save_review_widget, args=(project_key, record["id"], "", "notes", notes_key),
        placeholder=t("검토한 자료, 시험 조건, 추가 확보할 근거를 기록하세요.",
                      "Record reviewed sources, study conditions and evidence still needed."))
    export = build_review_export(project_id=project_id, excipient_ids=[record["id"]],
        context=deepcopy(review["context"]), notes=review["notes"], checks=deepcopy(review["checks"]),
        source_info=source_info)
    if workspace.get("reference_view", {}).get("record_id") == record["id"]:
        export["reference_view"] = deepcopy(workspace["reference_view"])
    if review.get("context_change_notice"):
        export["review"]["context_change_notice"] = deepcopy(review["context_change_notice"])
        export["review"]["context_change_history"] = deepcopy(review["context_change_history"])
    export["review"]["material_profile_fingerprint"] = current_fingerprint
    if review.get("source_change_notice"):
        export["review"]["source_change_notice"] = deepcopy(review["source_change_notice"])
        export["review"]["source_change_history"] = deepcopy(review["source_change_history"])
    workspace["export"] = deepcopy(export)
    st.download_button(t("선택 부형제 검토·출처 JSON", "Selected excipient review and sources JSON"),
        json.dumps(export, ensure_ascii=False, indent=2), f"excipient-review-{record['id']}.json",
        "application/json", key=record_prefix + "download")
    st.caption(t("검토 내용과 PDF는 현재 세션에 보관됩니다. 종료 전에 검토 JSON을 다운로드하세요. 비교 목록의 다른 부형제에는 이 검토를 적용하지 않습니다.",
                 "Review entries and PDF text are retained in this session. Download the review JSON before closing. This review is not applied to other excipients in the comparison."))


def render_excipient_review(*, project_id="", show_intro=True):
    """Browse reference summaries without changing other analysis inputs."""
    project_id = str(project_id)
    project_key = hashlib.sha256(project_id.encode()).hexdigest()[:16]
    prefix = "excipients:" + project_key + ":"
    workspaces = st.session_state.setdefault("_excipient_workspaces", {})
    workspace = workspaces.setdefault(project_key, {})
    st.session_state["_excipient_active_project"] = project_key
    catalogue = load_catalogue()
    records = catalogue["records"]
    source = catalogue["source"]

    if show_intro:
        st.markdown(t("## 부형제 검토", "## Excipient review"))
        st.caption(t("{count}종 · 제형에서 맡는 역할과 사용 목적을 먼저 보고 구조·물성·환경 조건을 비교하세요.",
                     "{count} materials · start with formulation roles and purposes, then compare structures, properties and environmental conditions.", count=len(records)))
    query_key, function_key = prefix + "query", prefix + "function"
    _restore(query_key, workspace.get("query", ""))
    _restore(function_key, workspace.get("function", ""))
    functions = {}
    for record in records:
        for function in record["functions"]:
            functions.setdefault(function["en"], function)
    if st.session_state.get(function_key) not in ("", *functions):
        st.session_state[function_key] = ""
    browse = st.container(border=True, key="excipient-browse")
    with browse:
        search_column, filter_column, selection_column = st.columns([1.35, 1, 1.45], gap="medium")
    with search_column:
        query = st.text_input(t("부형제 이름·별칭 검색", "Search excipient names and aliases"),
            key=query_key, max_chars=200,
            placeholder=t("유당 · 만니톨 · 미결정셀룰로오스", "lactose · mannitol · microcrystalline cellulose"))
    with filter_column:
        function_labels = {value: _local(label) for value, label in functions.items()}
        function_labels[""] = t("모든 기능", "All functions")
        function = localized_selectbox(t("기능으로 좁히기", "Filter by function"), ["", *sorted(functions)],
            format_func=function_labels.__getitem__, key=function_key)
    workspace.update(query=query, function=function)
    matches = search_excipients(query=query, function=function)
    with browse:
        st.caption(t("표시 {shown} / 카탈로그 {total} · 미등재는 부형제 부재나 부적합을 뜻하지 않습니다.",
                     "Showing {shown} / {total} catalogue entries · absence from this catalogue does not establish absence or unsuitability.",
                     shown=len(matches), total=len(records)))
    if not matches:
        workspace["export"] = None
        st.info(t("현재 카탈로그에 일치 항목이 없습니다. 이름·별칭 또는 기능 필터를 바꾸세요.",
                  "No entry matches the current catalogue search. Try another name, alias or function filter."))
        _source_panel(workspace, source, [], prefix)
        return
    by_id = {record["id"]: record for record in matches}
    selected_key = prefix + "selected"
    _restore(selected_key, workspace.get("selected", next(iter(by_id))))
    if st.session_state[selected_key] not in by_id:
        st.session_state[selected_key] = next(iter(by_id))
    selected_labels = {identifier: _name(item) for identifier, item in by_id.items()}
    with selection_column:
        selected = localized_selectbox(t("상세를 검토할 부형제", "Excipient to review"), list(by_id),
                                      format_func=selected_labels.__getitem__, key=selected_key)
    workspace["selected"] = selected
    record = by_id[selected]
    with st.container(border=True, key="excipient-profile"):
        st.markdown("### " + _name(record))
        if record["reference_basis"] == "external_material_sources":
            st.caption(t("제조사·공식 자료 기반 항목 · 근거는 아래 링크에서 확인", "External-source entry · consult the supporting links below"))
        render_role_overview(record)
        render_material_profile(record, workspace, prefix)
        with st.expander(t("제형·등급 검토와 원문 근거", "Formulation, grade and source details")):
            st.write(_local(record["summary"]))
            st.caption(t("제형 맥락: {values}", "Dosage-form context: {values}", values=" / ".join(_local(item) for item in record["dosage_forms"])))
            st.markdown(t("**등급·물성에서 확인할 점**", "**Grade and property considerations**"))
            st.write(_local(record["grade_note"]))
            st.markdown(t("**배합·공정 검토사항**", "**Formulation and process review points**"))
            for point in record["review_points"]:
                st.write("• " + _local(point))
            st.markdown(t("**원문 근거**", "**Source references**"))
            for ref in record["references"]:
                st.write(_reference(ref))
    with st.container(border=True, key="excipient-comparison"):
        _comparison(records, workspace, prefix)
    source_info = _source_panel(workspace, source, record["references"], prefix)
    with st.expander(t("최신 규제·사용 이력 확인", "Check current regulatory and use-history sources")):
        st.write(t("FDA IID에서 부형제명과 투여경로·제형을 함께 확인하세요. Maximum potency는 등재 제품의 단위제형당 사용량이며 허용량이 아닙니다. 일일 노출량(MDE)과도 구분하세요.",
                   "Check the excipient together with its route and dosage form in the FDA IID. Maximum potency describes use per dosage unit in listed products; it is not an allowable dose. Keep it separate from maximum daily exposure (MDE)."))
        st.link_button(t("FDA IID 검색", "Search FDA IID"), "https://www.accessdata.fda.gov/scripts/cder/iig/index.cfm")
        st.link_button(t("FDA IID 용어·FAQ", "FDA IID terms and FAQ"),
            "https://www.fda.gov/drugs/drug-approvals-and-databases/inactive-ingredients-approved-drug-products-search-frequently-asked-questions")
        st.caption(t("외부 자료는 자동 조회하지 않습니다. 이 화면에 최신 IID 수치나 규제 적합 판정이 적재되어 있지 않습니다.",
                     "External sources are not retrieved automatically. Current IID values and regulatory suitability decisions are not loaded in this view."))
    with st.expander(t("프로젝트 검토 기록·내보내기", "Project review and export")):
        _review(record, workspace, project_id, source_info, prefix)
