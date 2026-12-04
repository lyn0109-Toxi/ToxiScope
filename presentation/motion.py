"""Optional presentation motion; scientific graphs and outcomes stay unchanged."""
from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from presentation.i18n import t


MOTION_KEY = "ui_motion_enabled"
_HERO_ASSET = Path(__file__).resolve().parents[1] / "assets" / "toxiscope-motion-hero.png"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_MAX_ASSET_BYTES = 16 * 1024 * 1024


def motion_enabled() -> bool:
    """Read the current session preference without introducing analysis state."""
    if get_script_run_ctx(suppress_warning=True) is None:
        return True
    value = st.session_state.get(MOTION_KEY, True)
    return value if type(value) is bool else False


def render_motion_control() -> bool:
    """Render the optional bilingual motion preference with one stable key."""
    if MOTION_KEY in st.session_state and type(st.session_state[MOTION_KEY]) is not bool:
        st.session_state[MOTION_KEY] = False
    return st.toggle(
        t("화면 움직임", "Interface motion"), value=True, key=MOTION_KEY,
        help=t("장식 배경과 카드 전환 효과 · 브라우저의 움직임 줄이기 설정을 우선합니다. 분석 결과는 바뀌지 않습니다.",
               "Decorative backgrounds and card transitions. Your browser's reduced-motion preference takes priority. Analysis results do not change."),
    )


def motion_asset_uri(path: str | Path | None = None) -> str | None:
    """Read an optional local PNG at draw time; never fetch an external asset."""
    candidate = _HERO_ASSET if path is None else Path(path)
    try:
        if not candidate.is_file() or not 8 < candidate.stat().st_size <= _MAX_ASSET_BYTES:
            return None
        data = candidate.read_bytes()
    except (OSError, ValueError):
        return None
    if not data.startswith(_PNG_SIGNATURE):
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def install_motion_styles(enabled: bool) -> None:
    """Install scoped effects and explicit off/reduced-motion overrides.

    Only the decorative hero layer and card containers move. Molecule depictions,
    assay outcome badges, charts and numerical values are never animated alone.
    """
    enabled = enabled is True
    rules = """
@keyframes tg-ambient-pan{
  from{transform:scale(1.04) translate3d(-1%,0,0);}
  to{transform:scale(1.09) translate3d(1.2%,-1.2%,0);}
}
@keyframes tg-card-enter{
  from{opacity:0;transform:translate3d(0,9px,0);}
  to{opacity:1;transform:translate3d(0,0,0);}
}
.tg-brand-hero[data-motion-enabled="true"] .tg-hero-art{
  animation:tg-ambient-pan 26s ease-in-out infinite alternate;
}
[data-motion-enabled="true"] .tg-motion-card{
  opacity:1;transform:translate3d(0,0,0);
  animation:tg-card-enter 420ms cubic-bezier(.2,.65,.3,1) backwards;
  animation-delay:var(--tg-enter-delay,0ms);
  transition:transform 180ms ease-out,box-shadow 180ms ease-out;
}
[data-motion-enabled="true"] .tg-impurity-grid>li.tg-motion-card:nth-child(3n+2),
[data-motion-enabled="true"] .tg-assay-grid>li.tg-motion-card:nth-child(3n+2){--tg-enter-delay:55ms;}
[data-motion-enabled="true"] .tg-impurity-grid>li.tg-motion-card:nth-child(3n),
[data-motion-enabled="true"] .tg-assay-grid>li.tg-motion-card:nth-child(3n){--tg-enter-delay:110ms;}
@media(hover:hover) and (pointer:fine){
  [data-motion-enabled="true"] .tg-motion-card:hover{
    transform:translate3d(0,-3px,0);box-shadow:0 9px 22px #172B3A12;
  }
}
""" if enabled else """
.tg-brand-hero .tg-hero-art,.tg-motion-card{
  animation:none!important;transition:none!important;transform:none!important;
}
"""
    # These rules are unconditional: preference changes and operating-system
    # settings both stop effects, including styles emitted by an earlier rerun.
    overrides = """
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art,
[data-motion-enabled="false"] .tg-motion-card{
  animation:none!important;transition:none!important;transform:none!important;
}
@media(prefers-reduced-motion:reduce){
  .tg-brand-hero .tg-hero-art,.tg-motion-card{
    animation:none!important;transition:none!important;transform:none!important;
  }
}
"""
    policy = "enabled" if enabled else "disabled"
    st.html(f'<style data-motion-policy="{policy}">{rules}{overrides}</style>')
