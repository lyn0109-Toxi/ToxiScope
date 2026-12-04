"""Explicit, per-session interface translations; source data stays original."""
from __future__ import annotations

from typing import Any, Callable

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx


LANGUAGE_KEY = "ui_language"
LANGUAGES = ("ko", "en")


def language() -> str:
    """Read the active session at render time, without a process-wide locale."""
    if get_script_run_ctx(suppress_warning=True) is None:
        return "ko"
    selected = st.session_state.get(LANGUAGE_KEY, "ko")
    return selected if isinstance(selected, str) and selected in LANGUAGES else "ko"


def t(ko: str, en: str | None = None, **values: Any) -> str:
    """Translate an authored UI template, never a customer document or value."""
    template = en if language() == "en" and en is not None else ko
    return template.format(**values) if values else template


def _sync_choice(key: Any) -> None:
    """Publish the canonical value again when its wire labels change language."""
    if key is None or get_script_run_ctx(suppress_warning=True) is None:
        return
    locales = st.session_state.setdefault("_i18n_choice_locales", {})
    current = language()
    if key in st.session_state and locales.get(key) != current:
        # Streamlit sends formatted labels over the wire. Without set_value a
        # client can retain the old label and submit it on a later rerun.
        st.session_state[key] = st.session_state[key]
    locales[key] = current


def selectbox(label: str, options: Any, *args: Any, key: Any = None, **kwargs: Any) -> Any:
    _sync_choice(key)
    return st.selectbox(label, options, *args, key=key, **kwargs)


def radio(label: str, options: Any, *args: Any, key: Any = None, **kwargs: Any) -> Any:
    _sync_choice(key)
    return st.radio(label, options, *args, key=key, **kwargs)


def segmented_control(label: str, options: Any, *args: Any, key: Any = None, **kwargs: Any) -> Any:
    _sync_choice(key)
    return st.segmented_control(label, options, *args, key=key, **kwargs)


def tabs(labels: Any, *, key: str) -> Any:
    """Keep the selected tab index separate from translated native labels."""
    labels = tuple(labels)
    index_key = "_i18n_tab_index:" + key
    index = st.session_state.get(index_key, 0)
    if not isinstance(index, int) or not 0 <= index < len(labels):
        index = 0
    widget_key = "_i18n_tab_widget:" + key + ":" + language()
    st.session_state[widget_key] = labels[index]
    label_indices = {label: position for position, label in enumerate(labels)}

    def remember_tab() -> None:
        st.session_state[index_key] = label_indices.get(st.session_state.get(widget_key), 0)

    return st.tabs(labels, default=labels[0], key=widget_key, on_change=remember_tab)


def render_language_selector(*, extra_control: Callable[[], Any] | None = None) -> None:
    """Keep a bilingual control available before any workspace can stop."""
    selected = st.session_state.get(LANGUAGE_KEY, "ko")
    if not isinstance(selected, str) or selected not in LANGUAGES:
        st.session_state[LANGUAGE_KEY] = "ko"
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.radio(
            "언어 / Language", LANGUAGES,
            format_func=lambda value: {"ko": "한국어", "en": "English"}[value],
            index=0, key=LANGUAGE_KEY, horizontal=True,
            help="메뉴와 분석 화면의 언어 · 원문과 입력 자료는 원래 언어로 보존됩니다. / "
                 "Language for menus and analysis views. Sources and entered data retain their original language.",
        )
        if extra_control is not None:
            extra_control()
