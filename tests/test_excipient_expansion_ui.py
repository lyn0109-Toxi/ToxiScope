"""Expanded records retain real source scope in the running Streamlit app."""
import hashlib
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PREFIX = "excipients:" + hashlib.sha256(b"TXS-2026-001").hexdigest()[:16] + ":"


def test_every_expanded_material_opens_and_exports_its_own_profile():
    from core.excipients import load_catalogue

    app = AppTest.from_file(APP).run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
    for record in load_catalogue()["records"]:
        if record["reference_basis"] != "external_material_sources":
            continue
        app.selectbox(key=PREFIX + "selected").set_value(record["id"]).run(timeout=30)
        assert not app.exception, record["id"]
        ws = app.session_state["_excipient_workspaces"][app.session_state["_excipient_active_project"]]
        assert ws["export"]["reference_records"][0]["id"] == record["id"]
        assert ws["export"]["source_scope"]["book_reference_record_ids"] == []
        assert ws["export"]["reference_view"]["material_identity_verified"] is False


def test_new_reference_uses_external_links_and_never_inherits_book_page_picker():
    from core.excipients import load_catalogue

    app = AppTest.from_file(APP).run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
    app.text_input(key=PREFIX + "query").set_value("macrogol 400").run(timeout=30)
    assert not app.exception
    assert app.selectbox(key=PREFIX + "selected").value == "polyethylene-glycol-400"
    ws = app.session_state["_excipient_workspaces"][app.session_state["_excipient_active_project"]]
    source = load_catalogue()["source"]
    ws["source_pdf"] = {"sha256": source["sha256"], "page_count": source["pages"],
                        "matches_reference": True, "pages": ["Book text"] * source["pages"]}
    app.run(timeout=30)
    assert not app.exception
    assert not any(item.key == PREFIX + "source_page" for item in app.selectbox)
    assert ws["export"]["source_scope"]["book_reference_record_ids"] == []
    assert any("외부 물성 자료" in item.value for item in app.caption)
    assert any("download.basf.com" in str(item.value) for item in app.markdown)
    app.selectbox(key=PREFIX + "material_variant:polyethylene-glycol-400").set_value(1).run(timeout=30)
    assert any(item.value == "400.00 g/mol" for item in app.metric)
    app.radio(key="ui_language").set_value("en").run(timeout=30)
    assert not app.exception
    assert app.selectbox(key=PREFIX + "material_variant:polyethylene-glycol-400").value == 1
    app.text_input(key=PREFIX + "query").set_value("lactose").run(timeout=30)
    assert not app.exception
    assert any(item.key == PREFIX + "source_page" for item in app.selectbox)
    assert ws["export"]["source_scope"]["book_reference_record_ids"] == ["lactose"]


def test_reference_revision_clears_previous_marks_and_retains_notes_and_history():
    app = AppTest.from_file(APP).run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
    rp = PREFIX + "review:lactose:"
    app.text_area(key=rp + "notes").set_value("Notes from the earlier reference version").run(timeout=30)
    app.checkbox(key=rp + "check:quality").check().run(timeout=30)
    ws = app.session_state["_excipient_workspaces"][app.session_state["_excipient_active_project"]]
    review = ws["reviews"]["lactose"]
    review["material_profile_fingerprint"] = "previous-source-version"
    app.run(timeout=30)
    assert not app.exception
    assert not app.checkbox(key=rp + "check:quality").value
    assert app.text_area(key=rp + "notes").value == "Notes from the earlier reference version"
    event = ws["export"]["review"]["source_change_notice"]
    assert event["previous_material_profile_fingerprint"] == "previous-source-version"
    assert event["previous_checklist"]["quality"] is True
    assert event["current_material_profile_fingerprint"] == ws["export"]["reference_records"][0]["material_profile_fingerprint"]
    app.checkbox(key=rp + "check:quality").check().run(timeout=30)
    assert ws["export"]["review"]["checklist"]["quality"] is True
    assert len(ws["export"]["review"]["source_change_history"]) == 1
    # Existing sessions without a saved source version cannot carry old marks.
    review.pop("material_profile_fingerprint")
    app.run(timeout=30)
    assert not app.exception
    assert not app.checkbox(key=rp + "check:quality").value
    assert len(ws["export"]["review"]["source_change_history"]) == 2
