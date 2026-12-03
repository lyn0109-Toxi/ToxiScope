"""Public-source review preserves scope, unresolved gaps and original evidence."""
import copy
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.pharmacopoeia import SCHEMA
from nora.evidence import EvidenceAssertion, extract_document


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PROJECT = "SYNTHETIC-COMPENDIAL-REVIEW"
APAP = "CC(=O)Nc1ccc(O)cc1"
BOOKS = {"USP", "Ph.Eur.", "BP", "KP"}
SOURCE_LABELS = {
    "official_monograph_preview": "공식 각조 공개 미리보기",
    "official_general_chapter_preview": "공식 일반시험법 공개 미리보기",
    "official_reference_standard_catalogue": "공식 표준품 카탈로그",
    "official_analytical_example": "공식 분석 예시",
}


def _start():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    next(item for item in app.text_input if item.label == "Project ID").set_value(PROJECT)
    return app


def _assess(name="acetaminophen", source=APAP, *, app=None):
    app = _start() if app is None else app
    app.text_input(key="compound_name_input").set_value(name)
    app.text_area(key="smiles").set_value(source)
    next(button for button in app.button if button.label == "구조 신호 분석").click().run(timeout=30)
    assert not app.exception
    return app


def _text(app):
    return "\n".join(str(item.value) for group in
                     (app.markdown, app.caption, app.warning, app.info, app.error) for item in group)


def _record_metadata(app):
    frame = next(item.value for item in app.dataframe if list(item.value.columns) == ["항목", "자료 범위"])
    return dict(zip(frame["항목"], frame["자료 범위"]))


def _record_pickers(app):
    return [item for item in app.selectbox if item.key == "pharmacopoeia_record"
            or str(item.key).startswith("pharmacopoeia_record:")]


def _download(download, key):
    return next(call.args[1] for call in reversed(download.call_args_list) if call.kwargs.get("key") == key)


def _side_work(app):
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    document = extract_document(b"Synthetic compendial-view regression model context.", "synthetic-compendial-context.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-COMPENDIAL", category="AI model", field_path="ai_model.model_name",
        label_ko="Synthetic model context", proposed_value="Synthetic model context", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5,
        evidence_kind="context", review_status="승인", extracted_value="Synthetic model context",
    )
    app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
    app.run(timeout=30)
    next(button for button in app.button if button.label == "Review evidence gaps").click().run(timeout=30)
    assert not app.exception and app.session_state["ntr_review_export"]["result"] is not None
    saved = {"ntr_review": copy.deepcopy(app.session_state["ntr_review_export"]),
             "ntr_evaluation": copy.deepcopy(app.session_state["ntr_evaluation_state"]),
             "documents": [item.to_dict() for item in app.session_state["ntr_docs"]],
             "assertions": [item.to_dict() for item in app.session_state["ntr_assertions"]]}
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=30)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    next(button for button in app.button if button.label == "Calculate f2 and simulation").click().run(timeout=30)
    assert not app.exception
    saved["be_result"] = copy.deepcopy(app.session_state["be_result"].to_dict())
    saved["be_export"] = copy.deepcopy(app.session_state["be_export"])
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    assert not app.exception
    return saved


def _assert_side_work_unchanged(app, saved):
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == saved["documents"]
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == saved["assertions"]
    assert app.session_state["ntr_evaluation_state"] == saved["ntr_evaluation"]
    assert app.session_state["be_result"].to_dict() == saved["be_result"]
    assert app.session_state["be_export"] == saved["be_export"]


def test_four_pharmacopoeias_have_separate_source_coverage_and_kp_notice_is_not_compound_evidence():
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Source review must remain offline")) as network:
        app = _assess()
        report = copy.deepcopy(app.session_state["pharmacopoeial_review_export"])
        assert report["schema"] == SCHEMA and report["automatic_live_search"] is False
        assert report["parent_binding"]["status"] == "name_and_graph"
        assert report["parent_binding"]["identity_verified"] is False
        assert {item["id"] for item in report["pharmacopoeias"]} == BOOKS
        assert all("**" + book + "**" in [item.value for item in app.markdown] for book in BOOKS)
        picker_keys = []
        for book in ("USP", "Ph.Eur.", "BP", "KP"):
            app.selectbox(key="pharmacopoeia_filter").set_value(book).run(timeout=30)
            assert not app.exception
            entry = next(item for item in report["pharmacopoeias"] if item["id"] == book)
            assert entry["monograph_fulltext_reviewed"] is False and entry["limits"] is None
            assert entry["completeness"] == entry["requirement_status"] == "not_established"
            assert set(entry["record_ids"]) == {item["record_id"] for item in report["records"] if item["pharmacopoeia"] == book}
            if entry["record_ids"]:
                picker = _record_pickers(app)[0]
                assert picker.key.startswith("pharmacopoeia_record:")
                picker_keys.append(picker.key)
                selected = next(record for record in report["records"] if record["record_id"] == picker.value)
                assert selected["pharmacopoeia"] == book
                assert all(label.startswith(book + " · ") for label in picker.options)
                assert _record_metadata(app)["판·발행 표기"] == selected["edition_label"]
        assert len(set(picker_keys)) == len(picker_keys) == 3
        assert network.call_count == 0
    kp = next(item for item in report["pharmacopoeias"] if item["id"] == "KP")
    assert kp["coverage_status"] == "not_loaded" and kp["record_ids"] == []
    assert not any(item["pharmacopoeia"] == "KP" for item in report["records"])
    assert not _record_pickers(app)
    assert all(source["compound_specific"] is False for source in report["authority_sources"])
    assert all(source["access_scope"] == "notice_metadata_only" for source in report["authority_sources"])
    assert "약전 미수재나 불순물 부재를 뜻하지 않습니다" in _text(app)
    assert "고시 경로·안내는 현재 물질의 불순물 근거" in _text(app)
    assert not app.success


def test_actual_record_types_urls_editions_and_roles_are_rendered_without_promoting_rs_or_peak_labels():
    app = _assess()
    report = app.session_state["pharmacopoeial_review_export"]
    assert {record["source_kind"] for record in report["records"]} == set(SOURCE_LABELS)
    for record in report["records"]:
        _record_pickers(app)[0].set_value(record["record_id"]).run(timeout=30)
        assert not app.exception
        metadata = _record_metadata(app)
        assert metadata["판·발행 표기"] == record["edition_label"]
        assert metadata["출처 확인일 기록"] == record["source_checked_on"]
        assert metadata["자료의 제형 범위"] == record["scope"]["dosage_form"]
        assert metadata["접근 범위 기록"] == record["access_scope"]
        assert metadata["각조 원문"] == "미검토" and metadata["현행 판·수치 기준·적용 요구사항"] == "미확정"
        assert SOURCE_LABELS[record["source_kind"]] in _text(app)
        assert any(item.proto.url == record["url"] for item in app.get("link_button"))
        assert record["limits"] is None and record["monograph_fulltext_reviewed"] is False
        assert record["effective_edition"] is None and record["edition_currentness"] == "not_verified"
        assert record["customer_impurity_presence_established"] is False
        assert all(item["detected_in_customer_sample"] is None for item in record["impurities"])
        assert all(item["observation_status"] == "not_assessed" for item in record["impurities"])
        if record["source_kind"] == "official_reference_standard_catalogue":
            assert all(item["role"] == "reference_standard_mentioned" for item in record["impurities"])
        if record["source_kind"] == "official_analytical_example":
            assert all(item["role"] == "example_peak_label" and item["chemical_identity"] is None for item in record["impurities"])
    assert report["compliance_established"] is report["customer_impurity_presence_established"] is False
    assert "전체 필수 불순물 목록이나 화학적 동일성을 확정하지 않습니다" in _text(app)
    assert not app.success


def test_changing_compound_keeps_the_visible_record_selector_bound_to_the_new_authority_and_source_content():
    app = _assess()
    app.selectbox(key="pharmacopoeia_filter").set_value("BP").run(timeout=30)
    old_picker = _record_pickers(app)[0]
    old_key = old_picker.key
    assert old_picker.value == "bp-apap-tablets-example"
    _assess("aspirin", "CC(=O)Oc1ccccc1C(=O)O", app=app)
    picker = _record_pickers(app)[0]
    report = app.session_state["pharmacopoeial_review_export"]
    assert picker.key != old_key and picker.key.startswith("pharmacopoeia_record:")
    assert app.selectbox(key="pharmacopoeia_filter").value == "BP"
    selected = next(record for record in report["records"] if record["record_id"] == picker.value)
    assert selected["parent_id"] == "aspirin" and selected["pharmacopoeia"] == "BP"
    assert all("Aspirin" in label and "Paracetamol" not in label for label in picker.options)
    assert _record_metadata(app)["판·발행 표기"] == selected["edition_label"]
    assert any(item.proto.url == selected["url"] for item in app.get("link_button"))


@pytest.mark.parametrize("name,source,status,has_candidates", [
    ("acetaminophen", "ClCC", "mismatch", True),
    ("PRIVATE-UNLISTED-FIXTURE", "ClCC", "unmatched", False),
    ("atorvastatin", "ClCC", "unmatched", False),
])
def test_unknown_or_conflicting_parent_remains_source_discovery_without_compound_bound_records(name, source, status, has_candidates):
    app = _assess(name, source)
    report = app.session_state["pharmacopoeial_review_export"]
    assert report["parent_binding"]["status"] == status
    assert report["records"] == [] and bool(report["name_candidate_records"]) == has_candidates
    assert all(item["record_ids"] == [] for item in report["pharmacopoeias"])
    assert all(item["limits"] is None and item["completeness"] == "not_established" for item in report["pharmacopoeias"])
    assert report["compliance_established"] is report["customer_impurity_presence_established"] is False
    assert not _record_pickers(app)
    assert "현재 구조에 연결된 공개 기록을 표시할 수 없습니다" in _text(app)
    if has_candidates:
        assert "현재 입력 구조·제형의 약전 요구사항 근거로 사용하지 않습니다" in _text(app)
    if name == "atorvastatin":
        assert report["legacy_local_references"]
        assert all(item["reference_support"] == "legacy_local_unverified" and item["parent_graph_binding"] == "not_established"
                   for item in report["legacy_local_references"])
    assert not app.success


def test_api_and_tablet_scopes_are_retained_when_dosage_form_changes_without_transferring_limits():
    app = _assess()
    old_report = copy.deepcopy(app.session_state["pharmacopoeial_review_export"])
    package = copy.deepcopy(app.session_state["evidence_package"])
    _record_pickers(app)[0].set_value("usp-apap-api").run(timeout=30)
    assert _record_metadata(app)["자료의 물질 범위"] == "원료의약품"
    next(item for item in app.selectbox if item.label == "Dosage Form").set_value("Injectable").run(timeout=30)
    assert not app.exception
    assert app.session_state["pharmacopoeial_review_export"] == old_report
    assert app.session_state["evidence_package"] == package
    assert any("제형 입력이 마지막 분석과 다릅니다" in item.value for item in app.info)
    next(button for button in app.button if button.label == "구조 신호 분석").click().run(timeout=30)
    assert not app.exception
    report = app.session_state["pharmacopoeial_review_export"]
    assert report["input"]["dosage_form"] == "Injectable"
    api = next(item for item in report["records"] if item["record_id"] == "usp-apap-api")
    tablet = next(item for item in report["records"] if item["record_id"] == "usp-apap-tablets")
    assert api["scope"] == {"material": "drug_substance", "dosage_form": "Substance / API"}
    assert tablet["scope"] == {"material": "drug_product", "dosage_form": "Tablets"}
    assert api["limits"] is tablet["limits"] is None
    assert api["requirement_status"] == tablet["requirement_status"] == "not_established"
    assert not app.success


def test_unverified_local_leads_and_actual_reaction_rule_hypotheses_remain_separate_unobserved_records():
    # The deliberately mismatched parent label produces local name leads plus
    # real ester-rule hypotheses, without evidence that either occurs in a sample.
    app = _assess("atorvastatin", "CC(=O)OCC")
    products = copy.deepcopy(app.session_state["degradants"])
    kinds = {item["origin_kind"] for item in products}
    assert kinds == {"legacy_local_reference", "reaction_prediction"}
    assert all(item["is_observed_evidence"] is False and item["formation_status"] == "Not established" for item in products)
    assert all(item["risk"] == "Review needed" for item in products)
    assert app.session_state["pharmacopoeial_review_export"]["records"] == []
    for selected, origin, prefix in (("반응 규칙 예측", "reaction_prediction", "[반응 가설]"),
                                     ("미검증 로컬 참조", "legacy_local_reference", "[미검증 참조]")):
        app.selectbox(key="degradation_origin_filter").set_value(selected).run(timeout=30)
        assert not app.exception
        options = app.selectbox(key="degradant_detail").options
        assert len(options) == len([item for item in products if item["origin_kind"] == origin])
        assert options and all(option.startswith(prefix) for option in options)
        assert "실제 생성·검출·약전 적합성 미확정" in _text(app)
    assert app.session_state["degradants"] == products
    local = next(item for item in products if item["origin_kind"] == "legacy_local_reference")
    assert local["known_match"]["parent_binding"]["graph_status"] == "mismatch"
    assert all(item["source_tier"] != "compendial" for item in local["evidence_objects"])


def test_source_json_and_narrative_export_use_fresh_bound_records_and_preserve_old_package_claims():
    app = _assess()
    original = copy.deepcopy(app.session_state["evidence_package"])
    original["pharmacopoeial_review"]["input"]["compound_name"] = "Stored incompatible source label"
    original["pharmacopoeial_review"]["compliance_established"] = True
    original["pharmacopoeial_review"]["records"][0]["limits"] = {"unsupported_maximum": 0.1}
    app.session_state["evidence_package"] = copy.deepcopy(original)
    with patch("streamlit.download_button", wraps=st.download_button) as download:
        app.run(timeout=30)
    assert not app.exception
    report = app.session_state["pharmacopoeial_review_export"]
    assert report["input"]["compound_name"] == "acetaminophen"
    assert report["input"]["input_sha256"] == hashlib.sha256(APAP.encode()).hexdigest()
    assert report["input"]["graph_fingerprint"] == app.session_state["results"]["structure_audit"]["graph_fingerprint"]
    assert report["compliance_established"] is False and all(item["limits"] is None for item in report["records"])
    assert json.loads(_download(download, "pharmacopoeial_review_download")) == report
    assert json.loads(_download(download, "structure_review_download"))["pharmacopoeial_review"] == report
    exported = app.session_state["evidence_export"]
    assert exported["pharmacopoeial_review"] == report
    assert exported["stored_pharmacopoeial_review"] == original["pharmacopoeial_review"]
    assert app.session_state["evidence_package"] == original
    narrative = next(item.value for item in app.text_area if item.label == "Narrative Preview")
    assert narrative == exported["narrative"]
    assert "not a compliance assessment" in narrative and "acceptance limits are not verified" in narrative
    assert all(record["url"] in narrative for record in report["records"])
    assert report["catalogue_version"] in narrative


def test_source_and_product_filters_preserve_sar_groups_search_origin_ntr_and_be_state():
    app = _start()
    app.text_input(key="structure_search_query").set_value("acetaminophen")
    app.button(key="sar_name_lookup").click().run(timeout=30)
    app.button(key="structure_candidate_apply").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["assessment_structure_origin"]["kind"] == "search_candidate"
    saved = _side_work(app)
    before = copy.deepcopy(app.session_state["evidence_package"])
    result = copy.deepcopy(app.session_state["results"])
    origin = copy.deepcopy(app.session_state["assessment_structure_origin"])
    search = copy.deepcopy(app.session_state["structure_search_report"])
    groups = copy.deepcopy(app.session_state["structure_review_export"]["functional_groups"])
    report = copy.deepcopy(app.session_state["pharmacopoeial_review_export"])
    products = copy.deepcopy(app.session_state["degradants"])
    for book in ("KP", "Ph.Eur.", "USP", "BP"):
        app.selectbox(key="pharmacopoeia_filter").set_value(book).run(timeout=30)
        assert not app.exception
    for kind in ("반응 규칙 예측", "미검증 로컬 참조", "전체 기록"):
        app.selectbox(key="degradation_origin_filter").set_value(kind).run(timeout=30)
        assert not app.exception
    assert app.session_state["results"] == result and app.session_state["evidence_package"] == before
    assert app.session_state["assessment_structure_origin"] == origin
    assert app.session_state["structure_search_report"] == search
    assert app.session_state["structure_review_export"]["functional_groups"] == groups
    assert app.session_state["pharmacopoeial_review_export"] == report
    assert app.session_state["degradants"] == products
    _assert_side_work_unchanged(app, saved)
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception and app.session_state["ntr_review_export"] == saved["ntr_review"]


def test_legacy_source_snapshot_is_archived_and_hidden_without_losing_ntr_or_be_work():
    app = _assess()
    saved = _side_work(app)
    legacy = copy.deepcopy(app.session_state["evidence_package"])
    legacy.pop("source_review_version")
    app.session_state["evidence_package"] = copy.deepcopy(legacy)
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["legacy_source_package"] == legacy
    assert app.session_state["results"] is None and app.session_state["evidence_package"] is None
    assert app.session_state["pharmacopoeial_review_export"] is None and app.session_state["evidence_export"] is None
    assert not any(item.key == "pharmacopoeial_review_download" for item in app.get("download_button"))
    _assert_side_work_unchanged(app, saved)


def test_rejected_new_structure_clears_the_previous_source_export_instead_of_relabeling_it():
    app = _assess()
    old = copy.deepcopy(app.session_state["pharmacopoeial_review_export"])
    app.text_area(key="smiles").set_value("ClCC trailing-name")
    next(button for button in app.button if button.label == "구조 신호 분석").click().run(timeout=30)
    assert not app.exception and app.session_state["results"]["status"] == "error"
    assert app.session_state["pharmacopoeial_review_export"] is None
    assert app.session_state["evidence_export"] is None
    assert app.session_state["evidence_package"]["pharmacopoeial_review"] != old
    assert not any(item.key == "pharmacopoeial_review_download" for item in app.get("download_button"))
