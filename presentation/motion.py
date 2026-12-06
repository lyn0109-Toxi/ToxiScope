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
        help=t("안내 효과는 잠깐 움직인 뒤 멈춥니다. 본문은 처음부터 표시하며, 브라우저의 움직임 줄이기 설정을 우선합니다. 분석 결과는 바뀌지 않습니다.",
               "Brief guide effects settle to a still reading view. Text stays visible from the start. Your browser's reduced-motion preference takes priority. Analysis results do not change."),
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

    Brief effects move only decoration and then settle. Text, evidence cards,
    navigation labels, molecular graphs and numerical values stay fully visible
    and stationary, including the first animation frame.
    """
    enabled = enabled is True
    rules = """
@keyframes tg-ambient-pan{
  from{transform:scale(1.02) translate3d(0,0,0);}
  to{transform:scale(1.04) translate3d(.6%,-.3%,0);}
}
@keyframes tg-card-enter{
  0%,100%{opacity:0;}
  40%{opacity:.7;}
}
@keyframes tg-step-enter{
  0%,100%{opacity:0;}
  45%{opacity:.8;}
}
@keyframes tg-nora-greet{
  0%,100%{transform:translate3d(0,0,0) rotate(0deg);}
  45%{transform:translate3d(0,-4px,0) rotate(.8deg);}
  70%{transform:translate3d(0,-1px,0) rotate(-.5deg);}
}
@keyframes tg-nora-orbit-sway{
  0%,100%{transform:rotate(0deg);}
  50%{transform:rotate(5deg);}
}
@keyframes tg-nora-spark-drift{
  0%,100%{opacity:.72;transform:translate3d(0,0,0) rotate(45deg);}
  50%{opacity:1;transform:translate3d(1px,-3px,0) rotate(55deg);}
}
.tg-brand-hero[data-motion-enabled="true"] .tg-hero-art{
  animation:tg-ambient-pan 14s ease-in-out 1 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-body{
  animation:tg-nora-greet 5s ease-in-out 2 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-orbit{
  animation:tg-nora-orbit-sway 10s ease-in-out 1 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-spark{
  animation:tg-nora-spark-drift 4.5s ease-in-out 2 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-spark-b{
  animation-delay:.5s;
}
[data-motion-enabled="true"] .tg-motion-card{
  transition:box-shadow 180ms ease-out,border-color 180ms ease-out;
}
[data-motion-enabled="true"] .tg-motion-card::before{
  animation:tg-card-enter 900ms ease-out 1 backwards;
  animation-delay:var(--tg-enter-delay,0ms);
}
[data-motion-enabled="true"].tg-flow .tg-step.active::after{
  animation:tg-step-enter 800ms ease-out 1 backwards;
}
[data-motion-enabled="true"] .tg-impurity-grid>li.tg-motion-card:nth-child(3n+2),
[data-motion-enabled="true"] .tg-assay-grid>li.tg-motion-card:nth-child(3n+2){--tg-enter-delay:55ms;}
[data-motion-enabled="true"] .tg-impurity-grid>li.tg-motion-card:nth-child(3n),
[data-motion-enabled="true"] .tg-assay-grid>li.tg-motion-card:nth-child(3n){--tg-enter-delay:110ms;}
@media(hover:hover) and (pointer:fine){
  [data-motion-enabled="true"] .tg-motion-card:hover{
    box-shadow:0 10px 28px #172B3A1A;
  }
  .tg-record:hover,.tg-note:hover,.tg-next:hover,.tg-result:hover{
    box-shadow:0 8px 24px #172B3A0D;border-color:#9ABEC4;
  }
  .tg-flow .tg-step:hover{
    border-color:#8AB8BE;background-color:#F0F7F7;
  }
}
""" if enabled else """
.tg-brand-hero .tg-hero-art,.tg-motion-card,.tg-motion-card::before,
.tg-flow .tg-step,.tg-flow .tg-step::after,
.tg-nora-scene,.tg-nora-scene *{
  animation:none!important;transition:none!important;transform:none!important;
}
"""
    # These rules are unconditional: preference changes and operating-system
    # settings both stop effects, including styles emitted by an earlier rerun.
    overrides = """
.tg-motion-card,.tg-flow .tg-step{
  opacity:1;animation:none;transform:none;position:relative;isolation:isolate;
}
.tg-motion-card::before{
  content:"";position:absolute;inset:-3px;z-index:-1;pointer-events:none;
  border:1px solid #B2CAD8;border-radius:18px;box-shadow:0 0 0 3px #719CAF12;opacity:0;
}
.tg-flow .tg-step::after{
  content:"";position:absolute;inset:0;pointer-events:none;
  border:1px solid #8EADB9;border-radius:inherit;box-shadow:0 0 0 3px #719CAF12;opacity:0;
}
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art,
[data-motion-enabled="false"] .tg-motion-card,
[data-motion-enabled="false"] .tg-motion-card::before,
.tg-flow[data-motion-enabled="false"] .tg-step,
.tg-flow[data-motion-enabled="false"] .tg-step::after,
[data-motion-enabled="false"] .tg-nora-scene,
[data-motion-enabled="false"] .tg-nora-scene *{
  animation:none!important;transition:none!important;transform:none!important;
}
@media(prefers-reduced-motion:reduce){
  .tg-brand-hero .tg-hero-art,.tg-motion-card,.tg-motion-card::before,
  .tg-flow .tg-step,.tg-flow .tg-step::after,
  .tg-nora-scene,.tg-nora-scene *{
    animation:none!important;transition:none!important;transform:none!important;
  }
}
.tg-motion-card:focus-within,.tg-record:focus-within,.tg-note:focus-within,
.tg-next:focus-within,.tg-result:focus-within{
  outline:2px solid #168C94;outline-offset:3px;box-shadow:0 0 0 5px #168C9414;
}
@media(hover:none),(pointer:coarse){
  .tg-motion-card:hover,.tg-flow .tg-step:hover{
    transform:none!important;
  }
}
"""
    policy = "enabled" if enabled else "disabled"
    st.html(f'<style data-motion-policy="{policy}">{rules}{overrides}</style>')
