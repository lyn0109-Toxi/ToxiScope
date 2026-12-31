"""Synthetic NORA window checks: explicit lookup, immutable inputs and context."""
from copy import deepcopy
import json
from unittest.mock import Mock
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from core.qsar import assess_mutagenicity


def _screen():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.motion import install_motion_styles, motion_enabled, render_motion_control
    from presentation.nora_digest import render_nora_digest
    render_language_selector(extra_control=render_motion_control)
    install_motion_styles(motion_enabled())
    render_nora_digest(st.session_state["name"], st.session_state["assessment"], st.session_state["inventory"],
        context=st.session_state["context"], is_current=st.session_state.get("current", True))


@pytest.fixture
def data():
    name = "Caffeine"
    assessment = assess_mutagenicity("Cn1c(=O)c2c(ncn2C)n(C)c1=O", daily_dose_mg=500)
    inventory = build_impurity_inventory(build_pharmacopoeial_review(name, assessment["canonical_smiles"]))
    context = {"project_id": "synthetic-digest", "compound_name": name, "daily_dose_mg": 500,
        "dosage_form": "unspecified", "input_sha256": assessment["structure_audit"]["input_sha256"],
        "graph_fingerprint": assessment["structure_audit"]["graph_fingerprint"]}
    return {"name": name, "assessment": assessment, "inventory": inventory, "context": context}


def _start(data, *, current=True):
    app = AppTest.from_function(_screen)
    for key, value in data.items():
        app.session_state[key] = deepcopy(value)
    app.session_state["current"] = current
    app.run(timeout=45)
    assert not app.exception
    return app


def _prefixed(app, family, prefix):
    return next(item for item in getattr(app, family) if str(item.key).startswith(prefix))


def _open(app):
    _prefixed(app, "button", "nora_digest_open_").click().run(timeout=45)
    assert not app.exception
    return app


def _html(app):
    return "\n".join(item.proto.body for item in app.get("html"))


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_quarantined_source_review_gap_is_visible_without_an_assay_outcome_badge(data, locale, monkeypatch):
    assessment = assess_mutagenicity("Nc1ccccc1", compound_name="Aniline", daily_dose_mg=500)
    inventory = build_impurity_inventory(build_pharmacopoeial_review("Aniline", assessment["canonical_smiles"]))
    context = deepcopy(data["context"])
    context.update(compound_name="Aniline", input_sha256=assessment["structure_audit"]["input_sha256"],
                   graph_fingerprint=assessment["structure_audit"]["graph_fingerprint"])
    sample = {"name": "Aniline", "assessment": assessment, "inventory": inventory, "context": context}
    before = deepcopy(sample)
    fetch = Mock(side_effect=AssertionError("Quarantine review must stay offline"))
    monkeypatch.setattr("presentation.nora_digest.lookup_substance_sources", fetch)
    app = _start(sample)
    app.radio(key="ui_language").set_value(locale).run(timeout=45)
    _open(app)
    markup = _html(app)
    assert 'data-fact-kind="quarantined_source_record"' in markup
    assert "legacy-aniline-assays" in markup and "legacy-aniline-class-hint" in markup
    assert ("격리된 출처·동일성 기록" if locale == "ko" else "Quarantined source/identity record") in markup
    assert '<span class="tg-digest-outcome" data-outcome="positive">' not in markup
    assert '<span class="tg-digest-outcome" data-outcome="negative">' not in markup
    assert "Ames (TA98)" not in markup and "Local dossier reports Positive" not in markup
    status = "\n".join(item.value for item in app.markdown)
    assert ("시험 근거에서 제외" if locale == "ko" else "excluded from assay evidence") in status
    exported = app.session_state["nora_digest_export"]["digest"]
    assert exported["counts"]["study_records"] == 0
    assert exported["originals"]["assessment"] == before["assessment"]
    assert len([gap for gap in exported["review_queue"] if gap["kind"] == "quarantined_source_record"]) == 2
    assert all(source["loaded"] is False for source in exported["sources"] if source["state"] == "quarantined")
    fetch.assert_not_called()
    for key, value in before.items():
        assert app.session_state[key] == value


def test_launcher_and_open_are_local_only_with_real_blue_shield_and_originals(data, monkeypatch):
    fetch = Mock(side_effect=AssertionError("No automatic network lookup"))
    monkeypatch.setattr("presentation.nora_digest.lookup_substance_sources", fetch)
    before = deepcopy(data)
    app = _start(data)
    assert "nora_digest_export" not in app.session_state
    _open(app)
    fetch.assert_not_called()
    assert 'data-nora-digest="window"' in _html(app)
    assert 'data-art-source="local-png"' in _html(app)
    export = app.session_state["nora_digest_export"]
    assert export["schema"] == "nora-digest-window-export.v1"
    assert export["digest"]["schema"] == "nora-evidence-digest.v1"
    assert export["digest"]["method"]["external_language_model_used"] is False
    assert export["digest"]["originals"]["inventory"] == before["inventory"]
    assert export["app_context"] == before["context"]
    assert any(item.label == "전체 원자료 스냅샷 · 원문 보존" for item in app.expander)
    assert len(app.get("download_button")) == 1
    for key, value in before.items():
        assert app.session_state[key] == value


def test_explicit_fetch_requires_consent_and_changed_target_set_resets_consent(data, monkeypatch):
    fetch = Mock(side_effect=RuntimeError("synthetic provider timeout"))
    monkeypatch.setattr("presentation.nora_digest.lookup_substance_sources", fetch)
    app = _open(_start(data))
    assert _prefixed(app, "button", "nora_digest_fetch_").disabled
    _prefixed(app, "checkbox", "nora_digest_consent_").check().run(timeout=45)
    assert not app.exception
    fetch.assert_not_called()
    original_consent = _prefixed(app, "checkbox", "nora_digest_consent_").key
    _prefixed(app, "button", "nora_digest_fetch_").click().run(timeout=45)
    assert not app.exception
    assert fetch.call_count == 1
    assert fetch.call_args.kwargs == {"allow_external": True}
    assert fetch.call_args.args[0]["target_id"] == "parent"
    assert any("synthetic provider timeout" in item.value for item in app.error)
    assert app.session_state["nora_digest_export"]["source_reviews"] == []
    assert app.session_state["nora_digest_export"]["lookup_attempts"][0]["status"] == "lookup_error"
    related = _prefixed(app, "multiselect", "nora_digest_targets_")
    target = app.session_state["inventory"]["rows"][0]["row_id"]
    related.select(target).run(timeout=45)
    assert not app.exception
    assert _prefixed(app, "checkbox", "nora_digest_consent_").key != original_consent
    assert _prefixed(app, "checkbox", "nora_digest_consent_").value is False
    assert _prefixed(app, "button", "nora_digest_fetch_").disabled
    assert fetch.call_count == 1


def test_related_query_limit_is_three_and_unknown_targets_are_not_options(data):
    app = _open(_start(data))
    choice = _prefixed(app, "multiselect", "nora_digest_targets_")
    assert choice.proto.max_selections == 3
    assert all("unavailable" not in item for item in choice.options)
    assert any(item.label == "조회하지 않는 대상과 이유" for item in app.expander)


@pytest.mark.parametrize("field,value", [("project_id", "other-project"), ("daily_dose_mg", 800),
    ("dosage_form", "tablet"), ("compound_name", "other-name"), ("input_sha256", "different-raw"),
    ("graph_fingerprint", "different-graph")])
def test_stale_context_hides_export_and_consent_without_changing_main_data(data, field, value):
    app = _open(_start(data))
    old = app.session_state["nora_digest_active_context"]
    _prefixed(app, "button", "nora_digest_close_").click().run(timeout=45)
    assert not app.exception
    app.session_state["context"] = {**data["context"], field: value}
    app.session_state["current"] = False
    app.run(timeout=45)
    assert not app.exception
    assert app.session_state["nora_digest_active_context"] is None
    assert "nora_digest_export" not in app.session_state
    assert _prefixed(app, "button", "nora_digest_open_").disabled
    assert old in app.session_state["nora_digest_workspaces"]
    assert app.session_state["assessment"] == data["assessment"]
    assert app.session_state["inventory"] == data["inventory"]


def test_window_local_motion_does_not_change_global_preference(data):
    app = _open(_start(data))
    assert app.session_state["ui_motion_enabled"] is True
    _prefixed(app, "toggle", "nora_digest_window_motion_").set_value(False).run(timeout=45)
    assert not app.exception
    assert app.session_state["ui_motion_enabled"] is True
    assert 'data-motion-enabled="false"' in _html(app)
    assert '.tg-digest-copy *' in _html(app)
    assert 'prefers-reduced-motion:reduce' in _html(app)
    assert 'animation:none!important;transition:none!important;transform:none!important' in _html(app)


def test_locale_close_and_reopen_do_not_fetch_and_keep_context(data, monkeypatch):
    fetch = Mock(side_effect=AssertionError("No implicit fetch"))
    monkeypatch.setattr("presentation.nora_digest.lookup_substance_sources", fetch)
    app = _open(_start(data))
    context = app.session_state["nora_digest_active_context"]
    _prefixed(app, "button", "nora_digest_close_").click().run(timeout=45)
    app.radio(key="ui_language").set_value("en").run(timeout=45)
    assert not app.exception
    _open(app)
    assert app.session_state["nora_digest_active_context"] == context
    assert "NORA evidence digest" in _html(app)
    fetch.assert_not_called()
    assert app.session_state["nora_digest_export"]["digest"]["originals"]["inventory"] == data["inventory"]


def test_download_is_separate_and_preserves_all_loaded_study_conditions(data, monkeypatch):
    import streamlit as st
    captures = []
    original = st.download_button
    def capture(label, data, **kwargs):
        captures.append((kwargs.get("file_name"), json.loads(data)))
        return original(label, data, **kwargs)
    monkeypatch.setattr(st, "download_button", capture)
    app = _start(data)
    foreign = {"evidence_package": {"SAR": "keep"}, "ntr_assertions": [{"review_status": "approved"}],
        "be_result": {"f2": 55, "seed": 1729}}
    for key, value in foreign.items():
        app.session_state[key] = deepcopy(value)
    _open(app)
    assert captures[-1][0] == "nora-evidence-digest.json"
    payload = captures[-1][1]
    substance = next(item for item in payload["digest"]["substances"] if item["studies"])
    assert len(substance["studies"]) == 6
    assert all("dose_text" in item and "metabolic_activation" in item for item in substance["studies"])
    for key, value in foreign.items():
        assert app.session_state[key] == value


def test_malformed_inputs_remain_unconfirmed_without_auto_lookup(data, monkeypatch):
    fetch = Mock(side_effect=AssertionError("No automatic lookup"))
    monkeypatch.setattr("presentation.nora_digest.lookup_substance_sources", fetch)
    app = _start({**data, "assessment": {"status": "error"}, "inventory": {"rows": []}})
    _open(app)
    assert not app.exception
    assert app.session_state["nora_digest_export"]["digest"]["context"]["status"] != "bound"
    assert "negative" not in str(app.session_state["nora_digest_export"]["digest"]["counts"])
    fetch.assert_not_called()


def test_rule_limits_are_shared_once_while_fact_trace_ids_are_collapsed(data):
    app = _open(_start(data))
    markup = _html(app)
    export = app.session_state["nora_digest_export"]
    limits = data["assessment"]["limitations"]
    assert limits
    for limitation in limits:
        assert limitation not in markup
        assert any(item.value == limitation for item in app.markdown)
    assert "구현된 규칙 범위만 확인" in markup
    assert '<details class="tg-digest-source-ids"><summary>' in markup
    assert export["digest"]["originals"]["assessment"]["limitations"] == limits
    assert export["digest"]["summary_points"][0]["limitations"] == limits


def test_rule_limit_compaction_keeps_nonshared_and_study_qualifications_visible(data, monkeypatch):
    from presentation.nora_digest import build_nora_digest as original
    def build(*args, **kwargs):
        report = original(*args, **kwargs)
        report["summary_points"][0]["limitations"].append("Unique rule-scope uncertainty remains visible")
        report["summary_points"].append({"kind": "reported_study", "text": "Synthetic qualified assay",
            "qualifications": ["Positive only without S9; not repeated"],
            "limitations": [data["assessment"]["limitations"][0]], "source_ids": ["synthetic-study"]})
        return report
    monkeypatch.setattr("presentation.nora_digest.build_nora_digest", build)
    markup = _html(_open(_start(data)))
    assert "Unique rule-scope uncertainty remains visible" in markup
    assert "Positive only without S9; not repeated" in markup
    assert data["assessment"]["limitations"][0] in markup


@pytest.mark.parametrize("locale", ["ko", "en"])
@pytest.mark.parametrize("origin,identity,ko,en", [
    ("parent", "submitted_graph_unverified", "분석 대상 구조 · 입력 그래프 · 물질 동일성 미검증", "Assessed parent graph · Submitted graph · material identity unverified"),
    ("reaction_prediction", "predicted_graph", "반응 규칙 예측 · 예측 구조 · 생성·검출 미확인", "Reaction-rule prediction · Predicted graph · formation and detection not verified"),
    ("official_identity_candidate", "source_linked_candidate", "공식 표기 연결 후보 · 명칭·CAS 연결 후보 · 표준품 동일성 미확인", "Official-designation identity candidate · Name/CAS-linked candidate · reference-standard identity not verified"),
    ("future-origin", "future-identity", "자료 구분 미확인 · 동일성 범위 미확인", "Source type unknown · Identity scope unknown"),
])
def test_substance_scope_labels_remain_readable_and_raw_codes_stay_in_originals(locale, origin, identity, ko, en):
    def screen():
        import streamlit as st
        from presentation.nora_digest import _render_substances
        _render_substances(st.session_state["report"], context_id="scope-label-test", state={})
    row = {"id": "synthetic-row", "target_id": "synthetic-row", "name": "Synthetic row",
        "origin_kind": origin, "identity_status": identity}
    app = AppTest.from_function(screen)
    app.session_state["ui_language"] = locale
    app.session_state["report"] = {"substances": [deepcopy(row)]}
    app.run(timeout=45)
    assert not app.exception
    visible = " ".join(item.value for item in app.markdown)
    assert (ko if locale == "ko" else en) in visible
    assert identity not in visible
    if origin != "parent":
        assert origin not in visible
    assert json.loads(app.code[0].value) == row


def test_successful_explicit_lookup_uses_real_validator_and_visible_provider_facts(data, monkeypatch):
    from core import substance_sources as source
    calls = []
    smiles = data["assessment"]["canonical_smiles"]
    def request(method, url, **kwargs):
        calls.append((method, url, deepcopy(kwargs)))
        if len(calls) == 1:
            payload = {"IdentifierList": {"CID": [2519]}}
        elif len(calls) == 2:
            payload = {"PropertyTable": {"Properties": [{"CID": 2519, "SMILES": smiles,
                "IUPACName": "Synthetic name", "MolecularFormula": "C8H10N4O2", "MolecularWeight": "194.19"}]}}
        else:
            heading = source._HEADINGS[len(calls) - 3]
            payload = {"Record": {"RecordType": "CID", "RecordNumber": 2519,
                "Reference": [{"ReferenceNumber": 1, "SourceName": "Synthetic source", "Name": "Synthetic original",
                               "URL": "https://example.org/original"}],
                "Section": [{"TOCHeading": heading, "Information": [{"ReferenceNumber": 1,
                    "Value": {"StringWithMarkup": [{"String": "Synthetic provider annotation — not an experimental finding"}]}}]}]}}
        body = json.dumps(payload).encode()
        return SimpleNamespace(status_code=200, headers={"Content-Type": "application/json"}, url=url,
            iter_content=lambda chunk_size: iter([body]), close=lambda: None)
    monkeypatch.setattr(source.requests, "request", request)
    monkeypatch.setattr(source.time, "sleep", lambda _: None)
    app = _open(_start(data))
    assert calls == []
    _prefixed(app, "checkbox", "nora_digest_consent_").check().run(timeout=45)
    _prefixed(app, "button", "nora_digest_fetch_").click().run(timeout=45)
    assert not app.exception
    assert len(calls) == 2 + len(source._HEADINGS)
    export = app.session_state["nora_digest_export"]
    review = export["source_reviews"][0]
    assert source.validate_source_review(review, review["target"])
    assert review["records"]
    assert "Synthetic provider annotation" in _html(app)
    assert any(item.get("state") == "discovery_link" for item in export["digest"]["sources"])
    assert {item["name"] for item in review["discovery_links"]} >= {"FDA GSRS / UNII Search", "NCATS public GSRS", "NTP Substance Search"}
    assert all(item["name"] in _html(app) for item in review["discovery_links"])
    assert any(item.get("state") == "loaded" and str(item.get("source_kind")).startswith("external_")
               for item in export["digest"]["sources"])
    assert "Provider summary/computation" in _html(app)
    assert "not measured assay outcomes" in " ".join(item.value for item in app.markdown) or "계산값·주석" in " ".join(item.value for item in app.markdown)
    assert export["digest"]["originals"]["inventory"] == data["inventory"]
    _prefixed(app, "toggle", "nora_digest_window_motion_").set_value(False).run(timeout=45)
    assert len(calls) == 2 + len(source._HEADINGS)


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_reported_study_badges_preserve_each_loaded_result_and_qualifications(data, locale):
    app = _start(data)
    if locale == "en":
        app.radio(key="ui_language").set_value("en").run(timeout=45)
    _open(app)
    before = deepcopy(app.session_state["nora_digest_export"])
    substance = next(item for item in before["digest"]["substances"] if item["studies"])
    _prefixed(app, "selectbox", "nora_digest_substance_").set_value(substance["target_id"]).run(timeout=45)
    assert not app.exception
    markup = _html(app)
    facts = [item for item in substance["summary_points"] if item["kind"] == "reported_study"]
    assert len(facts) == len(substance["studies"]) == 6
    assert markup.count('class="tg-digest-outcome"') == len(facts)
    for outcome in ("positive", "negative", "equivocal"):
        assert markup.count('<span class="tg-digest-outcome" data-outcome="' + outcome + '">') == sum(item["reported_result"] == outcome for item in facts)
    if locale == "en":
        assert "Reported assay: positive" in markup and "Reported assay: negative" in markup
        assert "Positive only without S9" in markup
        assert "Unconfirmed; not repeated" in markup and "Sampling at 23 h" in markup
    else:
        assert "해당 시험 보고: 양성" in markup and "해당 시험 보고: 음성" in markup
        assert "positive_only_without_S9" in markup
        assert "unconfirmed; not_repeated" in markup and "23 h 채취" in markup
    assert app.session_state["nora_digest_export"]["digest"] == before["digest"]
    assert app.session_state["inventory"] == data["inventory"]


def test_assay_badges_use_only_explicit_reported_study_outcomes_without_inference():
    from presentation.nora_digest_graphics import fact_html
    for outcome, label in (("positive", "양성"), ("negative", "음성"), ("equivocal", "불명확")):
        markup = fact_html("Qualified assay", kind="reported_study", reported_result=outcome,
            qualifications=["Only without S9; not repeated"], source_ids=["study-reference"])
        assert 'data-outcome="' + outcome + '"' in markup
        assert "해당 시험 보고: " + label in markup
        assert "Only without S9; not repeated" in markup and "study-reference" in markup
    for outcome in (None, "unknown", "unexpected", "positive overall"):
        markup = fact_html("Positive wording is insufficient", kind="reported_study", reported_result=outcome)
        assert 'data-outcome="unknown"' in markup
        assert 'data-outcome="positive"' not in markup
    for kind in ("limited_rule_screen", "external_property", "external_annotation", "computed_structure_descriptor"):
        markup = fact_html("Positive wording is not an assay outcome", kind=kind, reported_result="positive")
        assert 'class="tg-digest-outcome"' not in markup


@pytest.mark.parametrize("locale,prefix", [("ko", "이 성분은"), ("en", "This ingredient")])
def test_ingredient_story_precedes_technical_counts_and_keeps_unknown_sections_explicit(data, locale, prefix):
    # A known drug name alone must not provide clinical claims for another graph.
    assessment = assess_mutagenicity("CCO", daily_dose_mg=500)
    inventory = build_impurity_inventory(build_pharmacopoeial_review(data["name"], assessment["canonical_smiles"]))
    app = _start({**data, "assessment": assessment, "inventory": inventory, "context": {**data["context"],
        "input_sha256": assessment["structure_audit"]["input_sha256"],
        "graph_fingerprint": assessment["structure_audit"]["graph_fingerprint"]}})
    if locale == "en":
        app.radio(key="ui_language").set_value(locale).run(timeout=45)
    _open(app)
    markup = _html(app)
    assert 'data-nora-story="lead" data-target-id="parent"><p>' + prefix in markup
    assert markup.index('data-nora-digest="window"') < markup.index('data-nora-story="lead"')
    assert markup.index('data-nora-story="lead"') < markup.index('data-fact-kind="loaded_record_scope"')
    for kind in ("uses", "adverse_effects"):
        assert 'data-nora-story="' + kind + '" data-evidence-status="not_loaded"' in markup
    count_label = "자료 범위·건수 · 요약 보조 정보" if locale == "ko" else "Record scope and counts · supporting details"
    assert any(item.label == count_label and not item.proto.expanded for item in app.expander)
    assert not app.exception


def test_story_original_quotes_have_clickable_sources_and_original_data_pointers(data, monkeypatch):
    from presentation.nora_digest import build_nora_digest as original
    quote = "Synthetic provider wording <untranslated>; therapeutic use was recorded for this target only."
    pointer = "originals#/source_reviews/0/records/0"
    def build(*args, **kwargs):
        report = original(*args, **kwargs)
        report["sources"].append({"id": "synthetic-clinical-source", "state": "loaded",
            "title": "Synthetic provider record", "url": "https://example.org/record", "original_refs": [pointer]})
        parent = next(item for item in report["substances"] if item["target_id"] == "parent")
        parent["narrative"] = {"lead": {"ko": "이 성분은 합성 시험용 출처에 용도가 기록되어 있습니다.",
            "en": "This ingredient has uses recorded in a synthetic test source."}, "sections": {"uses": {
                "status": "source_linked", "text": {"ko": "조회한 제공자 기록의 원문입니다.", "en": "Wording from the retrieved provider record."},
                "items": [{"id": "synthetic-entry", "quote": quote, "quote_language": "original_provider_text",
                    "source_ids": ["synthetic-clinical-source"], "original_ref": pointer,
                    "qualifications": ["Synthetic fixture; not independent source verification"],
                    "underlying_references": [{"title": "Synthetic underlying reference", "url": "https://example.org/original"}]}]}}}
        return report
    monkeypatch.setattr("presentation.nora_digest.build_nora_digest", build)
    app = _open(_start(data))
    markup = _html(app)
    assert "Synthetic provider wording &lt;untranslated&gt;" in markup
    assert "출처 원문 · 번역하지 않음" in markup
    assert any(item.value == quote for item in app.text)
    assert any(pointer in item.value for item in app.markdown)
    links = {item.proto.url for item in app.get("link_button")}
    assert {"https://example.org/record", "https://example.org/original"} <= links
    exported = app.session_state["nora_digest_export"]["digest"]
    entry = next(item for item in exported["substances"] if item["target_id"] == "parent")["narrative"]["sections"]["uses"]["items"][0]
    assert entry["quote"] == quote and entry["original_ref"] == pointer
    _prefixed(app, "button", "nora_digest_close_").click().run(timeout=45)
    app.radio(key="ui_language").set_value("en").run(timeout=45)
    _open(app)
    assert "Synthetic provider wording &lt;untranslated&gt;" in _html(app)
    assert "Source wording · original language" in _html(app)
    assert any(item.value == quote for item in app.text)


def test_selected_predicted_target_story_never_inherits_parent_clinical_claims(data, monkeypatch):
    from presentation.nora_digest import build_nora_digest as original
    def build(*args, **kwargs):
        report = original(*args, **kwargs)
        parent = next(item for item in report["substances"] if item["target_id"] == "parent")
        parent["narrative"] = {"lead": {"ko": "이 성분은 부모 구조의 합성 시험 기록입니다.", "en": "This ingredient is the parent test record."},
            "sections": {"uses": {"status": "source_linked", "text": {"ko": "Parent-only clinical claim", "en": "Parent-only clinical claim"},
                "items": [{"quote": "Parent-only treatment and dose", "source_ids": [], "original_ref": "synthetic#/parent"}]}}}
        report["substances"].append({"id": "synthetic-prediction", "target_id": "synthetic-prediction", "name": "Synthetic related graph",
            "origin_kind": "reaction_prediction", "identity_status": "predicted_graph"})
        return report
    monkeypatch.setattr("presentation.nora_digest.build_nora_digest", build)
    app = _open(_start(data))
    _prefixed(app, "selectbox", "nora_digest_substance_").set_value("synthetic-prediction").run(timeout=45)
    assert not app.exception
    markup = _html(app)
    assert 'data-nora-story="lead" data-target-id="synthetic-prediction"><p>이 성분은' in markup
    assert "Parent-only clinical claim" not in markup and "Parent-only treatment and dose" not in markup
    assert any("부모 성분의 치료 용도·부작용·용량을 이 구조에 적용하지 않습니다" in item.value for item in app.info)
    assert 'data-nora-story="uses" data-evidence-status="not_loaded"' in markup
    assert 'data-nora-story="adverse_effects" data-evidence-status="not_loaded"' in markup


def test_story_excerpts_are_bounded_and_full_original_is_preserved():
    from presentation.nora_digest_graphics import story_card_html
    quote = "<source>" + "Original provider text. " * 40
    item = {"quote": quote, "qualifications": [{"ko": "조건별 기록", "en": "Condition-specific record"}]}
    before = deepcopy(item)
    markup = story_card_html("Uses", "Source-linked record", section="uses", status="source_linked", excerpts=[item], item_count=3)
    assert "&lt;source&gt;" in markup and "<source>" not in markup
    assert "표시 발췌" in markup and "1/3" in markup
    assert quote[500:] not in markup
    assert item == before


@pytest.mark.parametrize("locale,use,warning,label", [
    ("ko", "피로·졸림", "과량 섭취", "사전 작성 공개 라벨 참고 요약"),
    ("en", "fatigue or drowsiness", "Excess caffeine", "Authored public-label reference summary"),
])
def test_known_ingredient_story_shows_actual_scoped_uses_and_warnings(data, locale, use, warning, label):
    app = _start(data)
    if locale == "en":
        app.radio(key="ui_language").set_value(locale).run(timeout=45)
    _open(app)
    markup = _html(app)
    assert use in markup and warning in markup and label in markup
    assert "200 mg" in markup
    # The bilingual clinical text is a labeled authored paraphrase, rather than
    # a fabricated provider quotation or evidence for this customer's product.
    assert 'data-nora-story="uses" data-evidence-status="source_linked"' in markup
    assert 'data-nora-story="adverse_effects" data-evidence-status="source_linked"' in markup
    assert "customer-sample identity has not been verified" in markup.casefold() or "고객 시료의 동일성은 확인하지 않았습니다" in markup
    narrative = next(item for item in app.session_state["nora_digest_export"]["digest"]["substances"]
        if item["target_id"] == "parent")["narrative"]
    item = narrative["sections"]["uses"]["items"][0]
    assert item["quote"] == "" and item["quote_language"] == "authored_curated_bilingual_paraphrase"
    assert item["conditions"]["route"] == "oral"
    assert any("dailymed.nlm.nih.gov" in link.proto.url for link in app.get("link_button"))
