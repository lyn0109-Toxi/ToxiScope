"""Explicit, current-input-bound download controls for compound review PDFs."""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json

import streamlit as st

from .i18n import language, t


def _request_fingerprint(package, assessment, compound_name, project_id, binding, locale):
    from core.compound_report_snapshot import VERSION
    payload = ["compound-pdf-ui.v1", VERSION, package, assessment,
               compound_name, project_id, binding, locale]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def _prepare_pdf(package, compound_name, project_id, binding, locale, request_id):
    from core.compound_report_snapshot import build_compound_report_snapshot
    from core.compound_pdf_export import render_compound_pdf

    snapshot = build_compound_report_snapshot(package, compound_name=compound_name,
        project_id=project_id, locale=locale, expected_binding=binding)
    data = render_compound_pdf(snapshot)
    if not isinstance(data, bytes) or not data.startswith(b"%PDF-"):
        raise ValueError("The compound report did not return PDF bytes")
    return {"request_id": request_id, "snapshot": snapshot, "data": data,
            "filename": "toxiscope-compound-review-" + locale + "-" + snapshot.fingerprint[:12] + ".pdf"}


def render_compound_pdf_export(current_package, *, expected_assessment,
                               compound_name, project_id, expected_binding,
                               is_current, key_prefix="compound_pdf"):
    """A prepared file never supplies its own current scientific assessment."""
    state_key = key_prefix + "_prepared"
    with st.container(border=True, key=key_prefix + "_card"):
        st.markdown("#### " + t("그래픽 검토 보고서", "Graphic review report"))
        st.caption(t("구조·경고 원자와 규칙 · 저장된 QSAR 결과와 적용범위 · ICH M7 근거와 검토 이력을 한 문서로 저장합니다.",
                     "Save structures and alert atoms/rules, stored QSAR results and domain support, and ICH M7 evidence and review history in one document."))
        package_ok = (is_current is True and isinstance(current_package, Mapping)
                      and isinstance(expected_assessment, Mapping)
                      and current_package.get("assessment") == expected_assessment)
        if not package_ok:
            st.session_state.pop(state_key, None)
            st.info(t("현재 입력으로 다시 분석한 뒤 PDF를 만들 수 있습니다.",
                      "Reanalyse the current inputs to prepare this PDF."))
            return None
        locale = language()
        try:
            request_id = _request_fingerprint(current_package, expected_assessment,
                compound_name, project_id, expected_binding, locale)
        except (TypeError, ValueError, OverflowError, RecursionError, ImportError):
            st.session_state.pop(state_key, None)
            st.warning(t("현재 입력의 저장 범위를 확인하지 못해 PDF를 보류했습니다.",
                         "The PDF is withheld because the current input scope could not be confirmed."))
            return None
        prepared = st.session_state.get(state_key)
        if not isinstance(prepared, dict) or prepared.get("request_id") != request_id:
            st.session_state.pop(state_key, None)
            prepared = None
        if prepared:
            try:
                from core.compound_report_snapshot import validate_compound_report_snapshot
                validate_compound_report_snapshot(prepared["snapshot"])
            except Exception:
                st.session_state.pop(state_key, None)
                prepared = None
        if st.button(t("그래픽 PDF 만들기", "Prepare graphic PDF"),
                     key=key_prefix + "_prepare", icon=":material/picture_as_pdf:"):
            st.session_state.pop(state_key, None)
            prepared = None
            try:
                with st.spinner(t("구조·QSAR·ICH M7 그래픽 보고서를 만드는 중입니다…",
                                  "Preparing the structure, QSAR and ICH M7 graphic report…")):
                    prepared = _prepare_pdf(current_package, compound_name, project_id,
                        expected_binding, locale, request_id)
                st.session_state[state_key] = prepared
            except Exception:
                st.error(t("PDF를 만들지 못했습니다. 현재 분석과 출처를 확인한 뒤 다시 시도해주세요.",
                           "The PDF could not be prepared. Confirm the current analysis and sources, then try again."))
        if prepared:
            st.download_button(t("화합물 검토 PDF 저장", "Download compound review PDF"),
                data=prepared["data"], file_name=prepared["filename"], mime="application/pdf",
                key=key_prefix + "_download", on_click="ignore", width="stretch")
            st.caption(t("현재 언어와 검토 입력을 저장합니다. 내보내기 과정에서 QSAR 모델을 새로 실행하지 않습니다.",
                         "The report uses the current language and review inputs. Export does not execute a new QSAR model."))
    return None
