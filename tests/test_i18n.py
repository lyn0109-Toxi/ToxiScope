"""Per-session authored-template translation never rewrites supplied data."""
import copy

import pytest

from presentation import i18n


@pytest.fixture
def session(monkeypatch):
    state = {}
    monkeypatch.setattr(i18n, "get_script_run_ctx", lambda **kwargs: object())
    monkeypatch.setattr(i18n.st, "session_state", state)
    return state


def test_default_and_live_session_switch_are_independent_of_process_locale(session):
    assert i18n.language() == "ko"
    assert i18n.t("구조", "Structure") == "구조"
    session["ui_language"] = "en"
    assert i18n.language() == "en" and i18n.t("구조", "Structure") == "Structure"
    session["ui_language"] = "ko"
    assert i18n.t("구조", "Structure") == "구조"


@pytest.mark.parametrize("unsupported", [None, "", "fr", "en-US", True, ["en"], {"language": "en"}])
def test_unknown_locale_falls_back_to_korean_without_rewriting_other_state(session, unsupported):
    customer = {"quote": "고객 원문: positive means a reported assay only", "review_status": "승인"}
    session.update(ui_language=unsupported, customer=customer)
    assert i18n.language() == "ko"
    assert i18n.t("미확인", "Unknown") == "미확인"
    assert session["customer"] is customer and customer["review_status"] == "승인"


def test_missing_translation_keeps_authored_text_and_unmapped_codes(session):
    session["ui_language"] = "en"
    assert i18n.t("번역 미등록") == "번역 미등록"
    assert i18n.t("future_domain_value") == "future_domain_value"
    assert i18n.t("literal {unformatted_source}") == "literal {unformatted_source}"


def test_template_values_keep_customer_quotes_and_braces_exactly(session):
    quote = '고객 원문: {not_a_template} <source> "unchanged" — 17.5 µg/mL'
    for locale, prefix in (("ko", "행 7: "), ("en", "Row 7: "), ("ko", "행 7: ")):
        session["ui_language"] = locale
        assert i18n.t("행 {number}: {quote}", "Row {number}: {quote}", number=7, quote=quote) == prefix + quote


def test_missing_authored_placeholder_is_not_silently_discarded(session):
    with pytest.raises(KeyError):
        i18n.t("{present} {missing}", present="source")


def test_no_streamlit_context_uses_korean_without_leaking_a_previous_session(monkeypatch):
    monkeypatch.setattr(i18n, "get_script_run_ctx", lambda **kwargs: None)
    monkeypatch.setattr(i18n.st, "session_state", {"ui_language": "en"})
    assert i18n.language() == "ko" and i18n.t("검토", "Review") == "검토"


def test_optional_model_not_run_keeps_its_scientific_state_in_both_display_languages():
    from core.qsar import assess_mutagenicity
    from presentation.genotox_dashboard import build_genotox_dashboard

    assessment = assess_mutagenicity("CCO")
    original = copy.deepcopy(assessment)
    for locale, label in (("ko", "모델 분석 미수행"), ("en", "Model analysis not performed")):
        view = build_genotox_dashboard(assessment, locale=locale)
        model = view["statistical_model"]
        assert model["run_status"] == "not_performed"
        assert model["display_status"] == label
        assert model["prediction_displayed"] is False
        assert "미구현" not in model["display_status"] and "Not implemented" not in model["display_status"]
    assert assessment == original


def test_curated_study_translations_require_exact_id_field_and_original_wording(monkeypatch):
    from core.genotoxicity_sources import STUDY_RECORDS
    from presentation import impurity_translations as display
    monkeypatch.setattr(display, "_english", lambda: True)
    study = copy.deepcopy(next(study for study in STUDY_RECORDS if study["study_id"] == "4ap-nihs-bacterial"))
    before = copy.deepcopy(study)
    assert display.study_text(study, "result_summary") == "No increase in reverse mutations was reported for the tested strains and conditions."
    assert display.study_text(study, "reported_result") == "negative"
    assert display.study_text(study, "test_system") == study["test_system"]
    assert display.study_text(study, "source.url") == study["source"]["url"]
    assert study == before
    study["study_id"] = "SYNTHETIC-CUSTOMER-UNKNOWN"
    assert display.study_text(study, "result_summary") == before["result_summary"]
    study["study_id"] = before["study_id"]
    quote = '고객 수정 원문: negative는 {해당 시험}에 한정; 17.5 µg/mL'
    study["result_summary"] = quote
    assert display.study_text(study, "result_summary") == quote
    assert display.study_text(study, "result_summary", before["result_summary"]) == before["result_summary"]


def test_source_translations_preserve_scope_urls_ids_unknown_records_and_customer_edits(monkeypatch):
    from core.pharmacopoeia_sources import PUBLIC_RECORDS
    from presentation import impurity_translations as display
    monkeypatch.setattr(display, "_english", lambda: True)
    source = copy.deepcopy(PUBLIC_RECORDS[0])
    before = copy.deepcopy(source)
    for field in ("record_id", "url", "title", "edition", "source_checked_on"):
        if field in source:
            assert display.source_text(source, field) == (source[field] if source[field] is not None else "")
    assert source == before
    quote = "고객 제공 조건: API가 아닌 주사제 원문 {unchanged}"
    source["scope"]["dosage_form"] = quote
    assert display.source_text(source, "scope.dosage_form") == quote
    source["record_id"] = "SYNTHETIC-UNMAPPED-SOURCE"
    for field in ("access_scope", "scope.material", "scope.dosage_form"):
        raw = source
        for part in field.split("."):
            raw = raw.get(part, {}) if isinstance(raw, dict) else {}
        if isinstance(raw, str):
            assert display.source_text(source, field) == raw


def test_tab_callback_captures_old_locale_labels_and_carries_canonical_index_to_new_widget(session, monkeypatch):
    calls = []

    def native_tabs(labels, **kwargs):
        calls.append((labels, kwargs))
        return [object() for _ in labels]

    monkeypatch.setattr(i18n.st, "tabs", native_tabs)
    session["customer"] = {"quote": "원문 {not translated}", "review_status": "승인"}
    session["ui_language"] = "ko"
    korean = ("근거", "원문", "검토")
    english = ("Evidence", "Original source", "Review")
    i18n.tabs(korean, key="synthetic-tabs")
    old_key = calls[-1][1]["key"]
    session[old_key] = "검토"
    session["ui_language"] = "en"
    calls[-1][1]["on_change"]()  # A delayed event still uses the old label map.
    assert session["_i18n_tab_index:synthetic-tabs"] == 2
    i18n.tabs(english, key="synthetic-tabs")
    new_key = calls[-1][1]["key"]
    assert old_key != new_key and session[new_key] == "Review"
    assert calls[-1][0] == english
    session[new_key] = "Original source"
    session["ui_language"] = "ko"
    calls[-1][1]["on_change"]()
    i18n.tabs(korean, key="synthetic-tabs")
    assert session["_i18n_tab_index:synthetic-tabs"] == 1 and session[old_key] == "원문"
    assert session["customer"] == {"quote": "원문 {not translated}", "review_status": "승인"}
