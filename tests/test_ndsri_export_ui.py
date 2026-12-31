"""Download controls bind their files to the current screen and review inputs."""
from copy import deepcopy
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from presentation.ndsri_comparison import _export_request_fingerprint, build_ndsri_comparison_visuals


def app(query="diclofenac", locale="en", compact=False):
    at = AppTest.from_string("""
import streamlit as st
from presentation.ndsri_comparison import render_ndsri_comparison
render_ndsri_comparison(st.session_state['query'], st.session_state['authority'],
    current_package=st.session_state['package'], compact=st.session_state['compact'])
""")
    for key, value in {"query": query, "authority": "all", "package": None,
                       "ui_language": locale, "ui_motion_enabled": False,
                       "compact": compact, "results": {"sentinel": "keep"}}.items():
        at.session_state[key] = value
    at.run(timeout=45)
    assert not at.exception
    return at


def prepare(at):
    at.button(key="ndsri_compare_prepare_export").click().run(timeout=45)
    assert not at.exception


def fake_files(view, focus, query, jurisdiction, package, request_id):
    return {"request_id": request_id, "png": b"mock PNG bytes for UI only",
            "png_name": "scope.png", "pdf": b"%PDF-mock UI only", "pdf_name": "scope.pdf"}


def test_export_is_lazy_and_prepares_both_downloads_from_exact_screen_scope():
    with patch("presentation.ndsri_comparison._prepare_export_files", side_effect=fake_files) as make:
        at = app()
        assert not make.called and not at.get("download_button")
        original = deepcopy(at.session_state["results"])
        focus = at.multiselect[0].value
        prepare(at)
        assert make.call_count == 1
        view, selected, query, authority, package, _ = make.call_args.args
        assert selected == focus and query == "diclofenac" and authority == "all" and package is None
        assert view["locale"] == "en"
        assert [b.proto.label for b in at.get("download_button")] == ["Download comparison PNG", "Download evidence PDF"]
        assert at.session_state["results"] == original
        at.run(timeout=45)
        assert make.call_count == 1 and len(at.get("download_button")) == 2


@pytest.mark.parametrize("change", ["query", "authority", "locale", "focus", "package"])
def test_changed_scope_invalidates_prepared_files(change):
    with patch("presentation.ndsri_comparison._prepare_export_files", side_effect=fake_files) as make:
        at = app(query="")
        prepare(at)
        assert len(at.get("download_button")) == 2
        if change == "query":
            at.session_state["query"] = "diclofenac"
        elif change == "authority":
            at.session_state["authority"] = "FDA"
        elif change == "locale":
            at.session_state["ui_language"] = "ko"
        elif change == "focus":
            at.multiselect[0].set_value(at.multiselect[0].value[:1])
        else:
            at.session_state["package"] = {"assessment": {"daily_dose_mg": 11}}
        at.run(timeout=45)
        assert not at.exception
        assert not at.get("download_button")
        assert make.call_count == 1
        prepare(at)
        assert make.call_count == 2 and len(at.get("download_button")) == 2


@pytest.mark.parametrize("locale,labels", [("ko", ["비교 차트 PNG 저장", "검토 근거 PDF 저장"]),
                                           ("en", ["Download comparison PNG", "Download evidence PDF"])])
def test_localized_download_labels(locale, labels):
    with patch("presentation.ndsri_comparison._prepare_export_files", side_effect=fake_files):
        at = app(locale=locale)
        prepare(at)
        assert [b.proto.label for b in at.get("download_button")] == labels


def test_failed_rebuild_clears_old_downloads():
    with patch("presentation.ndsri_comparison._prepare_export_files", side_effect=[fake_files(None, None, None, None, None, "bad"), None]):
        at = app()
        prepare(at)
        prepare(at)
        assert not at.get("download_button")
        assert "ndsri_compare_prepared_export" not in at.session_state


def test_compact_and_empty_results_do_not_offer_export_or_render_files():
    with patch("presentation.ndsri_comparison._prepare_export_files") as make:
        for at in (app(compact=True), app(query="no-such-chemical-xyz")):
            assert not at.get("download_button")
            assert not any(b.key == "ndsri_compare_prepare_export" for b in at.button)
        assert not make.called


def test_fingerprint_includes_current_dose_and_all_review_evidence():
    view = build_ndsri_comparison_visuals("diclofenac")
    scope = view["graph_order"]
    package = {"assessment": {"daily_dose_mg": 10}, "review": {"notes": "first"}}
    before = deepcopy(package)
    digest = _export_request_fingerprint(view, scope, "diclofenac", "all", package)
    package["assessment"]["daily_dose_mg"] = 11
    assert digest != _export_request_fingerprint(view, scope, "diclofenac", "all", package)
    package = deepcopy(before)
    package["review"]["notes"] = "second"
    assert digest != _export_request_fingerprint(view, scope, "diclofenac", "all", package)


@pytest.mark.parametrize("target", ["core.intake_review.VERSION", "core.ndsri_comparison.VERSION", "core.ndsri_chart_export.VERSION"])
def test_policy_update_invalidates_the_download_binding(target):
    view = build_ndsri_comparison_visuals("diclofenac")
    focus = view["graph_order"]
    original = _export_request_fingerprint(view, focus, "diclofenac", "all", None)
    with patch(target, "changed-policy"):
        assert original != _export_request_fingerprint(view, focus, "diclofenac", "all", None)
