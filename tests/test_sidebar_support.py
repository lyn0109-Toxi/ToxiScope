"""Feedback opens the public form or prepares an explicit email, never delivery."""
from copy import deepcopy
import builtins
from html.parser import HTMLParser
import io
import os
from pathlib import Path
import re
import stat
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from presentation import sidebar_support as support
from test_language_ui import _named_assessment


class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.nodes, self.text = [], ""
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs)))

    def handle_data(self, value):
        self.text += value


def _mail_links(app):
    return [item.proto.url for item in app.get("link_button") if item.proto.url.startswith("mailto:")]


def _form_links(app):
    return [item.proto.url for item in app.get("link_button") if item.proto.url.startswith("https://docs.google.com/forms/")]


def _assert_encoded_draft(draft):
    assert draft["recipient"] == support.FEEDBACK_EMAIL
    assert draft["mailto_url"] and len(draft["mailto_url"]) <= support.MAX_MAILTO_LENGTH
    parsed = urlsplit(draft["mailto_url"])
    assert parsed.scheme == "mailto" and unquote(parsed.path) == "lyn0109@gmail.com"
    assert not parsed.fragment
    assert parse_qs(parsed.query, keep_blank_values=True) == {"subject": [draft["subject"]], "body": [draft["body"]]}


def test_public_developer_card_uses_exact_supplied_profile_and_escapes_dynamic_html(monkeypatch):
    assert support.DEVELOPER_NAME == "Young Lee"
    assert support.DEVELOPER_ROLE == "Founder in ToxiGuard-Platform Noea"
    assert support.FEEDBACK_EMAIL == "lyn0109@gmail.com"
    assert support.REPOSITORY_URL.casefold().rstrip("/") == "https://github.com/lyn0109-toxi/toxiscope"
    for locale in ("ko", "en"):
        markup = Markup(support.developer_card_html(locale))
        assert any(tag == "section" and "tg-developer-card" in attrs.get("class", "").split() for tag, attrs in markup.nodes)
        assert support.DEVELOPER_NAME in markup.text and support.DEVELOPER_ROLE in markup.text
        assert support.FEEDBACK_EMAIL in markup.text
        hrefs = [attrs["href"] for tag, attrs in markup.nodes if tag == "a"]
        assert "mailto:lyn0109@gmail.com" in hrefs
    hostile = '<script>profileAttack()</script><img data-hostile="yes" src=x onerror="attack()"> & title'
    monkeypatch.setattr(support, "DEVELOPER_NAME", hostile)
    monkeypatch.setattr(support, "DEVELOPER_ROLE", hostile)
    markup = Markup(support.developer_card_html("en"))
    assert hostile in markup.text
    assert not any(tag in {"script", "img", "iframe"} or "data-hostile" in attrs for tag, attrs in markup.nodes)
    assert not any(key.lower().startswith("on") for _, attrs in markup.nodes for key in attrs)


def test_mailto_roundtrip_retains_raw_unicode_crlf_tabs_and_header_looking_message_text():
    title = "  제목 & body=?subject=100% + # <literal>  "
    message = " \t원문 &bcc=other@example.invalid + 100% # ?=한글🧪\r\nSecond line\r\nBcc: no-header@example.invalid\t "
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Drafts must not use a network")) as network, \
            patch("smtplib.SMTP", side_effect=AssertionError("Drafts must not send mail")) as smtp, \
            patch("builtins.open", side_effect=AssertionError("Drafts must not read or write files")) as files:
        for locale in ("ko", "en"):
            draft = support.feedback_draft("data", title, message, locale)
            assert draft["category"] == "data" and draft["title"] == title and draft["message"] == message
            assert draft["body"].endswith(message) and title.strip() in draft["subject"]
            _assert_encoded_draft(draft)
            assert draft["fingerprint"] == support.feedback_fingerprint("data", title, message)
        assert network.call_count == smtp.call_count == files.call_count == 0


def test_fingerprints_depend_on_exact_input_fields_and_not_locale_or_process_hash():
    expected = support.feedback_fingerprint("bug", "Title", "Original message")
    assert re.fullmatch(r"[0-9a-f]{64}", expected)
    assert support.feedback_fingerprint("bug", "Title", "Original message") == expected
    for values in (("feature", "Title", "Original message"), ("bug", " Title", "Original message"),
                   ("bug", "Title", "Original message "), ("bug", "Title", "Original message\r\n")):
        assert support.feedback_fingerprint(*values) != expected
    assert support.feedback_draft("bug", "Title", "Original message", "ko")["fingerprint"] == expected
    assert support.feedback_draft("bug", "Title", "Original message", "en")["fingerprint"] == expected
    assert support.feedback_draft("bug", "", "Original message")["title"] == ""  # Title is optional.


@pytest.mark.parametrize("category,title,message", [
    ("invalid", "", "Message"), (None, "", "Message"),
    ("bug", None, "Message"), ("bug", "T" * 121, "Message"),
    ("bug", "Title\r\nBcc: injected@example.invalid", "Message"), ("bug", "Tab\ttitle", "Message"),
    ("bug", "Title\x7f", "Message"), ("bug", "", ""), ("bug", "", " \r\n\t "),
    ("bug", "", None), ("bug", "", "M" * 4001), ("bug", "", "Message\x00"), ("bug", "", "Message\x7f"),
])
def test_invalid_categories_controls_empty_messages_and_limits_raise_without_truncation(category, title, message):
    with pytest.raises(ValueError):
        support.feedback_draft(category, title, message)


def test_maximum_inputs_remain_complete_and_overlong_mailto_has_a_lossless_fallback():
    assert support.MAX_TITLE_CHARS == 120 and support.MAX_MESSAGE_CHARS == 4000 and support.MAX_MAILTO_LENGTH == 6000
    for category in ("bug", "feature", "data", "design", "other"):
        _assert_encoded_draft(support.feedback_draft(category, "", "Explicit feedback only"))
    title, message = "T" * 120, "가" * 3990 + " END-INPUT"
    assert len(message) <= 4000
    draft = support.feedback_draft("other", title, message, "en")
    assert draft["title"] == title and draft["message"] == message
    assert title in draft["subject"] and draft["body"].endswith(message)
    assert draft["mailto_url"] is None
    boundary = support.feedback_draft("other", title, "M" * 4000)
    assert len(boundary["message"]) == 4000 and boundary["body"].endswith("M" * 4000)


def _support_shell():
    import streamlit as st
    from presentation.i18n import render_language_selector
    from presentation.sidebar_support import render_sidebar_support

    render_language_selector()
    with st.sidebar:
        render_sidebar_support()


@pytest.mark.parametrize("locale,label", [
    ("ko", "Google Form으로 피드백 보내기"),
    ("en", "Send feedback via Google Form"),
])
def test_google_form_opens_only_the_published_responder_page_without_private_prefill_or_submission(locale, label):
    expected_url = ("https://docs.google.com/forms/d/e/"
                    "1FAIpQLSfAIztzvKVoiubNSWG3VNV7MFKXWZbzfRjXBQ_txq0bUQjtdw/viewform")
    private = {"main_project_id": "PRIVATE-PROJECT-ONLY", "smiles": "PRIVATE-STRUCTURE-ONLY",
               "results": {"private": "PRIVATE-ANALYSIS-ONLY"},
               "evidence_package": {"private_source": "PRIVATE-SOURCE-ONLY"}}
    app = AppTest.from_function(_support_shell)
    app.session_state["ui_language"] = locale
    for key, value in private.items():
        app.session_state[key] = deepcopy(value)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("The form must open only on the user's click")) as network:
        app.run(timeout=30)
        assert not app.exception
        assert _form_links(app) == [expected_url] == [support.FEEDBACK_FORM_URL]
        link = next(item for item in app.get("link_button") if item.proto.url == expected_url)
        assert link.proto.label == label
        parsed = urlsplit(link.proto.url)
        assert parsed.scheme == "https" and parsed.netloc == "docs.google.com"
        assert parsed.path.endswith("/viewform") and not parsed.query and not parsed.fragment
        assert {key: app.session_state[key] for key in private} == private
        assert not app.success and not _mail_links(app)
        assert network.call_count == 0


def _capture_downloads(monkeypatch):
    captured = {}
    module_original, bound_original = st.download_button, DeltaGenerator.download_button

    def module_button(label, data, file_name=None, *args, **kwargs):
        captured[file_name] = data
        return module_original(label, data, file_name, *args, **kwargs)

    def bound_button(self, label, data, file_name=None, *args, **kwargs):
        captured[file_name] = data
        return bound_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_button)
    monkeypatch.setattr(DeltaGenerator, "download_button", bound_button)
    return captured


def test_long_draft_fallback_and_stale_input_never_expose_an_outdated_send_link_or_private_context(monkeypatch):
    downloads = _capture_downloads(monkeypatch)
    private = {"main_project_id": "PRIVATE-PROJECT-ONLY", "smiles": "PRIVATE-STRUCTURE-ONLY",
               "results": {"private": "PRIVATE-ANALYSIS-ONLY"}, "evidence_package": {"private_source": "PRIVATE-SOURCE-ONLY"},
               "ntr_docs": ["PRIVATE-UPLOAD-ONLY"]}
    app = AppTest.from_function(_support_shell)
    for key, value in private.items():
        app.session_state[key] = deepcopy(value)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("No automatic feedback transmission")) as network, \
            patch("smtplib.SMTP", side_effect=AssertionError("No server email delivery")) as smtp:
        app.run(timeout=30)
        assert not app.exception and not _mail_links(app)
        app.button(key="support:prepare").click().run(timeout=30)
        assert not app.exception and app.error and not _mail_links(app)
        message = "긴 원문 & <literal>\r\n" + "가" * 3000 + " END-RAW-MESSAGE"
        app.selectbox(key="support:category").set_value("data")
        app.text_input(key="support:title").set_value("Explicit title only")
        app.text_area(key="support:message").set_value(message)
        app.button(key="support:prepare").click().run(timeout=30)
        assert not app.exception
        draft = deepcopy(app.session_state["support:draft"])
        assert draft == support.feedback_draft("data", "Explicit title only", message)
        assert draft["mailto_url"] is None and _mail_links(app) == ["mailto:lyn0109@gmail.com"]
        file_text = draft["subject"] + "\n\n" + draft["body"]
        assert downloads["toxiscope-feedback.txt"] == file_text
        assert any(item.value == file_text for item in app.code)
        assert not any(secret in file_text for secret in ("PRIVATE-PROJECT-ONLY", "PRIVATE-STRUCTURE-ONLY", "PRIVATE-ANALYSIS-ONLY", "PRIVATE-SOURCE-ONLY", "PRIVATE-UPLOAD-ONLY"))
        assert {key: app.session_state[key] for key in private} == private
        for widget, key, value in (("text_area", "support:message", "Short edited feedback"),
                                   ("text_input", "support:title", " Revised exact title "),
                                   ("selectbox", "support:category", "feature")):
            before = deepcopy(app.session_state["support:draft"])
            getattr(app, widget)(key=key).set_value(value).run(timeout=30)
            assert not app.exception and not _mail_links(app)
            assert not any(item.key == "support:download" for item in app.get("download_button"))
            assert app.session_state["support:draft"] == before
            app.button(key="support:prepare").click().run(timeout=30)
            assert not app.exception
            current = app.session_state["support:draft"]
            _assert_encoded_draft(current)
            assert current["fingerprint"] != before["fingerprint"]
            assert _mail_links(app) == [current["mailto_url"]]
        assert not app.success and network.call_count == smtp.call_count == 0


def _unavailable_cloud_pngs_use_existing_fallback(monkeypatch):
    """Do not hydrate OS placeholders while testing feedback or analysis state.

    Only reads of bundled PNGs actually marked SF_DATALESS are unavailable.
    Production loaders handle OSError through their existing image fallback;
    source data, readable images and all feedback/analysis code remain real.
    """
    assets = Path(__file__).resolve().parents[1] / "assets"
    dataless = getattr(stat, "SF_DATALESS", 0)
    for namespace in (builtins, io):
        original = namespace.open

        def guarded_open(file, mode="r", *args, _original=original, **kwargs):
            try:
                candidate = Path(os.fspath(file)).absolute()
            except TypeError:  # Native file-descriptor opens are unrelated.
                return _original(file, mode, *args, **kwargs)
            if "r" in mode and candidate.suffix.lower() == ".png" and candidate.is_relative_to(assets):
                try:
                    flags = getattr(candidate.stat(), "st_flags", 0)
                except OSError:
                    flags = 0  # Preserve the original missing/permission error.
                if flags & dataless:
                    raise OSError("Bundled PNG is an unavailable OS cloud placeholder")
            return _original(file, mode, *args, **kwargs)

        monkeypatch.setattr(namespace, "open", guarded_open)


def test_actual_sidebar_preserves_feedback_draft_raw_text_and_analysis_through_locale_and_menu_changes(monkeypatch):
    _unavailable_cloud_pngs_use_existing_fallback(monkeypatch)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Feedback UI must stay offline")) as network:
        app = _named_assessment()
        assert _form_links(app) == [support.FEEDBACK_FORM_URL]
        sidebar_html = [item.proto.body for item in app.sidebar.get("html")]
        developer = next(index for index, body in enumerate(sidebar_html) if 'class="tg-developer-card"' in body)
        flow = next(index for index, body in enumerate(sidebar_html) if 'class="tg-flow' in body)
        assert flow < developer
        assert "support:category" in {item.key for item in app.sidebar.get("selectbox")}
        assert {"support:title", "support:message"} <= {item.key for family in ("text_input", "text_area") for item in app.sidebar.get(family)}
        assert "support:prepare" in {item.key for item in app.sidebar.get("button")}
        state_keys = ("results", "evidence_package", "structure_review_export", "evidence_export", "main_project_id", "main_daily_dose")
        original = {key: deepcopy(app.session_state[key]) for key in state_keys}
        title, message = "Feedback & <original>", "직접 작성한 의견\r\nKeep this exact text & unicode 🧪"
        app.selectbox(key="support:category").set_value("design")
        app.text_input(key="support:title").set_value(title)
        app.text_area(key="support:message").set_value(message)
        app.button(key="support:prepare").click().run(timeout=45)
        assert not app.exception
        draft = deepcopy(app.session_state["support:draft"])
        _assert_encoded_draft(draft)
        for locale, view in (("en", "프로젝트 요약"), ("ko", "구조 신호")):
            app.radio(key="ui_language").set_value(locale)
            app.segmented_control(key="analysis_view").set_value(view).run(timeout=45)
            assert not app.exception
            assert app.selectbox(key="support:category").value == "design"
            assert app.selectbox(key="support:category").options == [labels[1 if locale == "en" else 0] for labels in support.CATEGORIES.values()]
            assert app.text_input(key="support:title").value == title
            assert app.text_area(key="support:message").value == message
            assert app.session_state["support:draft"] == draft
            assert _mail_links(app) == [draft["mailto_url"]]
            assert _form_links(app) == [support.FEEDBACK_FORM_URL]
            assert {key: app.session_state[key] for key in state_keys} == original
        app.radio(key="workspace").set_value("Toxicity Evidence Review").run(timeout=45)
        assert not app.exception
        assert app.text_input(key="support:title").value == title and app.text_area(key="support:message").value == message
        assert app.session_state["support:draft"] == draft
        assert _form_links(app) == [support.FEEDBACK_FORM_URL]
        assert {key: app.session_state[key] for key in state_keys} == original
        assert not any(phrase in item.value for item in app.success for phrase in ("전송 완료", "전송완료", "sent successfully", "Email sent"))
        assert network.call_count == 0
