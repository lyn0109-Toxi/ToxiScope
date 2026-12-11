"""Excipient review navigation and record/project boundaries use real widgets."""
import hashlib
from pathlib import Path

from streamlit.testing.v1 import AppTest


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def prefix(project="TXS-2026-001"):
    return "excipients:" + hashlib.sha256(project.encode()).hexdigest()[:16] + ":"


def open_review():
    app = AppTest.from_file(APP).run(timeout=45)
    assert not app.exception
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
    assert not app.exception
    return app


def workspace(app):
    return app.session_state["_excipient_workspaces"][app.session_state["_excipient_active_project"]]


def test_catalogue_search_comparison_and_empty_results_need_no_structure_assessment():
    app = open_review()
    p = prefix()
    assert app.session_state["results"] is None
    assert app.selectbox(key=p + "selected").value == "lactose"
    app.text_input(key=p + "query").set_value("MCC").run(timeout=30)
    assert not app.exception
    assert app.selectbox(key=p + "selected").value == "microcrystalline-cellulose"
    app.multiselect(key=p + "compare").set_value(["lactose", "microcrystalline-cellulose"]).run(timeout=30)
    assert not app.exception
    comparison = app.dataframe[0].value
    assert len(comparison) == 2
    assert "출처" in comparison.columns
    assert len(workspace(app)["export"]["reference_records"]) == 1
    app.text_input(key=p + "query").set_value("unknown-fixture").run(timeout=30)
    assert not app.exception
    assert workspace(app)["export"] is None
    assert not app.get("download_button")


def test_notes_checks_and_context_survive_navigation_but_stay_with_record_and_project():
    app = open_review()
    p = prefix()
    rp = p + "review:lactose:"
    app.text_input(key=rp + "api_name").set_value("Synthetic API").run(timeout=30)
    app.text_area(key=rp + "notes").set_value("수분 조건의 원문 확인 필요").run(timeout=30)
    app.checkbox(key=rp + "check:identity_grade").set_value(True).run(timeout=30)
    assert not app.exception
    app.selectbox(key=p + "selected").set_value("microcrystalline-cellulose").run(timeout=30)
    assert not app.exception
    assert workspace(app)["export"]["review"]["notes"] == ""
    assert not workspace(app)["export"]["review"]["checklist"]["identity_grade"]
    app.selectbox(key=p + "selected").set_value("lactose").run(timeout=30)
    assert app.text_area(key=rp + "notes").value == "수분 조건의 원문 확인 필요"
    app.radio(key="ui_language").set_value("en").run(timeout=30)
    assert not app.exception
    assert app.text_area(key=rp + "notes").value == "수분 조건의 원문 확인 필요"
    assert "Excipient review" in app.segmented_control(key="analysis_view").options
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=30)
    assert not app.exception
    assert app.text_input(key=rp + "api_name").value == "Synthetic API"
    assert app.checkbox(key=rp + "check:identity_grade").value
    assert app.text_area(key=rp + "notes").value == "수분 조건의 원문 확인 필요"
    app.text_input(key="main_project_id").set_value("PROJECT-B").run(timeout=30)
    assert not app.exception
    assert workspace(app)["export"]["project_id"] == "PROJECT-B"
    assert workspace(app)["export"]["review"]["notes"] == ""
    app.text_input(key="main_project_id").set_value("TXS-2026-001").run(timeout=30)
    assert not app.exception
    assert app.text_area(key=rp + "notes").value == "수분 조건의 원문 확인 필요"


def test_unrelated_source_stays_separate_and_late_pdf_search_pages_are_reachable():
    app = open_review()
    p = prefix()
    workspace(app)["source_pdf"] = {
        "sha256": "synthetic-unrelated-file", "page_count": 420,
        "matches_reference": False, "filename": "synthetic.pdf",
        "extraction": "pypdf-text-no-ocr", "external_requests": False,
        "pages": [f"Original independent lactose page {number}" for number in range(1, 421)],
    }
    app.run(timeout=30)
    assert not app.exception
    assert not any(item.key == p + "source_page" for item in app.selectbox)
    assert any("다른 파일입니다" in item.value for item in app.warning)
    app.text_input(key=p + "pdf_query").set_value("lactose").run(timeout=30)
    assert not app.exception
    app.selectbox(key=p + "pdf_hit_page").set_value(404).run(timeout=30)
    assert not app.exception
    assert any("Original independent lactose page 404" == item.value for item in app.text)
    source_export = workspace(app)["export"]["uploaded_source"]
    assert source_export["matches_reference"] is False
    assert "pages" not in source_export
    app.radio(key="ui_language").set_value("en").run(timeout=30)
    assert not app.exception
    assert app.selectbox(key=p + "pdf_hit_page").value == 404


def test_review_values_are_sent_to_browser_after_filtered_and_empty_search_roundtrip():
    app = open_review()
    p = prefix()
    rp = p + "review:lactose:"
    app.text_input(key=rp + "api_name").set_value("API-VALIDATION-ONLY").run(timeout=30)
    app.text_input(key=rp + "grade").set_value("GRADE-VALIDATION-ONLY").run(timeout=30)
    app.text_area(key=rp + "notes").set_value("Source review remains with lactose").run(timeout=30)
    app.checkbox(key=rp + "check:identity_grade").check().run(timeout=30)

    def assert_browser_values():
        expected = (
            (app.text_input(key=rp + "api_name"), "API-VALIDATION-ONLY"),
            (app.text_input(key=rp + "grade"), "GRADE-VALIDATION-ONLY"),
            (app.text_area(key=rp + "notes"), "Source review remains with lactose"),
            (app.checkbox(key=rp + "check:identity_grade"), True),
        )
        for widget, value in expected:
            assert widget.value == value
            # Backend values alone missed a browser remount showing empty fields.
            # Verify that the server explicitly sends the reviewed value as well.
            assert widget.proto.set_value is True
            assert widget.proto.value == value

    app.run(timeout=30)
    assert_browser_values()
    app.radio(key="ui_language").set_value("en").run(timeout=30)
    assert_browser_values()
    app.text_input(key=p + "query").set_value("MCC").run(timeout=30)
    assert app.selectbox(key=p + "selected").value == "microcrystalline-cellulose"
    app.text_input(key=p + "query").set_value("NO-MATCH-VALIDATION-ONLY").run(timeout=30)
    assert workspace(app)["export"] is None
    app.text_input(key=p + "query").set_value("lactose").run(timeout=30)
    assert not app.exception
    assert_browser_values()
    assert workspace(app)["export"]["review"]["notes"] == "Source review remains with lactose"


def test_changed_context_clears_review_marks_and_preserves_notes_and_audit_notice():
    from core.excipients import CHECKLIST

    app = open_review()
    p = prefix()
    rp = p + "review:lactose:"
    for field, value in (("api_name", "API-A"), ("route", "oral"),
                         ("dosage_form", "tablet"), ("grade", "GRADE-A")):
        app.text_input(key=rp + field).set_value(value).run(timeout=30)
    app.text_area(key=rp + "notes").set_value("Keep this source-review note").run(timeout=30)
    for field, replacement in (("api_name", "API-B"), ("route", "intravenous"),
                               ("dosage_form", "solution"), ("grade", "GRADE-B")):
        for identifier in CHECKLIST:
            app.checkbox(key=rp + "check:" + identifier).check().run(timeout=30)
        app.text_input(key=rp + field).set_value(replacement).run(timeout=30)
        assert not app.exception
        assert all(app.checkbox(key=rp + "check:" + identifier).value is False for identifier in CHECKLIST)
        assert app.text_area(key=rp + "notes").value == "Keep this source-review note"
        review = workspace(app)["export"]["review"]
        assert not any(review["checklist"].values())
        assert review["context_change_notice"]["changed_field"] == field
        assert review["context_change_notice"]["current_context"][field] == replacement
        assert any("이전 확인 표시를 해제" in item.value for item in app.warning)
    app.checkbox(key=rp + "check:identity_grade").check().run(timeout=30)
    review = workspace(app)["export"]["review"]
    assert review["checklist"]["identity_grade"] is True
    assert len(review["context_change_history"]) == 4
    assert review["context_change_notice"]["changed_field"] == "grade"
    assert any("이전 확인 표시를 해제" in item.value for item in app.warning)


def test_cached_pdf_binding_is_rechecked_against_the_current_source():
    from core.excipients import load_catalogue

    app = open_review()
    p = prefix()
    workspace(app)["source_pdf"] = {
        "sha256": "an-old-reference-hash", "page_count": 1,
        "matches_reference": True, "filename": "old-reference.pdf",
        "pages": ["Independent reference text"],
        "extraction": "pypdf-text-no-ocr", "external_requests": False,
    }
    app.run(timeout=30)
    assert not app.exception
    assert not any(item.key == p + "source_page" for item in app.selectbox)
    assert any("다른 파일입니다" in item.value for item in app.warning)
    assert workspace(app)["export"]["uploaded_source"]["matches_reference"] is False

    source = load_catalogue()["source"]
    workspace(app)["source_pdf"] = {
        "sha256": source["sha256"], "page_count": source["pages"],
        "matches_reference": False, "filename": "matching-reference.pdf",
        "pages": ["Matching reference text"] * source["pages"],
        "extraction": "pypdf-text-no-ocr", "external_requests": False,
    }
    app.run(timeout=30)
    assert not app.exception
    assert any(item.key == p + "source_page" for item in app.selectbox)
    assert any("파일 해시와 일치" in item.value for item in app.success)
    assert workspace(app)["export"]["uploaded_source"]["matches_reference"] is True
