"""Intake-reference graphics replay records without adopting an AI or M7 class."""
from copy import deepcopy
from contextlib import ExitStack
import json
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.intake_review import build_intake_classification_review
from core.qsar import assess_mutagenicity
from presentation.intake_classification_review import (
    build_intake_classification_visuals, classification_criteria_chart,
    classification_matrix_html, intake_comparison_chart, intake_overview_html,
)


def _inputs(smiles="CN(C)N=O", request=None):
    assessment = assess_mutagenicity(smiles, daily_dose_mg=500)
    review = build_intake_classification_review(assessment, {"jurisdiction": "FDA", **(request or {})})
    return assessment, review


def _no_execution():
    context = ExitStack()
    for name in ("requests.sessions.Session.request", "subprocess.Popen", "core.qsar_vega.ensure_runtime", "core.qsar_vega.run_vega"):
        context.enter_context(patch(name, side_effect=AssertionError("Reference display must not call a network or model runtime")))
    return context


def _html(app):
    return "\n".join(item.proto.body for item in app.get("html"))


def _app(assessment, review, locale="en"):
    app = AppTest.from_string("""
import streamlit as st
from presentation.intake_classification_review import render_intake_classification_review
st.session_state['view'] = render_intake_classification_review(st.session_state['assessment'], st.session_state['review'])
""")
    app.session_state["assessment"] = deepcopy(assessment)
    app.session_state["review"] = deepcopy(review)
    app.session_state["ui_language"] = locale
    app.session_state["ui_motion_enabled"] = False
    with _no_execution():
        app.run(timeout=40)
    assert not app.exception
    return app


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_bound_official_reference_has_ng_day_provenance_and_no_adopted_or_final_decision(locale):
    assessment, review = _inputs()
    original = deepcopy((assessment, review))
    with _no_execution():
        view = build_intake_classification_visuals(assessment, review, locale)
    assert view["status"] == "current" and view["reference_status"] == "reference_identified"
    assert view["reference_ai_ng_day"] == review["intake"]["reference"]["ai_ng_day"] > 0
    reference = view["reference"]
    assert all(reference[key] for key in ("name", "cas", "source_url", "source_section", "source_date", "retrieved_on"))
    assert view["jurisdiction"] == "FDA"
    assert view["candidate_class"] is view["final_class"] is view["adopted_ai_ng_day"] is None
    assert view["exposure_ng_day"] is view["exposure_ratio"] is None
    assert intake_comparison_chart(view) is None
    assert (assessment, review) == original
    view["reference"]["ai_ng_day"] = 999999
    assert (assessment, review) == original


@pytest.mark.parametrize("damage", ["schema", "version", "canonical_smiles", "graph_fingerprint", "daily_dose_mg"])
def test_stale_or_foreign_review_never_displays_numeric_values_or_a_candidate(damage):
    assessment, review = _inputs()
    if damage in {"schema", "version"}:
        review[damage] = "unsupported"
    elif damage == "daily_dose_mg":
        review["input_binding"][damage] = 9999
    else:
        review["input_binding"][damage] = "foreign"
    original = deepcopy((assessment, review))
    view = build_intake_classification_visuals(assessment, review)
    assert view["status"] == "withheld"
    assert view["reference_ai_ng_day"] is view["reference_limit_ppm"] is view["exposure_ng_day"] is view["exposure_ratio"] is None
    assert view["candidate_class"] is view["final_class"] is None
    assert intake_comparison_chart(view) is classification_criteria_chart(view) is None
    assert all(row["met_count"] is row["missing_count"] is None for row in view["matrix"])
    assert (assessment, review) == original


def test_derived_reference_and_candidate_fields_are_replayed_instead_of_trusted():
    assessment, review = _inputs()
    expected = build_intake_classification_visuals(assessment, review)
    review["intake"].update(reference_limit_ppm=12345, exposure_ng_day=12345, ratio=12345, adopted_ai_ng_day=12345)
    review["intake"]["reference"]["ai_ng_day"] = 12345
    review["classification"].update(candidate_class=5, final_class=5, status="conditional_candidate")
    original = deepcopy(review)
    actual = build_intake_classification_visuals(assessment, review)
    assert actual["reference_ai_ng_day"] == expected["reference_ai_ng_day"]
    assert actual["exposure_ng_day"] is actual["exposure_ratio"] is None
    assert actual["candidate_class"] is actual["final_class"] is actual["adopted_ai_ng_day"] is None
    assert review == original


def test_no_reference_keeps_unknown_distinct_from_zero_and_preserves_five_evidence_rows():
    assessment, review = _inputs("CCO")
    view = build_intake_classification_visuals(assessment, review, "en")
    assert view["reference_status"] == "no_reference" and view["reference_ai_ng_day"] is None
    assert intake_comparison_chart(view) is None
    assert [row["class"] for row in view["matrix"]] == [1, 2, 3, 4, 5]
    assert view["candidate_class"] is view["final_class"] is None


def test_conditional_exposure_chart_uses_core_ng_day_values_and_not_percentages():
    assessment, review = _inputs(request={"concentration_ppm": 0.1,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    view = build_intake_classification_visuals(assessment, review, "en")
    assert view["exposure_ng_day"] == review["intake"]["exposure_ng_day"] == 50
    assert view["exposure_ratio"] == pytest.approx(50 / view["reference_ai_ng_day"])
    assert view["reference_limit_ppm"] == review["intake"]["reference_limit_ppm"]
    spec = intake_comparison_chart(view).to_dict()
    rows = next(iter(spec["datasets"].values()))
    assert [row["ng_day"] for row in rows] == [view["reference_ai_ng_day"], 50]
    assert spec["encoding"]["x"]["title"] == "ng/day"
    assert view["final_class"] is view["adopted_ai_ng_day"] is None


@pytest.mark.parametrize("flag", ["source_applicability_confirmed", "single_impurity_scope_confirmed"])
def test_missing_exposure_applicability_attestation_never_becomes_a_zero_or_comparison_graph(flag):
    request = {"concentration_ppm": 0.1, "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True}
    request[flag] = False
    assessment, review = _inputs(request=request)
    view = build_intake_classification_visuals(assessment, review)
    assert view["exposure_ng_day"] is view["exposure_ratio"] is None
    assert intake_comparison_chart(view) is None


def _expert_request(result="positive"):
    """Invented attestation fields for workflow tests, not actual study results."""
    return {"bacterial_result": result, "bacterial_source_url": "https://example.invalid/synthetic-review-record",
            "bacterial_study_adequacy_confirmed": True, "human_review_confirmed": True,
            "reviewer": "Synthetic evidence-attestation fixture"}


def test_qualified_user_attestation_can_show_a_review_candidate_but_never_a_final_class():
    request = {**_expert_request(), "carcinogenicity_result": "positive",
               "carcinogenicity_source_url": "https://example.invalid/synthetic-carcinogenicity-record",
               "carcinogenicity_study_adequacy_confirmed": True}
    assessment, review = _inputs("CCO", request)
    original = deepcopy((assessment, review))
    view = build_intake_classification_visuals(assessment, review, "en")
    assert view["candidate_class"] == 1 and view["final_class"] is None
    assert all(e["provenance"] == "user_attested_not_independently_verified" for e in view["evidence"])
    assert 'data-class="1" data-candidate="true"' in classification_matrix_html(view)
    assert (assessment, review) == original


def test_nitrosamine_negative_attestation_does_not_open_a_class_five_candidate():
    assessment, review = _inputs(request=_expert_request("negative"))
    view = build_intake_classification_visuals(assessment, review)
    assert view["nitrosamine_scope"] is True
    assert view["candidate_class"] is view["final_class"] is None
    assert next(row for row in view["matrix"] if row["class"] == 5)["status"] == "blocked_scope"


def test_matrix_chart_counts_actual_recorded_criteria_without_encoding_risk_or_likelihood():
    assessment, review = _inputs()
    view = build_intake_classification_visuals(assessment, review, "en")
    chart = classification_criteria_chart(view)
    assert chart is not None
    spec = chart.to_dict()
    rows = next(iter(spec["datasets"].values()))
    assert all(type(row["count"]) is int and row["count"] > 0 for row in rows)
    assert sum(row["count"] for row in rows) == sum((row["met_count"] or 0) + (row["missing_count"] or 0) for row in view["matrix"])
    assert spec["encoding"]["x"]["title"] == "Number of evidence criteria · not risk"
    assert "probability" not in json.dumps(spec).lower()


def test_decorative_motion_never_moves_values_and_honors_disabled_and_reduced_motion():
    assessment, review = _inputs()
    view = build_intake_classification_visuals(assessment, review, "en")
    enabled = intake_overview_html(view, enabled=True)
    disabled = intake_overview_html(view, enabled=False)
    assert 'data-motion-enabled="true"' in enabled and 'data-motion-enabled="false"' in disabled
    assert 'prefers-reduced-motion:reduce' in enabled and 'animation:none!important' in disabled
    assert '.tg-intake-step::after' in enabled and 'infinite' not in enabled
    assert 'not an acceptable intake adopted' in enabled.lower()


def test_matrix_text_is_escaped_and_unknown_codes_stay_in_technical_details():
    assessment, review = _inputs()
    view = build_intake_classification_visuals(assessment, review, "en")
    view["matrix"][0].update(title='<script>untrusted</script>', met=['UNKNOWN_TECHNICAL_CODE'], missing=[])
    markup = classification_matrix_html(view)
    assert '<script>' not in markup and '&lt;script&gt;' in markup
    assert 'UNKNOWN_TECHNICAL_CODE' not in markup
    assert 'Additional evidence review' in markup


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_bilingual_app_shows_sources_and_no_zero_exposure_or_final_class(locale):
    assessment, review = _inputs()
    originals = deepcopy((assessment, review))
    app = _app(assessment, review, locale)
    assert (app.session_state["assessment"], app.session_state["review"]) == originals
    assert app.session_state["view"]["final_class"] is None
    assert any(metric.value.endswith(' ng/day') for metric in app.metric)
    assert not any(metric.value == '0 ng/day' or metric.value.endswith('%') for metric in app.metric)
    assert not app.success and not app.get('progress')
    assert 'data-motion-enabled="false"' in _html(app)
    assert _html(app).count('data-class="') == 5
    text = '\n'.join(item.value for group in (app.caption, app.markdown) for item in group)
    assert review['intake']['reference']['cas'] in text
    assert review['intake']['reference']['source_date'] in text
    assert review['intake']['reference']['retrieved_on'] in text


def test_replay_failure_withholds_numbers_instead_of_trusting_the_original_summary():
    assessment, review = _inputs()
    original = deepcopy((assessment, review))
    with patch('core.intake_review.replay_intake_review', side_effect=ValueError('Synthetic replay failure')):
        view = build_intake_classification_visuals(assessment, review)
    assert view['status'] == 'withheld'
    assert view['reference_ai_ng_day'] is view['exposure_ng_day'] is view['candidate_class'] is None
    assert (assessment, review) == original


def test_quantitative_ui_is_a_conditional_scenario_and_never_a_compliance_badge():
    assessment, review = _inputs(request={"concentration_ppm": 0.1,
        "source_applicability_confirmed": True, "single_impurity_scope_confirmed": True})
    original = deepcopy((assessment, review))
    app = _app(assessment, review)
    assert any(metric.value == '50 ng/day' for metric in app.metric)
    assert any(metric.value.endswith('×') for metric in app.metric)
    assert any(metric.value.endswith(' ppm') for metric in app.metric)
    assert not any(metric.value.endswith('%') for metric in app.metric)
    assert not app.success and not app.get('progress')
    assert any('not a toxicity probability' in item.value for item in app.caption)
    assert (app.session_state['assessment'], app.session_state['review']) == original


def test_recorded_cpca_category_and_ema_header_dates_remain_distinct_from_m7_class():
    assessment, review = _inputs('CC(C)N(C(C)C)N=O', {'jurisdiction': 'EMA'})
    app = _app(assessment, review)
    reference = review['intake']['reference']
    assert reference['potency_category'] == 5
    captions = '\n'.join(item.value for item in app.caption)
    assert 'Official-table CPCA potency category (recorded): 5' in captions
    assert 'not an ICH M7 impurity class' in captions
    assert reference['source_date'] in captions and reference['source_document_date'] in captions
    assert any('Some Class 5 paths' in item.value for item in app.caption)
    assert app.session_state['view']['candidate_class'] is app.session_state['view']['final_class'] is None


def test_stale_ui_keeps_originals_for_audit_but_hides_reference_and_exposure_metrics():
    assessment, review = _inputs()
    review['version'] = 'stale'
    review['intake']['reference']['ai_ng_day'] = 12345
    original = deepcopy((assessment, review))
    app = _app(assessment, review)
    assert app.session_state['view']['status'] == 'withheld'
    assert not app.metric
    assert app.warning and '12345' not in _html(app)
    assert (app.session_state['assessment'], app.session_state['review']) == original
