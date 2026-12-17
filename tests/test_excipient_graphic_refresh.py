"""Role decoration follows the motion preference without changing source data."""
from copy import deepcopy

import pytest
from streamlit.testing.v1 import AppTest

from core.excipients import load_catalogue
from presentation.excipient_roles import role_overview_html
from test_excipient_visual_ui import Markup


def _story(markup):
    return next(node for node in markup.nodes if "tx-role-story" in node.attrs.get("class", "").split())


@pytest.mark.parametrize("preference,enabled", [(True, "true"), (False, "false"), ("true", "false")])
def test_motion_is_an_explicit_boolean_opt_in_and_keeps_role_text_and_diagrams(preference, enabled):
    record = deepcopy(next(item for item in load_catalogue()["records"] if item["id"] == "starch"))
    original = deepcopy(record)
    static = Markup(role_overview_html(record, "ko"))
    decorated = Markup(role_overview_html(record, "ko", motion=preference))
    assert _story(static).attrs["data-motion-enabled"] == "false"
    assert _story(decorated).attrs["data-motion-enabled"] == enabled
    assert _story(decorated).text == _story(static).text
    for attribute in ("data-function", "data-form"):
        assert [node.attrs[attribute] for node in decorated.nodes if attribute in node.attrs] == [
            node.attrs[attribute] for node in static.nodes if attribute in node.attrs]
    assert [(node.tag, node.attrs) for node in decorated.nodes if node.tag in {"svg", "path", "rect", "circle", "g"}] == [
        (node.tag, node.attrs) for node in static.nodes if node.tag in {"svg", "path", "rect", "circle", "g"}]
    assert not any(node.tag in {"animate", "animateTransform", "animateMotion", "progress", "meter"} for node in decorated.nodes)
    assert record == original


def _role_shell():
    import streamlit as st
    from presentation.excipient_roles import render_role_overview
    from presentation.i18n import render_language_selector
    from presentation.motion import render_motion_control

    render_language_selector(extra_control=render_motion_control)
    render_role_overview(st.session_state["record"])
    st.text_input("Review note", key="review_note")


def test_role_render_tracks_global_motion_toggle_and_locale_without_editing_review_or_source_state():
    record = deepcopy(next(item for item in load_catalogue()["records"] if item["id"] == "starch"))
    source = deepcopy(record)
    export = {"review": "Exact saved review", "source_id": "original-source", "value": 360.31}
    app = AppTest.from_function(_role_shell)
    for key, value in {"record": record, "source_export": deepcopy(export), "review_note": "원문 review note"}.items():
        app.session_state[key] = value
    app.run(timeout=30)
    assert not app.exception
    for preference, locale in ((False, "ko"), (True, "en"), (False, "en")):
        app.toggle(key="ui_motion_enabled").set_value(preference)
        app.radio(key="ui_language").set_value(locale).run(timeout=30)
        assert not app.exception
        markup = Markup("".join(item.value for item in app.markdown))
        story = _story(markup)
        assert story.attrs["data-motion-enabled"] == str(preference).lower()
        assert story.attrs["data-record-id"] == record["id"]
        assert record["summary"][locale] in story.text
        assert app.text_input(key="review_note").value == "원문 review note"
        assert app.session_state["record"] == source
        assert app.session_state["source_export"] == export
