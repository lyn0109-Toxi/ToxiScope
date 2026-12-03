"""Public-source review UI keeps source discovery separate from requirements."""
import base64
from copy import deepcopy
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.pharmacopoeia import build_pharmacopoeial_review


ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"


def _script():
    import streamlit as st
    from presentation.pharmacopoeia import render_pharmacopoeial_review

    st.session_state["rendered_return"] = render_pharmacopoeial_review(
        st.session_state.get("review"), key_prefix="synthetic-compendial")


def _app(report):
    app = AppTest.from_function(_script)
    app.session_state["review"] = report
    app.session_state["foreign_analysis"] = {"keep": "independent review state"}
    with patch("requests.get", side_effect=AssertionError("No external calls allowed")) as network:
        app.run(timeout=30)
    assert not app.exception
    assert network.call_count == 0
    return app


def _text(app):
    return "\n".join(str(item.value) for elements in
        (app.markdown, app.caption, app.info, app.warning, app.error, app.success)
        for item in elements)


def _links(app, label=None):
    return [item.proto.url for item in app.get("link_button") if label is None or item.proto.label == label]


def _record_selector(app):
    return next(item for item in app.selectbox if item.key and item.key.startswith("pharmacopoeia_record:"))


def _metadata(app):
    rows = {}
    for frame in app.dataframe:
        if {"항목", "자료 범위"} <= set(frame.value.columns):
            rows.update(dict(zip(frame.value["항목"], frame.value["자료 범위"])))
    return rows


def test_real_report_has_four_scoped_source_cards_and_original_selected_url():
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN, dosage_form="Tablets")
    before = deepcopy(report)
    app = _app(report)
    text = _text(app)
    for identifier in ("USP", "Ph.Eur.", "BP", "KP"):
        assert "**" + identifier + "**" in text
    assert "공개 기록 · 3건" in text
    assert "공개 기록 · 2건" in text
    assert "공개 기록 · 1건" in text
    assert "공개 기록 · 0건" in text
    assert "품목별 공개 기록 미적재" in text
    assert "불순물 수·전체 요구사항 수·위험 점수가 아닙니다" in text
    assert "각조 원문·수치 기준·망라성·적합성 미확정" in text
    assert _links(app, "출처 원문 열기") == [report["records"][0]["url"]]
    assert app.session_state["rendered_return"] is None
    assert app.session_state["foreign_analysis"] == {"keep": "independent review state"}
    assert not app.success and not app.metric
    assert report == before


def test_stable_record_filter_shows_actual_product_edition_and_preview_scope():
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)
    app = _app(report)
    app.selectbox(key="pharmacopoeia_filter").set_value("BP").run(timeout=30)
    assert not app.exception
    assert _record_selector(app).value == "bp-apap-tablets-example"
    record = next(item for item in report["records"] if item["record_id"] == "bp-apap-tablets-example")
    assert _links(app, "출처 원문 열기") == [record["url"]]
    assert "preview=true" in record["url"]
    metadata = _metadata(app)
    assert metadata["자료의 물질 범위"] == "완제의약품"
    assert metadata["자료의 제형 범위"] == record["scope"]["dosage_form"]
    assert metadata["판·발행 표기"] == record["edition_label"]
    assert metadata["인용 연도"] == (str(record["citation_year"]) if record["citation_year"] is not None else "미기록")
    assert metadata["접근 범위 기록"] == "public_analytical_example"
    assert metadata["각조 원문"] == "미검토"
    assert metadata["수치 기준"] == "미적재 · 이 자료에서 확정하지 않음"
    items = next(frame.value for frame in app.dataframe if "출처 표기" in frame.value.columns)
    assert items["출처 표기"].tolist() == ["Impurity K"]
    assert items["언급의 역할"].tolist() == ["분석 예시의 피크 표기"]
    assert items["화학적 이름 기록"].tolist() == ["미확정"]
    assert not app.get("image")
    assert not any(item.label == "명칭 연결 참고 구조" for item in app.expander)


def test_kp_notice_is_general_guidance_not_compound_coverage_or_absence():
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)
    app = _app(report)
    app.selectbox(key="pharmacopoeia_filter").set_value("KP").run(timeout=30)
    assert not app.exception
    assert not any(item.key and item.key.startswith("pharmacopoeia_record:") for item in app.selectbox)
    assert not _links(app, "출처 원문 열기")
    assert "약전 미수재나 불순물 부재를 뜻하지 않습니다" in _text(app)
    assert "품목별 KP 요구사항 확인이 아닙니다" in _text(app)
    assert _links(app, "일반 공고 원문") == [report["authority_sources"][0]["url"]]
    assert not app.get("image")


def test_graph_only_binding_keeps_name_confirmation_separate():
    report = build_pharmacopoeial_review("Synthetic private project label", ACETAMINOPHEN)
    assert report["parent_binding"]["status"] == "graph_only"
    app = _app(report)
    assert "등록 구조 연결 · 입력명 별도 확인" in _text(app)
    assert "실물 동일성 검증 아님" in _text(app)
    assert len(_record_selector(app).options) == len(report["records"])


@pytest.mark.parametrize("name,smiles,status", [
    ("acetaminophen", None, "name_only"),
    ("acetaminophen", "CCO", "mismatch"),
])
def test_name_only_or_conflicting_sources_stay_unbound(name, smiles, status):
    report = build_pharmacopoeial_review(name, smiles)
    assert report["parent_binding"]["status"] == status
    app = _app(report)
    assert not any(item.key and item.key.startswith("pharmacopoeia_record:") for item in app.selectbox)
    assert not _links(app, "출처 원문 열기")
    assert any(item.label == "이름 후보 자료 · 구조 미연결" and item.proto.expanded is False for item in app.expander)
    assert "현재 입력 구조·제형의 약전 요구사항 근거로 사용하지 않습니다" in _text(app)
    assert any(item.proto.label.startswith("이름 후보 원문") for item in app.get("link_button"))
    assert not any("출처 표기" in frame.value.columns for frame in app.dataframe)
    assert not app.get("image")


def test_accidentally_retained_bound_records_are_withheld_after_a_mismatch():
    report = build_pharmacopoeial_review("acetaminophen", "CCO")
    report["records"] = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)["records"]
    app = _app(report)
    assert "이름·구조 불일치" in _text(app)
    assert "현재 물질 자료는 표시하지 않았습니다" in _text(app)
    assert not _links(app, "출처 원문 열기")
    assert not any(item.key and item.key.startswith("pharmacopoeia_record:") for item in app.selectbox)


def test_changing_filter_or_parent_does_not_leak_old_record_details():
    app = _app(build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN))
    _record_selector(app).set_value("usp-apap-api").run(timeout=30)
    app.selectbox(key="pharmacopoeia_filter").set_value("BP").run(timeout=30)
    assert _record_selector(app).value == "bp-apap-tablets-example"
    app.session_state["review"] = build_pharmacopoeial_review("Unknown synthetic candidate", "CCC")
    app.run(timeout=30)
    assert not app.exception
    assert not _links(app, "출처 원문 열기")
    assert not any(item.key and item.key.startswith("pharmacopoeia_record:") for item in app.selectbox)
    assert not app.get("image")
    assert app.session_state["pharmacopoeia_record"] is None
    assert "불순물 부재를 뜻하지 않습니다" in _text(app)


def test_record_widget_revision_changes_with_scope_and_options_but_not_idle_reruns():
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)
    app = _app(report)
    first_key = _record_selector(app).key
    assert first_key.startswith("pharmacopoeia_record:synthetic-compendial:")
    app.run(timeout=30)
    assert not app.exception
    assert _record_selector(app).key == first_key
    app.selectbox(key="pharmacopoeia_filter").set_value("Ph.Eur.").run(timeout=30)
    assert not app.exception
    changed_key = _record_selector(app).key
    assert changed_key != first_key
    assert all(option.startswith("Ph.Eur. · ") for option in _record_selector(app).options)
    assert app.session_state["pharmacopoeia_record"] == _record_selector(app).value
    app.run(timeout=30)
    assert _record_selector(app).key == changed_key
    updated = deepcopy(report)
    next(record for record in updated["records"] if record["record_id"] == _record_selector(app).value)["title"] += " — updated display title"
    app.session_state["review"] = updated
    app.run(timeout=30)
    assert not app.exception
    assert _record_selector(app).key != changed_key
    assert any("updated display title" in option for option in _record_selector(app).options)


def test_record_widget_revision_includes_parent_name_context():
    app = _app(build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN))
    original_key = _record_selector(app).key
    app.session_state["review"] = build_pharmacopoeial_review("paracetamol", ACETAMINOPHEN)
    app.run(timeout=30)
    assert not app.exception
    assert _record_selector(app).key != original_key


def test_reference_structure_is_separate_unhighlighted_and_only_explicitly_named():
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)
    app = _app(report)
    assert any(item.label == "명칭 연결 참고 구조" and item.proto.expanded is False for item in app.expander)
    assert "약전 표준품·고객 시료의 동일성·검출 확인 아님" in _text(app)
    assert len(app.get("image")) == 1
    image = app.get("image")[0].proto.imgs[0]
    svg = base64.b64decode(image.url.split(",", 1)[1]).decode()
    assert "No atom highlights" in svg
    assert "Nc1ccc(O)cc1" in svg
    named = report["records"][0]["impurities"][0]["reference_structure"]
    assert _links(app, "참고 구조 출처") == [named["source_url"]]
    assert named["checked_on"] in _text(app)


@pytest.mark.parametrize("mutate", [
    lambda report: report.update(schema="unsupported-review.v0"),
    lambda report: report.update(compliance_established=True),
    lambda report: report.update(monograph_fulltext_reviewed=True),
    lambda report: report.update(completeness="complete"),
    lambda report: report["parent_binding"].update(status=[]),
    lambda report: report["parent_binding"].update(identity_verified=True),
    lambda report: report["pharmacopoeias"][0].update(coverage_status="compliant"),
    lambda report: report["pharmacopoeias"][0].update(record_ids=[[]]),
    lambda report: report["records"][0].update(limits={"impurity": "0.05%"}),
    lambda report: report["records"][0].update(requirement_status="established"),
    lambda report: report["records"][0].update(url="javascript:alert(1)"),
    lambda report: report["records"][0].update(source_kind="validated_experimental_assay"),
    lambda report: report["records"][0]["scope"].update(material="all_products"),
])
def test_malformed_or_overstated_records_do_not_become_requirements(mutate):
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)
    mutate(report)
    app = _app(report)
    assert "약전 자료 기록 미확인" in _text(app)
    assert not app.selectbox
    assert not _links(app)
    assert "0.05%" not in _text(app)
    assert not app.success


@pytest.mark.parametrize("report", [None, {}, [], "missing"])
def test_absent_review_is_explicitly_unknown_not_four_zero_or_compliant_cards(report):
    app = _app(report)
    assert "약전 자료 기록 미확인" in _text(app)
    assert not app.selectbox and not app.metric and not _links(app)
    assert not app.success


def test_unsafe_portal_or_reference_link_is_not_rendered():
    report = build_pharmacopoeial_review("acetaminophen", ACETAMINOPHEN)
    report["pharmacopoeias"][0]["official_portal_url"] = "javascript:alert(1)"
    report["records"][0]["impurities"][0]["reference_structure"]["source_url"] = "https://username:password@example.org/reference"
    app = _app(report)
    assert "공식 포털 주소 미기록" in _text(app)
    assert all(url.startswith(("https://", "http://")) and "username:password" not in url for url in _links(app))
    assert not app.get("image")


def test_non_utf8_input_context_remains_readable_as_raw_json_without_crashing():
    report = build_pharmacopoeial_review("Unknown synthetic candidate", "CCC")
    report["input"]["compound_name"] = "broken-\ud800"
    app = _app(report)
    assert not app.exception
    assert "연결된 공개 기록 미확인" in _text(app)
