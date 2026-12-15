"""Public developer details, a Google Form link and optional email drafts.

The form opens without prefilled analysis or project records. The app sends no
mail and stores no feedback on disk. Email drafts use only explicit inputs.
"""
from __future__ import annotations

import hashlib
from html import escape
import json
from urllib.parse import quote, urlencode

import streamlit as st

from .i18n import language, selectbox as localized_selectbox, t


DEVELOPER_NAME = "Young Lee"
DEVELOPER_ROLE = "Founder in ToxiGuard-Platform Noea"
FEEDBACK_EMAIL = "lyn0109@gmail.com"
FEEDBACK_FORM_URL = (
    "https://docs.google.com/forms/d/e/"
    "1FAIpQLSfAIztzvKVoiubNSWG3VNV7MFKXWZbzfRjXBQ_txq0bUQjtdw/viewform"
)
REPOSITORY_URL = "https://github.com/lyn0109-Toxi/ToxiScope"
MAX_TITLE_CHARS = 120
MAX_MESSAGE_CHARS = 4000
# An application bound for compatibility with email handlers, not a mail standard.
MAX_MAILTO_LENGTH = 6000
CATEGORIES = {
    "bug": ("오류 신고", "Bug report"),
    "feature": ("기능 제안", "Feature request"),
    "data": ("데이터·근거 수정", "Data or source correction"),
    "design": ("사용성·디자인", "Usability and design"),
    "other": ("기타 의견", "Other feedback"),
}


_STYLE = """<style>
.st-key-sidebar-support{margin-top:14px;min-width:0;max-width:100%;}
.tg-developer-card{border:1px solid #CDDFE5;background:#F8FCFC;border-radius:14px;padding:16px;margin:8px 0 12px;color:#244A58;overflow-wrap:anywhere;}
.tg-developer-heading{font-size:15px;font-weight:650;line-height:1.5;margin:0 0 13px;}
.tg-developer-person{display:flex;gap:11px;align-items:center;min-width:0;}
.tg-developer-avatar{display:grid;place-items:center;flex:0 0 38px;width:38px;height:38px;border-radius:12px;background:#DCEEEE;color:#236A73;font-weight:700;font-size:15px;}
.tg-developer-name{font-size:18px;font-weight:700;line-height:1.5;margin:0;}
.tg-developer-role{font-size:14px;line-height:1.7;margin:12px 0 8px;color:#45616E;}
.tg-developer-contact{font-size:14px;line-height:1.7;color:#176D78;text-decoration:underline;text-underline-offset:3px;}
.st-key-sidebar-support :is([data-testid="stTextInput"],[data-testid="stTextArea"],[data-testid="stSelectbox"]){min-width:0;max-width:100%;}
.st-key-sidebar-support :is(button,a){white-space:normal;overflow-wrap:anywhere;}
.st-key-sidebar-support [data-testid="stCode"]{max-width:100%;}
</style>"""


def feedback_fingerprint(category: str, title: str, message: str) -> str:
    encoded = json.dumps([category, title, message], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def feedback_draft(category, title, message, locale="ko") -> dict:
    """Build an explicit email draft, retaining the full original message."""
    if not isinstance(category, str) or category not in CATEGORIES:
        raise ValueError("category")
    if not isinstance(title, str) or len(title) > MAX_TITLE_CHARS:
        raise ValueError("title_length")
    if any(ord(char) < 32 or ord(char) == 127 for char in title):
        raise ValueError("title_control")
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message_empty")
    if len(message) > MAX_MESSAGE_CHARS:
        raise ValueError("message_length")
    if any((ord(char) < 32 and char not in "\r\n\t") or ord(char) == 127 for char in message):
        raise ValueError("message_control")
    label = CATEGORIES[category][1 if locale == "en" else 0]
    subject = "[TOxiScope] " + label + (" · " + title.strip() if title.strip() else "")
    body = "TOxiScope feedback\n" + ("Type: " if locale == "en" else "유형: ") + label + "\n\n" + message
    query = urlencode({"subject": subject, "body": body}, quote_via=quote)
    url = "mailto:" + FEEDBACK_EMAIL + "?" + query
    return {"category": category, "title": title, "message": message, "recipient": FEEDBACK_EMAIL,
            "subject": subject, "body": body, "mailto_url": url if len(url) <= MAX_MAILTO_LENGTH else None,
            "fingerprint": feedback_fingerprint(category, title, message)}


def developer_card_html(locale="ko") -> str:
    heading = "Developer information" if locale == "en" else "개발자 정보"
    recipient = quote(FEEDBACK_EMAIL, safe="@._+-")
    return (_STYLE + '<section class="tg-developer-card" aria-label="' + escape(heading, quote=True) + '">'
            '<h4 class="tg-developer-heading">' + escape(heading) + '</h4><div class="tg-developer-person">'
            '<span class="tg-developer-avatar" aria-hidden="true">YL</span><p class="tg-developer-name">' + escape(DEVELOPER_NAME) + '</p></div>'
            '<p class="tg-developer-role">' + escape(DEVELOPER_ROLE) + '</p>'
            '<a class="tg-developer-contact" href="mailto:' + escape(recipient, quote=True) + '">' + escape(FEEDBACK_EMAIL) + '</a></section>')


def _restore(key, default):
    # Keep edited feedback values when labels or the main workspace change.
    st.session_state[key] = st.session_state.get(key, default)


def _error_text(code):
    return {
        "category": t("의견 유형을 선택하세요.", "Choose a feedback type."),
        "title_length": t("제목은 {limit}자 이내로 입력하세요.", "Keep the title within {limit} characters.", limit=MAX_TITLE_CHARS),
        "title_control": t("제목은 줄바꿈 없이 입력하세요.", "Enter a single-line title."),
        "message_empty": t("피드백 내용을 입력하세요.", "Enter your feedback."),
        "message_length": t("내용은 {limit}자 이내로 입력하세요.", "Keep the message within {limit} characters.", limit=MAX_MESSAGE_CHARS),
        "message_control": t("내용에서 제어 문자를 제거하세요.", "Remove control characters from the message."),
    }.get(code, t("입력 내용을 확인하세요.", "Check the feedback fields."))


def render_sidebar_support() -> None:
    """Link to the feedback form; prepare email only on a user action."""
    with st.container(key="sidebar-support"):
        st.divider()
        st.html(developer_card_html(language()))
        st.link_button(t("개발 저장소", "Development repository"), REPOSITORY_URL,
                       icon=":material/code:", width="stretch")
        with st.expander(t("피드백 보내기", "Send feedback"), icon=":material/feedback:"):
            st.link_button(t("Google Form으로 피드백 보내기", "Send feedback via Google Form"), FEEDBACK_FORM_URL,
                           type="primary", icon=":material/rate_review:", width="stretch")
            st.caption(t("새 창의 양식에서 의견을 작성하고 제출하세요. 답변 받을 이메일은 선택 사항입니다.",
                         "Write and submit your feedback in the form. A reply email is optional."))
            st.divider()
            st.markdown(t("**이메일로 보내기 · 대안**", "**Email alternative**"))
            st.caption(t("Young Lee에게 보낼 이메일 초안입니다. 최종 전송은 이메일 앱에서 진행합니다.",
                         "Prepare an email to Young Lee. Send it from your email app."))
            for key, default in (("support:category", "bug"), ("support:title", ""), ("support:message", "")):
                _restore(key, default)
            if not isinstance(st.session_state["support:category"], str) or st.session_state["support:category"] not in CATEGORIES:
                st.session_state["support:category"] = "bug"
            category_labels = {value: t(*labels) for value, labels in CATEGORIES.items()}
            category = localized_selectbox(t("의견 유형", "Feedback type"), list(CATEGORIES),
                format_func=lambda value, labels=category_labels: labels[value], key="support:category")
            title = st.text_input(t("제목 · 선택", "Title · optional"), key="support:title", max_chars=MAX_TITLE_CHARS)
            message = st.text_area(t("피드백 내용", "Feedback message"), key="support:message", height=150,
                max_chars=MAX_MESSAGE_CHARS,
                placeholder=t("어떤 화면에서 무엇을 개선하면 좋을지 알려주세요.", "Describe the screen, issue or improvement."))
            st.caption(t("분석자료·개인정보는 필요한 범위만 직접 작성해 주세요.",
                         "Include only the analysis details or personal information you intend to share."))
            if st.button(t("이메일 초안 준비", "Prepare email draft"), key="support:prepare",
                         icon=":material/edit_note:", width="stretch"):
                try:
                    st.session_state["support:draft"] = feedback_draft(category, title, message, language())
                except ValueError as exc:
                    st.error(_error_text(str(exc)))
            draft = st.session_state.get("support:draft")
            if not isinstance(draft, dict):
                return
            if draft.get("fingerprint") != feedback_fingerprint(category, title, message):
                st.caption(t("내용이 변경되었습니다. 이메일 초안을 다시 준비하세요.",
                             "Your feedback changed. Prepare a new email draft."))
                return
            st.caption(t("초안 준비됨 · 아직 전송되지 않았습니다.", "Draft ready · not sent yet."))
            if draft["mailto_url"]:
                st.link_button(t("이메일 앱에서 열기", "Open in email app"), draft["mailto_url"],
                               icon=":material/mail:", width="stretch")
            else:
                st.info(t("내용이 길어 자동 입력 링크를 만들지 않았습니다. 아래 내용을 복사하거나 파일로 저장해 이메일에 붙여넣으세요.",
                          "This draft is too long for the email link. Copy it or save the file and paste it into your email."))
                st.link_button(t("빈 이메일 열기", "Open blank email"), "mailto:" + FEEDBACK_EMAIL,
                               icon=":material/mail:", width="stretch")
            with st.expander(t("보낼 내용 확인", "Review draft")):
                st.code(draft["subject"] + "\n\n" + draft["body"], language="text", wrap_lines=True)
            st.download_button(t("피드백 초안 저장 · TXT", "Save feedback draft · TXT"),
                draft["subject"] + "\n\n" + draft["body"], file_name="toxiscope-feedback.txt", mime="text/plain",
                key="support:download", icon=":material/download:", width="stretch")
