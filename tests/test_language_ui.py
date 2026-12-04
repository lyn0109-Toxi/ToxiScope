"""Locale changes alter presentation while preserving canonical widget/data state."""
import copy
from html.parser import HTMLParser
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pandas as pd
import pytest
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from core.bioequivalence import DEFAULT_DISSOLUTION_PROFILE
from nora.evidence import EvidenceAssertion, extract_document


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


WIDGET_SCRIPT = """
import pandas as pd
import streamlit as st

lang = st.radio('Language', ['ko', 'en'], key='ui_language')
def label(ko, en):
    return en if lang == 'en' else ko
st.text_input(label('프로젝트', 'Project'), value='initial', key='project')
st.text_area(label('원문', 'Original quote'), value='', key='quote')
st.number_input(label('용량', 'Dose'), value=10.0, key='dose')
st.selectbox(label('자료 구분', 'Evidence type'), ['observation', 'prediction'],
    format_func=lambda value: label({'observation':'관찰','prediction':'예측'}[value], value), key='kind')
st.segmented_control(label('분석 보기', 'Analysis view'), ['signal', 'dissolution'], default='signal',
    format_func=lambda value: label({'signal':'구조 신호','dissolution':'용출 비교'}[value], value), key='view')
st.checkbox(label('외부 전송 허용', 'Allow external transmission'), key='consent')
st.toggle(label('원자 번호', 'Atom indices'), key='indices')
st.multiselect(label('선택 범위', 'Selected scopes'), ['a', 'b', 'c'], key='scopes',
    format_func=lambda value: label('범위 ' + value, 'Scope ' + value))
st.file_uploader(label('자료 파일', 'Evidence file'), type=['txt'], accept_multiple_files=True, key='files')
if 'editor_base' not in st.session_state:
    st.session_state['editor_base'] = pd.DataFrame({'value':[1.0, 2.0], 'review_status':['제안됨', '거절']})
edited = st.data_editor(st.session_state['editor_base'],
    key='editor', alt=label('원본 자료', 'Original data'),
    column_config={
        'value': st.column_config.NumberColumn(label('값', 'Value')),
        'review_status': st.column_config.SelectboxColumn(label('검토 상태', 'Review status'),
            options=['제안됨', '승인', '거절'],
            format_func=lambda value: label(value, {'제안됨':'Proposed','승인':'Approved','거절':'Rejected'}[value]))})
st.session_state['edited_result'] = edited.to_dict('records')
st.session_state['editor_base'] = edited
"""


def test_keyed_widgets_and_editor_deltas_survive_translated_labels_and_option_display_names():
    app = AppTest.from_string(WIDGET_SCRIPT).run(timeout=30)
    assert not app.exception
    quote = '고객 원문: do not translate this quote — 17.5 µg/mL'
    app.text_input(key='project').set_value('SYNTHETIC-민감값')
    app.text_area(key='quote').set_value(quote)
    app.number_input(key='dose').set_value(123.45)
    app.selectbox(key='kind').set_value('prediction')
    app.segmented_control(key='view').set_value('dissolution')
    app.checkbox(key='consent').set_value(True)
    app.toggle(key='indices').set_value(True)
    app.multiselect(key='scopes').set_value(['b', 'c']).run(timeout=30)
    assert not app.exception
    app.session_state['editor'] = {
        'edited_rows': {0: {'value': 7.5, 'review_status': '승인'}},
        'added_rows': [], 'deleted_rows': [],
    }
    app.run(timeout=30)
    assert app.session_state['edited_result'][0] == {'value': 7.5, 'review_status': '승인'}
    # The real BE/NTR editors commit values to canonical model state. AppTest
    # 1.65 does not replay a backend-seeded editor delta on a later rerun, so
    # verify the committed data survives a plain rerun before testing locales.
    app.run(timeout=30)
    assert app.session_state['edited_result'][0] == {'value': 7.5, 'review_status': '승인'}
    uploader_id = app.get('file_uploader')[0].proto.id
    editor_id = app.dataframe[0].proto.id
    for lang in ('en', 'ko', 'en'):
        app.radio(key='ui_language').set_value(lang).run(timeout=30)
        assert not app.exception
        assert app.text_input(key='project').value == 'SYNTHETIC-민감값'
        assert app.text_area(key='quote').value == quote
        assert app.number_input(key='dose').value == 123.45
        assert app.selectbox(key='kind').value == 'prediction'
        assert app.segmented_control(key='view').value == 'dissolution'
        assert app.checkbox(key='consent').value and app.toggle(key='indices').value
        assert app.multiselect(key='scopes').value == ['b', 'c']
        assert app.get('file_uploader')[0].proto.id == uploader_id
        assert app.dataframe[0].proto.id == editor_id
        assert app.session_state['edited_result'][0] == {'value': 7.5, 'review_status': '승인'}


def _switch(app, locale):
    app.radio(key="ui_language").set_value(locale).run(timeout=45)
    assert not app.exception
    assert app.radio(key="ui_language").value == locale
    # Later widget/download reruns must not restore a stale formatted option.
    for _ in range(2):
        app.run(timeout=45)
        assert not app.exception and app.radio(key="ui_language").value == locale


def _prefixed(app, widget, prefix):
    return next(item for item in getattr(app, widget) if str(item.key).startswith(prefix))


def _text(app):
    return "\n".join(str(item.value) for collection in
                     (app.markdown, app.caption, app.info, app.warning, app.error) for item in collection) + "\n" + \
        "\n".join(item.proto.body for item in app.get("html"))


def _assay_tiles(app):
    class Tiles(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.tiles: dict[str, dict[str, Any]] = {}
            self.active: dict[str, Any] | None = None

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "article" and attrs.get("data-study-id"):
                identifier = attrs["data-study-id"]
                assert identifier not in self.tiles
                self.active = {"attrs": attrs, "text": []}
                self.tiles[identifier] = self.active

        def handle_data(self, data):
            if self.active is not None:
                self.active["text"].append(data)

        def handle_endtag(self, tag):
            if tag == "article":
                self.active = None

    parser = Tiles()
    for item in app.get("html"):
        parser.feed(item.proto.body)
    return {identifier: {"attrs": tile["attrs"], "text": " ".join(" ".join(tile["text"]).split())}
            for identifier, tile in parser.tiles.items()}


def _download_capture(monkeypatch):
    # Capture both module-level buttons and column-bound buttons while still
    # executing the real widget. The data bytes, rather than translated labels,
    # are the contract of the public exports.
    import streamlit as st
    latest = {}
    module_original, class_original = st.download_button, DeltaGenerator.download_button

    def record(data, file_name):
        if file_name:
            latest[file_name] = data

    def module_button(label, data, file_name=None, *args, **kwargs):
        record(data, file_name)
        return module_original(label, data, file_name, *args, **kwargs)

    def bound_button(self, label, data, file_name=None, *args, **kwargs):
        record(data, file_name)
        return class_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_button)
    monkeypatch.setattr(DeltaGenerator, "download_button", bound_button)
    return latest


def _named_assessment():
    app = AppTest.from_file(APP).run(timeout=45)
    assert not app.exception and app.radio(key="ui_language").value == "ko"
    app.text_input(key="main_project_id").set_value("SYNTHETIC-언어-TEST")
    app.text_input(key="main_analyst").set_value("검토자 · source reviewer")
    app.selectbox(key="main_development_stage").set_value("Phase 2/3")
    app.selectbox(key="main_submission_path").set_value("IND")
    app.selectbox(key="main_user_role").set_value("CMC / Analytical")
    app.selectbox(key="main_dosage_form").set_value("Injectable")
    app.text_input(key="main_reference_product").set_value("Customer {reference} 원문")
    app.number_input(key="main_daily_dose").set_value(500.0)
    app.text_input(key="structure_search_query").set_value("acetaminophen")
    app.button(key="sar_name_lookup").click().run(timeout=45)
    assert not app.exception
    app.button(key="structure_candidate_apply").click().run(timeout=45)
    assert not app.exception
    assert app.session_state["evidence_package"]["structure_origin"]["kind"] == "search_candidate"
    return app


def test_real_structure_impurity_source_and_exact_exports_survive_korean_english_cycles(monkeypatch):
    downloads = _download_capture(monkeypatch)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Locale tests must stay offline")) as network:
        app = _named_assessment()
        app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=45)
        app.selectbox(key="functional_group_selection").set_value("phenol").run(timeout=45)
        consent = _prefixed(app, "checkbox", "structure_external_consent:")
        consent.set_value(True).run(timeout=45)  # Consent changes do not send a request.
        inventory = app.session_state["impurity_inventory_export"]
        row = next(row for row in inventory["rows"]
                   if any(study["study_id"] == "4ap-nihs-bacterial" for study in row["genotoxicity"]["studies"]))
        _prefixed(app, "selectbox", "impurity_row:").set_value(row["row_id"]).run(timeout=45)
        _prefixed(app, "selectbox", "impurity_study:").set_value("4ap-sccs-mouse-micronucleus").run(timeout=45)
        app.selectbox(key="pharmacopoeia_filter").set_value("USP").run(timeout=45)
        record = _prefixed(app, "selectbox", "pharmacopoeia_record:")
        # Select an actual nondefault source record using canonical IDs.
        source_ids = [record["record_id"] for record in app.session_state["pharmacopoeial_review_export"]["records"]
                      if record["pharmacopoeia"] == "USP"]
        record.set_value(source_ids[-1]).run(timeout=45)
        assert not app.exception
        values = {key: app.session_state[key] for key in (
            "main_project_id", "main_analyst", "main_development_stage", "main_submission_path",
            "main_user_role", "main_dosage_form", "main_reference_product", "main_daily_dose",
            "compound_name_input", "smiles", "functional_group_selection", "pharmacopoeia_record",
            "structure_search_query", "structure_search_type", consent.key)}
        raw_keys = ("results", "evidence_package", "identity", "structure_input_origin", "assessment_structure_origin",
                    "structure_review_export", "evidence_export", "impurity_inventory_export", "pharmacopoeial_review_export",
                    "structure_search_report")
        raw = {key: copy.deepcopy(app.session_state[key]) for key in raw_keys}
        snapshot_files = {name: data for name, data in downloads.items() if name.endswith((".json", ".txt"))}
        assert {"toxiguard-evidence.json", "toxiguard-review.txt"} <= snapshot_files.keys()
        narrative = _prefixed(app, "text_area", "narrative_preview:")
        narrative_key, narrative_text = narrative.key, narrative.value
        impurity_key = _prefixed(app, "selectbox", "impurity_row:").key
        study_key = _prefixed(app, "selectbox", "impurity_study:").key
        source_key = _prefixed(app, "selectbox", "pharmacopoeia_record:").key
        for locale in ("en", "ko", "en"):
            downloads.clear()
            _switch(app, locale)
            assert {key: app.session_state[key] for key in values} == values
            assert {key: app.session_state[key] for key in raw_keys} == raw
            assert _prefixed(app, "selectbox", "impurity_row:").key == impurity_key
            assert _prefixed(app, "selectbox", "impurity_row:").value == row["row_id"]
            assert _prefixed(app, "selectbox", "impurity_study:").key == study_key
            assert _prefixed(app, "selectbox", "impurity_study:").value == "4ap-sccs-mouse-micronucleus"
            assert _prefixed(app, "selectbox", "pharmacopoeia_record:").key == source_key
            assert app.text_area(key=narrative_key).value == narrative_text
            assert {name: downloads[name] for name in snapshot_files} == snapshot_files
            tiles = _assay_tiles(app)
            bacterial, chromosome = tiles["4ap-nihs-bacterial"], tiles["4ap-nihs-chl-aberration"]
            assert bacterial["attrs"]["data-reported-result"] == "negative"
            assert chromosome["attrs"]["data-reported-result"] == "positive"
            assert bacterial["attrs"]["data-endpoint"] == "bacterial_reverse_mutation"
            assert chromosome["attrs"]["data-endpoint"] == "chromosomal_aberration"
            if locale == "en":
                assert app.text_input(key="main_project_id").label == "Project ID"
                assert app.button(key="sar_run_assessment").label == "Screen structural rules"
                assert "Impurities · names, structures and evidence" in _text(app)
                assert "No increase in reverse mutations was reported for the tested strains and conditions." in bacterial["text"]
                assert "Bacterial reverse-mutation assay" in bacterial["text"]
                assert "Reported negative" in bacterial["text"] and "Reported positive" in chromosome["text"]
                assert "Structural chromosomal aberrations increased without S9" in chromosome["text"]
                assert "not dose-dependent" in chromosome["text"]
                assert "170, 250, 500 mg/kg bw" in tiles["4ap-sccs-mouse-micronucleus"]["text"]
                assert "Structure unknown" in _text(app)
                assert "Descriptive functional groups" in _text(app)
            else:
                assert app.text_input(key="main_project_id").label == "프로젝트 ID"
                assert "해당 균주·조건에서 복귀돌연변이 증가가 보고되지 않았습니다." in bacterial["text"]
        assert network.call_count == 0


def test_real_dissolution_editor_numeric_result_and_download_are_locale_invariant(monkeypatch):
    downloads = _download_capture(monkeypatch)
    app = AppTest.from_file(APP).run(timeout=45)
    app.text_input(key="main_project_id").set_value("SYNTHETIC-용출")
    app.number_input(key="main_daily_dose").set_value(123.5)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
    profile = DEFAULT_DISSOLUTION_PROFILE.copy()
    profile["Test Mean (%)"] = [12.0, 31.0, 54.0, 70.0, 82.0, 89.0][:len(profile)]
    app.session_state["be_profile"] = profile
    app.run(timeout=45)
    app.number_input(key="be_simulation_runs").set_value(137)
    app.number_input(key="be_seed").set_value(271)
    app.button(key="be_calculate").click().run(timeout=45)
    assert not app.exception and app.session_state["be_result"] is not None
    result = app.session_state["be_result"]
    payload, export = copy.deepcopy(result.to_dict()), copy.deepcopy(app.session_state["be_export"])
    assert payload["clinical_be_established"] is False and payload["regulatory_acceptance"] == "Not established"
    editor_key = next(item.proto.id.split("-be_profile_editor:", 1)[1] for item in app.dataframe if "be_profile_editor:" in item.proto.id)
    original_file = downloads["toxiscope-dissolution-review.json"]
    for locale in ("en", "ko", "en"):
        downloads.clear()
        _switch(app, locale)
        assert app.session_state["be_result"] is result
        assert result.to_dict() == payload and app.session_state["be_export"] == export
        pd.testing.assert_frame_equal(app.session_state["be_profile"], profile)
        assert app.number_input(key="be_seed").value == 271
        assert app.number_input(key="be_simulation_runs").value == 137
        assert app.number_input(key="main_daily_dose").value == 123.5
        assert next(item.proto.id.split("-be_profile_editor:", 1)[1] for item in app.dataframe if "be_profile_editor:" in item.proto.id) == editor_key
        assert downloads["toxiscope-dissolution-review.json"] == original_file
        if locale == "en":
            assert app.button(key="be_calculate").label == "Calculate f2 and simulation"
            assert "clinical BE is not established" in _text(app)
            assert any("descriptive" in metric.label.lower() for metric in app.metric)
            assert any("mean dissolution" in chart.proto.alt.lower() for chart in
                       [*app.get("vega_lite_chart"), *app.get("arrow_vega_lite_chart")])


def test_real_approved_source_assertions_evaluation_quotes_and_download_survive_locale_cycles(monkeypatch):
    downloads = _download_capture(monkeypatch)
    app = _named_assessment()
    parent = copy.deepcopy(app.session_state["evidence_package"])
    app.button(key="sar_open_evidence_review").click().run(timeout=45)
    quote = '고객 원문 {unaltered}: "prediction only" — 17.5 µg/mL <source>'
    document = extract_document(quote.encode(), "synthetic-customer-원문.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-LOCALE", category="AI model", field_path="ai_model.model_name",
        label_ko="고객 모델명", proposed_value="Customer model 원문", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5, evidence_kind="context",
        scope={"subject": app.text_input(key="ntr_compound_name").value, "study_id": "SYNTHETIC-원문"},
        review_status="승인", extracted_value="Customer model 원문")
    app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
    app.run(timeout=45)
    _prefixed(app, "button", "ntr_evaluate:").click().run(timeout=45)
    assert not app.exception
    review = copy.deepcopy(app.session_state["ntr_review_export"])
    evaluation = copy.deepcopy(app.session_state["ntr_evaluation_state"])
    assert review["result"] is not None and evaluation["fingerprint"], review.get("evaluation_error")
    doc_raw, assertion_raw = copy.deepcopy(document.to_dict()), copy.deepcopy(assertion.to_dict())
    original_file = downloads["toxiscope-ntr-review.json"]
    manual = _prefixed(app, "text_area", "ntr_input:")
    manual_key, manual_value = manual.key, manual.value
    editor_id = next(item.proto.id for item in app.dataframe if "Evidence kind" in item.value.columns)
    for locale in ("en", "ko", "en"):
        downloads.clear()
        _switch(app, locale)
        assert app.session_state["ntr_docs"][0] is document
        assert document.to_dict() == doc_raw and document.segments[0].text == quote
        current = app.session_state["ntr_assertions"][0]
        assert type(current) is type(assertion) and current.to_dict() == assertion_raw
        assert current.review_status == "승인" and current.evidence_kind == "context"
        assert app.session_state["ntr_evaluation_state"] == evaluation
        assert app.session_state["ntr_review_export"] == review
        assert app.session_state["evidence_package"] == parent
        assert app.text_area(key=manual_key).value == manual_value
        assert next(item.proto.id for item in app.dataframe if "Evidence kind" in item.value.columns) == editor_id
        assert downloads["toxiscope-ntr-review.json"] == original_file
        exported = json.loads(downloads["toxiscope-ntr-review.json"])
        assert exported["documents"][0]["segments"][0]["text"] == quote
        assert exported["assertions"][0]["source_excerpt"] == quote
        if locale == "en":
            assert _prefixed(app, "button", "ntr_evaluate:").label == "Review evidence gaps"
            assert "Observation, prediction, reference context" in _text(app)
            assert app.text_input(key="main_project_id").label == "Project ID"
        else:
            assert _prefixed(app, "button", "ntr_evaluate:").label == "근거 공백 검토"


def test_language_is_per_session_and_invalid_locale_does_not_discard_project_or_source_text():
    first = AppTest.from_file(APP)
    first.session_state["ui_language"] = "unsupported"
    first.session_state["main_project_id"] = "SYNTHETIC-독립세션"
    first.session_state["main_reference_product"] = "Customer quote {raw}"
    first.run(timeout=45)
    assert not first.exception and first.radio(key="ui_language").value == "ko"
    _switch(first, "en")
    second = AppTest.from_file(APP).run(timeout=45)
    assert not second.exception and second.radio(key="ui_language").value == "ko"
    assert second.text_input(key="main_project_id").value != "SYNTHETIC-독립세션"
    first.run(timeout=45)
    assert first.radio(key="ui_language").value == "en"
    assert first.text_input(key="main_project_id").value == "SYNTHETIC-독립세션"
    assert first.text_input(key="main_reference_product").value == "Customer quote {raw}"


def test_native_structure_and_result_tabs_keep_nondefault_canonical_indices_across_locale_cycles():
    app = _named_assessment()
    # AppTest does not offer a Tab.select() interaction. Exercise the canonical
    # selection state here and verify the actual native tab-container protocol;
    # the separate callback test covers label events producing these indices.
    selected = {"structure_input": 1, "sar_results": 3}
    for key, index in selected.items():
        app.session_state["_i18n_tab_index:" + key] = index
    app.run(timeout=45)
    before = {key: copy.deepcopy(app.session_state[key]) for key in
              ("results", "evidence_package", "structure_review_export", "evidence_export")}
    for locale in ("en", "ko", "en"):
        _switch(app, locale)
        for key, index in selected.items():
            suffix = "_i18n_tab_widget:" + key + ":" + locale
            block = next(block for block in app.get("tab_container") if block.proto.id.endswith(suffix))
            assert block.proto.tab_container.id == block.proto.id
            assert block.proto.tab_container.default_tab_index == index
            assert app.session_state["_i18n_tab_index:" + key] == index
        assert app.session_state["_i18n_tab_widget:structure_input:" + locale] == (
            "Enter SMILES" if locale == "en" else "SMILES 직접 입력")
        assert app.session_state["_i18n_tab_widget:sar_results:" + locale] == (
            "Review and export" if locale == "en" else "검토·내보내기")
        assert {key: app.session_state[key] for key in before} == before


@pytest.mark.parametrize("start_locale,next_locale", [("ko", "en"), ("en", "ko")])
def test_pending_dissolution_editor_change_is_applied_when_language_changes_in_the_same_event(start_locale, next_locale):
    app = AppTest.from_file(APP)
    app.session_state["ui_language"] = start_locale
    app.run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
    app.number_input(key="be_simulation_runs").set_value(37)
    app.button(key="be_calculate").click().run(timeout=45)
    assert not app.exception and app.session_state["be_result"] is not None
    old = float(app.session_state["be_profile"].iloc[0]["Test Mean (%)"])
    editor = _prefixed(app, "dataframe", "be_profile_editor:")
    app.session_state[editor.key] = {
        "edited_rows": {0: {"Test Mean (%)": old + 1.25}}, "added_rows": [], "deleted_rows": []}
    _switch(app, next_locale)
    assert app.session_state["be_profile"].iloc[0]["Test Mean (%)"] == old + 1.25
    assert app.session_state["be_result"] is None and app.session_state["be_export"] is None
    assert not any(str(item.key).startswith("be_download:") for item in app.get("download_button"))


@pytest.mark.parametrize("start_locale,next_locale", [("ko", "en"), ("en", "ko")])
def test_pending_source_assertion_edit_survives_language_event_and_still_requires_reapproval(start_locale, next_locale):
    app = AppTest.from_file(APP)
    app.session_state["ui_language"] = start_locale
    app.run(timeout=45)
    app.radio(key="workspace").set_value("Toxicity Evidence Review").run(timeout=45)
    document = extract_document(b"Synthetic model: original context.", "synthetic-language-event.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-PENDING-LANGUAGE", category="AI model", field_path="ai_model.model_name",
        label_ko="모델명", proposed_value="original context", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5, evidence_kind="context",
        review_status="승인", extracted_value="original context")
    app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
    app.run(timeout=45)
    _prefixed(app, "button", "ntr_evaluate:").click().run(timeout=45)
    assert not app.exception and app.session_state["ntr_review_export"]["result"] is not None
    source = copy.deepcopy(document.to_dict())
    editor = _prefixed(app, "dataframe", "ntr_review:")
    app.session_state[editor.key] = {
        "edited_rows": {0: {"제안/수정 값": "edited 고객 model", "검토 상태": "승인"}},
        "added_rows": [], "deleted_rows": []}
    _switch(app, next_locale)
    current = app.session_state["ntr_assertions"][0]
    assert current.proposed_value == "edited 고객 model"
    assert current.review_status == "제안됨" and current.extracted_value == "original context"
    assert current.source_excerpt == assertion.source_excerpt
    assert app.session_state["ntr_docs"][0].to_dict() == source
    assert app.session_state["ntr_review_export"]["result"] is None
