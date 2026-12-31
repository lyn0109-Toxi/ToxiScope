"""Screening polish keeps execution, descriptions and source review distinct."""
import copy
import base64
from html.parser import HTMLParser
import json
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pytest
from rdkit import Chem
from streamlit.testing.v1 import AppTest

from core import qsar
from nora.assertions import extract_assertions_from_documents
from nora.evidence import extract_document


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"
PROJECT = "SYNTHETIC-SCREENING-POLISH"
NAME = "Synthetic acetaminophen screening fixture"


class _Markup(HTMLParser):
    def __init__(self, payloads):
        super().__init__(convert_charrefs=True)
        self.nodes, self.stack = [], []
        for payload in payloads:
            self.feed(payload)
            self.stack.clear()

    def handle_starttag(self, tag, attributes):
        node = {"tag": tag, "attrs": dict(attributes), "text": []}
        self.nodes.append(node)
        if tag not in {"br", "hr", "img", "input", "meta", "link"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        for node in self.stack:
            node["text"].append(data)

    def with_class(self, name):
        return [node for node in self.nodes if name in node["attrs"].get("class", "").split()]


def _payloads(app):
    return ([item.proto.body for item in app.get("html")]
            + [str(item.value) for item in app.markdown if item.proto.allow_html])


def _markup(app):
    return _Markup(_payloads(app))


def _node_text(node):
    return " ".join("".join(node["text"]).split())


def _assert_embedded_svg_images_are_not_scripted(markup):
    prefix = "data:image/svg+xml;base64,"
    for node in markup.nodes:
        source = node["attrs"].get("src", "")
        if not source.startswith(prefix):
            continue
        vector = ET.fromstring(base64.b64decode(source[len(prefix):], validate=True))
        assert vector.tag == "{http://www.w3.org/2000/svg}svg"
        assert not any(item.tag.rsplit("}", 1)[-1].lower() in {"script", "foreignobject"} for item in vector.iter())
        assert not any(key.lower().startswith("on") for item in vector.iter() for key in item.attrib)


def _text(app):
    native = "\n".join(str(item.value) for group in
                       (app.markdown, app.caption, app.warning, app.info, app.error, app.success)
                       for item in group)
    return native + "\n" + "\n".join(_node_text(node) for node in _markup(app).nodes)


def _start():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    return app


def _assess(app=None, *, smiles=ACETAMINOPHEN, dose=500.0, name=NAME):
    app = _start() if app is None else app
    app.text_input(key='main_project_id').set_value(PROJECT)
    app.number_input(key='main_daily_dose').set_value(dose)
    app.text_input(key="compound_name_input").set_value(name)
    app.text_area(key="smiles").set_value(smiles)
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    return app


def _seed_matching_ntr(app):
    app.radio(key="workspace").set_value("Toxicity Evidence Review").run(timeout=30)
    assert not app.exception
    document = extract_document(f"Product name: {NAME}".encode(), "synthetic-project-context.txt")
    document.source_kind = "customer_evidence"
    assertions = extract_assertions_from_documents([document])
    assert assertions and all(item.review_status == "제안됨" for item in assertions)
    app.session_state["ntr_docs"] = [document]
    app.session_state["ntr_assertions"] = assertions
    app.run(timeout=30)
    assert not app.exception
    saved_documents = [item.to_dict() for item in app.session_state["ntr_docs"]]
    saved_assertions = [item.to_dict() for item in app.session_state["ntr_assertions"]]
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=30)
    assert not app.exception
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    assert not app.exception
    return saved_documents, saved_assertions


def test_acetaminophen_zero_matches_show_recorded_executed_rules_neutral_features_and_one_derived_record():
    from presentation import molecule

    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        app = _assess()
    result = app.session_state["results"]
    assert result["status"] == "review" and result["class"] == qsar.UNASSIGNED_CLASS
    assert result["expert_alerts"] == result["statistical_alerts"] == []
    inventory = result["screening_inventory"]
    assert inventory["execution_status"] == "completed"
    assert inventory["rule_count"] == inventory["executed_rule_count"] == len(qsar.ASHBY_ALERTS)
    assert inventory["ruleset_version"] == qsar.SCREENING_RULESET_VERSION
    assert all(row["execution_status"] == "completed" and row["match_count"] == 0 for row in inventory["rules"])
    markup = _markup(app)
    banner = markup.with_class("tg-result")
    assert len(banner) == 1 and f"실행 규칙 {inventory['executed_rule_count']}개 · 일치 0개" in _node_text(banner[0])
    assert "패키지 기록 1" in _node_text(banner[0])
    rows = markup.with_class("tg-rule")
    assert len(rows) == inventory["rule_count"]
    assert all("미일치 · 0" in _node_text(row) for row in rows)
    assert not markup.with_class("matched")
    assert {_node_text(node) for node in markup.with_class("tg-feature")} == {"1방향족 고리", "1아미드 결합", "1OH기"}
    assert {_node_text(node) for node in markup.with_class("tg-record")} == {"규칙 스크리닝 기록1", "미검증 로컬 기록0", "기타 기록0"}
    text = _text(app)
    assert "RDKit 구조 기술 · 독성 점수 아님" in text
    assert "앱 생성 로그는 독립된 시험 근거가 아닙니다" in text
    assert "NC=O 질소를 제외하는 조건" in text
    assert "생물학적 시험 결과 아님" in text
    assert not app.success
    assert not any(metric.value in {"Safe", "safe", "Low", "Acceptable", "ICH M7 Class 5"} for metric in app.metric)
    canonical = result["canonical_smiles"]
    parent_draws = [call for call in drawing.call_args_list if Chem.MolToSmiles(call.args[0], isomericSmiles=True) == canonical]
    assert parent_draws and all(list(call.kwargs["highlight_atoms"]) == [] for call in parent_draws)


def test_dose_change_warns_and_reanalysis_exports_correct_bound_units_and_execution_inventory():
    app = _assess()
    before = copy.deepcopy(app.session_state["results"])
    assert before["ttc_info"]["limit_ppm"] == 20.0
    app.number_input(key='main_daily_dose').set_value(250.0).run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] == before
    assert any("용량 변경" in item.value and "마지막 분석 스냅샷" in item.value for item in app.warning)
    assert any(metric.label == "입력 용량 스냅샷" and metric.value == "500 mg/day" for metric in app.metric)
    assert any(metric.label == "단위 환산값" and metric.value == "20 ppm" for metric in app.metric)
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"]["structural_context"]["package"] == {}
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=30)
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    result = app.session_state["results"]
    ttc = result["ttc_info"]
    assert ttc["daily_dose_mg"] == 250 and ttc["limit_ppm"] == 40
    assert ttc["calculation_version"] == qsar.TTC_CALCULATION_VERSION
    assert ttc["output_units"]["limit_ppm"] == "ppm (ug/g, mass fraction)"
    assert "1000" in ttc["calculation_formula"]
    assert any(metric.label == "단위 환산값" and metric.value == "40 ppm" for metric in app.metric)
    assert not any("마지막 분석 스냅샷" in item.value for item in app.warning)
    package = app.session_state["evidence_package"]
    exported = json.loads(json.dumps(package, allow_nan=False))
    assert exported["assessment"]["ttc_info"] == ttc
    assert exported["assessment"]["screening_inventory"] == result["screening_inventory"]
    narrative = next(item for item in app.text_area if str(item.key).startswith('narrative_preview:')).value
    assert "Calculated concentration at entered dose: 40 ppm" in narrative
    assert "Entered drug daily dose (snapshot): 250 mg/day" in narrative
    assert qsar.TTC_CALCULATION_VERSION in narrative
    assert any("40 µg/g (ppm)" in item.value for item in app.code)
    assert any(item.proto.label == "근거 패키지 JSON" for item in app.get("download_button"))


def test_legacy_ttc_conversion_is_reset_without_losing_valid_be_or_ntr_work():
    app = _assess()
    documents, assertions = _seed_matching_ntr(app)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    app.button(key='be_calculate').click().run(timeout=30)
    assert not app.exception
    be = copy.deepcopy(app.session_state["be_result"].to_dict())
    be_export = copy.deepcopy(app.session_state["be_export"])
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    legacy = copy.deepcopy(app.session_state["results"])
    legacy["ttc_info"] = {"limit_ug_day": 10, "limit_ppm": 0.02, "duration_days": 3650, "daily_dose_mg": 500}
    package = copy.deepcopy(app.session_state["evidence_package"])
    package["assessment"] = legacy
    package["narrative"] = "Legacy invalid conversion: 0.02 ppm"
    app.session_state["results"] = legacy
    app.session_state["evidence_package"] = package
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] is None and app.session_state["evidence_package"] is None
    assert app.session_state["legacy_source_package"] == package
    assert app.session_state["pharmacopoeial_review_export"] is None
    assert any("이전 구조 결과를 현재 화면에서 제외했습니다" in item.value for item in app.info)
    assert not any(metric.label == "단위 환산값" for metric in app.metric)
    assert not any(item.proto.label == "근거 패키지 JSON" for item in app.get("download_button"))
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == documents
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == assertions
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    assert not app.exception
    assert app.session_state["be_result"].to_dict() == be
    assert app.session_state["be_export"] == be_export


def test_next_review_action_opens_matching_context_without_reloading_or_reapproving_sources():
    app = _assess()
    documents, assertions = _seed_matching_ntr(app)
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.radio(key="workspace").value == "Toxicity Evidence Review"
    assert app.text_input(key="ntr_compound_name").value == NAME
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == documents
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == assertions
    export = app.session_state["ntr_review_export"]
    assert export["structural_context"]["project_id"] == PROJECT
    assert export["structural_context"]["compound_name"] == NAME
    assert export["structural_context"]["package"]["assessment"]["canonical_smiles"] == qsar.canonicalize_smiles(ACETAMINOPHEN)
    assert export["assertions"] == assertions and export["documents"] == documents
    assert export["result"] is None


@pytest.mark.parametrize("field,value", [("smiles", "ClCC"), ("smiles", "invalid-smiles"), ("compound_name_input", "Pending candidate edit")])
def test_next_review_action_captures_same_event_dirty_input_and_excludes_old_snapshot(field, value):
    app = _assess()
    before = copy.deepcopy(app.session_state["results"])
    widget = app.text_area(key=field) if field == "smiles" else app.text_input(key=field)
    widget.set_value(value)  # Deliberately no intermediate rerun before the action.
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"]["structural_context"]["package"] == {}
    assert app.session_state["results"] == before
    if field == "smiles":
        assert app.session_state["workbench_smiles"] == value
        assert app.text_input(key="ntr_compound_name").value == NAME
    else:
        assert app.session_state["workbench_compound_name"] == value
        assert app.text_input(key="ntr_compound_name").value == value


def test_missing_execution_inventory_archives_snapshot_without_inferred_rules_or_losing_independent_work():
    app = _assess()
    documents, assertions = _seed_matching_ntr(app)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    app.button(key='be_calculate').click().run(timeout=30)
    assert not app.exception
    be_instance = app.session_state["be_result"]
    be_payload = copy.deepcopy(be_instance.to_dict())
    be_export = copy.deepcopy(app.session_state["be_export"])
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    result = copy.deepcopy(app.session_state["results"])
    result.pop("screening_inventory")
    package = copy.deepcopy(app.session_state["evidence_package"])
    package["assessment"] = result
    app.session_state["results"] = result
    app.session_state["evidence_package"] = package
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
    assert app.session_state["legacy_source_package"] == package
    assert app.session_state["evidence_export"] is None
    assert app.session_state["structure_review_export"] is None
    assert app.session_state["pharmacopoeial_review_export"] is None
    assert app.session_state["impurity_inventory_export"] is None
    assert any("이전 구조 결과를 현재 화면에서 제외했습니다" in item.value for item in app.info)
    assert f"실행 규칙 {len(qsar.ASHBY_ALERTS)}개" not in _text(app)
    assert not _markup(app).with_class("tg-rule")
    assert not any(item.proto.label == "근거 패키지 JSON" for item in app.get("download_button"))
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == documents
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == assertions
    assert app.session_state["be_result"] is be_instance
    assert app.session_state["be_result"].to_dict() == be_payload
    assert app.session_state["be_export"] == be_export
    assert not app.success


def test_failed_rule_is_displayed_as_incomplete_not_an_unmatched_completed_rule():
    broken = dict(qsar.ASHBY_ALERTS["Nitro Group"], smarts="[")
    with patch.dict(qsar.ASHBY_ALERTS, {"Nitro Group": broken}):
        app = _assess()
    inventory = app.session_state["results"]["screening_inventory"]
    assert inventory["rule_count"] == len(qsar.ASHBY_ALERTS)
    assert inventory["executed_rule_count"] == inventory["rule_count"] - 1
    text = _text(app)
    assert f"규칙 실행 {inventory['executed_rule_count']}/{inventory['rule_count']}개 · 추가 확인 필요" in text
    assert "실행 오류" in text and f"실행 규칙 {inventory['rule_count']}개 · 일치 0개" not in text
    assert not app.success


def test_malicious_compound_name_is_preserved_as_data_and_not_injected_into_svg_or_html():
    hostile = '<svg onload="alert(1)"><script>alert(2)</script></svg> & candidate'
    app = _assess(name=hostile)
    assert app.text_input(key="compound_name_input").value == hostile
    assert app.session_state["assessment_compound_name"] == hostile
    markup = _markup(app)
    assert not any(node["tag"].lower() == "script" for node in markup.nodes)
    assert not any(key.lower().startswith("on") for node in markup.nodes for key in node["attrs"])
    icons = markup.with_class("tg-icon")
    assert icons and all(node["attrs"].get("aria-hidden") == "true" for node in icons)
    _assert_embedded_svg_images_are_not_scripted(markup)


def test_dynamic_icon_headings_escape_labels_without_creating_svg_event_handlers():
    hostile = '<svg onload="alert(1)"><script>alert(2)</script></svg> & title'
    app = AppTest.from_string("""
import streamlit as st
from presentation.icons import icon_heading, note
icon_heading(st.session_state['hostile_label'], 'molecule')
note(st.session_state['hostile_label'], 'info')
""")
    app.session_state["hostile_label"] = hostile
    app.run(timeout=30)
    assert not app.exception
    markup = _markup(app)
    assert any(hostile in _node_text(node) for node in markup.with_class("tg-section-title"))
    assert not any(node["tag"].lower() == "script" for node in markup.nodes)
    assert not any(key.lower().startswith("on") for node in markup.nodes for key in node["attrs"])
    assert all("&lt;svg" in payload and "&lt;script" in payload for payload in _payloads(app))
    _assert_embedded_svg_images_are_not_scripted(markup)
