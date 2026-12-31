"""The prepared PDF belongs to the current displayed compound and review scope."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.regulatory import build_harnessed_evidence_package


@pytest.fixture(scope="module")
def package():
    return build_harnessed_evidence_package("General compound", "CCO", daily_dose_mg=10,
        project_id="PDF-QA", analyst="Software fixture", dosage_form="Tablet")


def _binding(package):
    audit = package["assessment"]["structure_audit"]
    return {"project_id": "PDF-QA", "compound_name": "General compound", "daily_dose_mg": 10,
            "input_sha256": audit["input_sha256"], "graph_fingerprint": audit["graph_fingerprint"]}


def _app(package, locale="en"):
    at = AppTest.from_string("""
import streamlit as st
from presentation.compound_pdf_export import render_compound_pdf_export
render_compound_pdf_export(st.session_state['package'], expected_assessment=st.session_state['assessment'],
    compound_name=st.session_state['name'], project_id=st.session_state['project'],
    expected_binding=st.session_state['binding'], is_current=st.session_state['current'])
""")
    for key, value in {"package": deepcopy(package), "assessment": deepcopy(package["assessment"]),
        "name": "General compound", "project": "PDF-QA", "binding": _binding(package),
        "current": True, "ui_language": locale}.items():
        at.session_state[key] = value
    at.run(timeout=45)
    assert not at.exception
    return at


def _fake_pdf(package, name, project, binding, locale, request_id):
    return {"request_id": request_id, "data": b"%PDF-UI mock only", "filename": "compound.pdf",
            "snapshot": SimpleNamespace(fingerprint="fixture")}


def _prepare(at):
    at.button(key="compound_pdf_prepare").click().run(timeout=45)
    assert not at.exception


def test_preparation_is_explicit_and_uses_exact_current_screen_inputs(package):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf) as make, \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot"):
        at = _app(package)
        original = deepcopy(at.session_state["package"])
        assert not make.called and not at.get("download_button")
        _prepare(at)
        assert make.call_count == 1
        passed, name, project, binding, locale, _ = make.call_args.args
        assert passed == original and name == "General compound" and project == "PDF-QA"
        assert binding == _binding(package) and locale == "en"
        assert [x.proto.label for x in at.get("download_button")] == ["Download compound review PDF"]
        at.run(timeout=45)
        assert not at.exception and make.call_count == 1 and len(at.get("download_button")) == 1
        assert at.session_state["package"] == original


@pytest.mark.parametrize("change", ["name", "project", "dose", "structure", "locale", "review", "model"])
def test_scope_or_result_change_removes_previous_download(package, change):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf) as make, \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot"):
        at = _app(package)
        _prepare(at)
        assert len(at.get("download_button")) == 1
        if change in {"name", "project"}:
            at.session_state[change] = "Changed scope"
        elif change in {"dose", "structure"}:
            binding = deepcopy(at.session_state["binding"])
            binding["daily_dose_mg" if change == "dose" else "graph_fingerprint"] = 11 if change == "dose" else "0" * 64
            at.session_state["binding"] = binding
        elif change == "locale":
            at.session_state["ui_language"] = "ko"
        else:
            changed = deepcopy(at.session_state["package"])
            if change == "review": changed["intake_classification_review"]["request"]["notes"] = "Changed review"
            else: changed["assessment"]["statistical_model"]["message"] = "Changed saved model"
            at.session_state["package"] = changed
            at.session_state["assessment"] = deepcopy(changed["assessment"])
        at.run(timeout=45)
        assert not at.exception and not at.get("download_button") and make.call_count == 1


@pytest.mark.parametrize("change", ["stale", "different_assessment"])
def test_outdated_or_different_displayed_assessment_blocks_preparation(package, change):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf), \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot"):
        at = _app(package)
        _prepare(at)
        if change == "stale": at.session_state["current"] = False
        else: at.session_state["assessment"] = {"canonical_smiles": "CCN"}
        at.run(timeout=45)
        assert not at.exception and not at.get("download_button")
        assert not any(b.key == "compound_pdf_prepare" for b in at.button)
        assert "compound_pdf_prepared" not in at.session_state


def test_source_revalidation_failure_clears_prepared_file(package):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf), \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot") as validate:
        at = _app(package)
        _prepare(at)
        validate.side_effect = ValueError("Source changed")
        at.run(timeout=45)
        assert not at.exception and not at.get("download_button")


def test_failed_rebuild_does_not_retain_previous_pdf(package):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf) as make, \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot"):
        at = _app(package)
        _prepare(at)
        make.side_effect = ValueError("Renderer failed")
        _prepare(at)
        assert not at.get("download_button") and len(at.error) == 1
        assert "compound_pdf_prepared" not in at.session_state


@pytest.mark.parametrize("locale,label", [("ko", "화합물 검토 PDF 저장"), ("en", "Download compound review PDF")])
def test_download_language_follows_current_ui(package, locale, label):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf), \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot"):
        at = _app(package, locale)
        _prepare(at)
        assert [b.proto.label for b in at.get("download_button")] == [label]


def test_policy_change_invalidates_prepared_pdf_even_with_same_inputs(package):
    with patch("presentation.compound_pdf_export._prepare_pdf", side_effect=_fake_pdf), \
         patch("core.compound_report_snapshot.validate_compound_report_snapshot"):
        at = _app(package)
        _prepare(at)
        with patch("core.compound_report_snapshot.VERSION", "Changed policy"):
            at.run(timeout=45)
        assert not at.exception and not at.get("download_button")
