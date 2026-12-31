"""Regression coverage for the screening labels shown in the local app."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def _assess(smiles):
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    app.text_input(key='compound_name_input').set_value("Screening regression")
    app.text_area(key="smiles").set_value(smiles)
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    return app


def _visible_text(app):
    kinds = (app.markdown, app.caption, app.info, app.warning, app.error, app.success, app.text_area)
    return "\n".join(str(element.value) for elements in kinds for element in elements)


def test_no_alert_ui_requires_review_without_safe_or_negative_calls():
    app = _assess("CC(=O)OC1=CC=CC=C1C(=O)O")
    assert app.session_state["results"]["status"] == "review"
    assert app.session_state["results"]["statistical_model"]["run_status"] == "not_performed"
    assert app.session_state["results"]["statistical_model"]["prediction"] == "undetermined"
    text = _visible_text(app)
    assert "does not establish safety" in text
    assert "로컬 VEGA Ames kNN 모델은 별도 요청 시 실행합니다" in text
    assert "학습된 통계 모델은 구현되어 있지 않습니다" not in text
    assert "Validated through Harness" not in text
    assert app.session_state["results"]["class"] == "Not assigned (expert review required)"
    review = app.session_state["evidence_export"]["intake_classification_review"]
    assert review["classification"]["candidate_class"] is None
    assert review["classification"]["final_class"] is None
    assert "Concordant negative" not in text
    assert not any("No " in item.value and "alert" in item.value for item in app.success)
    assert any(m.label == "로컬 QSAR 모델" and m.value == "미수행" for m in app.metric)
    model_button = app.button(key="sar_run_qsar_model")
    assert model_button.label == "QSAR 모델 실행" and not model_button.disabled


def test_rule_match_ui_has_atom_mapping_and_no_probability():
    app = _assess("c1ccc(cc1)[N+](=O)[O-]")
    assert app.session_state["results"]["status"] == "alert"
    assert app.session_state["results"]["expert_alerts"][0]["matched_atoms"]
    text = _visible_text(app)
    assert "Nitro Group" in text
    assert "Probability:" not in text
    assert "estimated probability" not in text
    assert "QSAR Dual-Method" not in text
    assert "No statistical fragment alert identified" not in text


def test_quarantined_historical_dossier_is_excluded_and_visibly_explained():
    app = _assess("Nc1ccccc1")
    assert app.session_state["results"]["status"] == "alert"
    text = _visible_text(app)
    assert not app.session_state["results"]["historical_evidence"]
    assert app.session_state["results"]["source_quality_issues"]
    assert "물질·출처 연결 오류가 확인된 로컬 기록" in text
    assert "제외는 음성 결과나 안전 판정이 아닙니다" in text
    assert "Confirmed in historical toxicology studies" not in text
    assert "Class 2" not in text


def test_invalid_smiles_ui_reports_error_without_crashing():
    app = _assess("not-a-smiles")
    assert app.session_state["results"]["status"] == "error"
    assert any(app.session_state["results"]["message"] in item.value for item in app.error)


def test_legacy_cached_screen_is_cleared_without_clearing_other_workspaces():
    app = AppTest.from_file(APP).run(timeout=30)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    app.button(key='be_calculate').click().run(timeout=30)
    assert not app.exception
    be_result = app.session_state["be_result"]
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    app.session_state["results"] = {"status": "safe", "class": "ICH M7 Class 5"}
    app.session_state["evidence_package"] = {"assessment": {"old_probability": 0.82}}
    app.session_state["degradants"] = [{"status": "safe"}]
    app.session_state["known_impurities"] = [{"class": 5}]
    app.session_state["ntr_docs"] = ["Existing NTR document state"]
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
    assert app.session_state["legacy_source_package"] == {"assessment": {"old_probability": 0.82}}
    assert app.session_state["pharmacopoeial_review_export"] is None
    assert app.session_state["degradants"] == []
    assert app.session_state["known_impurities"] == []
    assert app.session_state["ntr_docs"] == ["Existing NTR document state"]
    assert app.session_state["be_result"].f2 == be_result.f2
    assert any("이전 구조 결과를 현재 화면에서 제외했습니다" in item.value for item in app.info)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    assert not app.exception
    assert any(m.label == "f2 · 기술 통계" and float(m.value) == be_result.f2 for m in app.metric)
    assert any(b.key == 'be_calculate' for b in app.button)


def test_orphaned_legacy_package_is_cleared_before_ntr_context_export():
    app = AppTest.from_file(APP)
    app.session_state["results"] = None
    app.session_state["evidence_package"] = {"assessment": {"status": "safe", "statistical_alerts": [{"probability": 0.82}]}}
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["evidence_package"] is None
