"""Comparison views preserve authored review state; no biological validation."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def offline():
    context = ExitStack()
    for name in ("requests.sessions.Session.request", "core.qsar_vega.run_vega",
                 "core.qsar_vega.ensure_runtime", "subprocess.Popen"):
        context.enter_context(patch(name, side_effect=AssertionError("Comparison must remain local and descriptive")))
    return context


def assessed():
    app = AppTest.from_file(APP).run(timeout=60)
    assert not app.exception
    app.text_input(key="ndsri_catalogue_query").set_value("66505-80-4")
    app.selectbox(key="ndsri_catalogue_jurisdiction").set_value("EMA").run(timeout=60)
    app.button(key="ndsri_catalogue_apply").click().run(timeout=60)
    assert not app.exception
    return app


def test_catalogue_comparison_renders_locally_before_any_analysis():
    with offline(), patch("streamlit.altair_chart", wraps=st.altair_chart) as charts:
        app = AppTest.from_file(APP).run(timeout=60)
        app.button(key="ndsri_comparison_open").click().run(timeout=60)
    assert not app.exception
    assert app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
    specifications = [call.args[0].to_dict() for call in charts.call_args_list if call.args]
    dashboard = next(spec for spec in specifications if len(spec.get("hconcat", [])) == 3)
    assert dashboard["hconcat"][1]["encoding"]["x"]["scale"]["type"] == "log"
    detail = next(e for e in app.expander if e.label == "공식 참고값 표 · 출처 상세")
    assert not detail.proto.expanded


def test_explicit_source_selection_opens_comparison_without_adopting_ai_or_class():
    with offline():
        app = assessed()
    assert app.session_state["_i18n_tab_index:sar_methods"] == 2
    assert any(tab.label == "NDSRI 비교" for tab in app.tabs)
    package = app.session_state["evidence_export"]
    review = package["intake_classification_review"]
    assert review["intake"]["jurisdiction"] == "EMA"
    assert review["intake"]["reference"]["ai_ng_day"] == 78000
    assert review["classification"]["final_class"] is None
    assert review["intake"]["adopted_ai_ng_day"] is None
    assert package["assessment"]["ttc_info"]["limit_ug_day"] is None
    assert package["assessment"]["statistical_model"]["run_status"] == "not_performed"
    assert review == package["worker_report"]["intake_classification_review"]


def test_focus_and_language_changes_preserve_authored_package_and_exported_review():
    with offline():
        app = assessed()
        package = deepcopy(app.session_state["evidence_package"])
        exported = deepcopy(app.session_state["evidence_export"]["intake_classification_review"])
        focus = next(x for x in app.multiselect if str(x.key).startswith("sar-ndsri-comparison"))
        focus.set_value(focus.value[:1]).run(timeout=60)
        for locale in ("en", "ko"):
            app.radio(key="ui_language").set_value(locale).run(timeout=60)
            app.run(timeout=60)
            assert not app.exception
            assert app.session_state["evidence_package"] == package
            assert app.session_state["evidence_export"]["intake_classification_review"] == exported


def test_changed_dose_cannot_present_a_previous_review_as_the_current_input_overlay():
    from presentation.ndsri_comparison import render_ndsri_comparison

    with offline():
        app = assessed()
        package = deepcopy(app.session_state["evidence_package"])
        with patch("presentation.ndsri_comparison.render_ndsri_comparison", wraps=render_ndsri_comparison) as render:
            app.number_input(key="main_daily_dose").set_value(20.0).run(timeout=60)
        assert not app.exception
        calls = [c for c in render.call_args_list if c.kwargs.get("key_prefix") == "sar-ndsri-comparison"]
        assert calls and all(c.kwargs.get("current_package") is None for c in calls)
        assert app.session_state["evidence_package"] == package
