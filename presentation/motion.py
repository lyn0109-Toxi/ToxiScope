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

    Translation is limited to decorative layers and navigation chrome. Evidence
    cards use opacity and boundary feedback; molecular graphs, assay labels,
    charts and numerical values remain fixed within their original containers.
    """
    enabled = enabled is True
    rules = """
@keyframes tg-ambient-pan{
  from{transform:scale(1.04) translate3d(-1.5%,0,0);}
  to{transform:scale(1.1) translate3d(1.8%,-1.2%,0);}
}
@keyframes tg-card-enter{
  from{opacity:0;}
  to{opacity:1;}
}
@keyframes tg-step-enter{
  from{opacity:0;transform:translate3d(0,5px,0);}
  to{opacity:1;transform:translate3d(0,0,0);}
}
@keyframes tg-nora-greet{
  0%,100%{transform:translate3d(0,0,0) rotate(-1deg);}
  50%{transform:translate3d(0,-7px,0) rotate(1deg);}
}
@keyframes tg-nora-orbit-sway{
  from{transform:rotate(-7deg);}
  to{transform:rotate(8deg);}
}
@keyframes tg-nora-spark-drift{
  0%,100%{opacity:.72;transform:translate3d(0,0,0) rotate(45deg);}
  50%{opacity:1;transform:translate3d(2px,-4px,0) rotate(60deg);}
}
.tg-brand-hero[data-motion-enabled="true"] .tg-hero-art{
  animation:tg-ambient-pan 26s ease-in-out infinite alternate;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-body{
  animation:tg-nora-greet 6s ease-in-out infinite;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-orbit{
  animation:tg-nora-orbit-sway 12s ease-in-out infinite alternate;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-spark{
  animation:tg-nora-spark-drift 7s ease-in-out infinite;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-spark-b{
  animation-duration:8s;animation-delay:-3s;
}
[data-motion-enabled="true"] .tg-motion-card{
  opacity:1;
  animation:tg-card-enter 420ms cubic-bezier(.2,.65,.3,1) backwards;
  animation-delay:var(--tg-enter-delay,0ms);
  transition:box-shadow 180ms ease-out,border-color 180ms ease-out;
}
[data-motion-enabled="true"].tg-flow .tg-step{
  animation:tg-step-enter 440ms cubic-bezier(.2,.65,.3,1) backwards;
  animation-delay:var(--tg-step-delay,0ms);
}
[data-motion-enabled="true"].tg-flow .tg-step:nth-child(2){--tg-step-delay:45ms;}
[data-motion-enabled="true"].tg-flow .tg-step:nth-child(3){--tg-step-delay:90ms;}
[data-motion-enabled="true"].tg-flow .tg-step:nth-child(4){--tg-step-delay:135ms;}
[data-motion-enabled="true"].tg-flow .tg-step:nth-child(5){--tg-step-delay:180ms;}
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
.tg-brand-hero .tg-hero-art,.tg-motion-card,.tg-flow .tg-step,
.tg-nora-scene,.tg-nora-scene *{
  animation:none!important;transition:none!important;transform:none!important;
}
"""
    # These rules are unconditional: preference changes and operating-system
    # settings both stop effects, including styles emitted by an earlier rerun.
    overrides = """
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art,
[data-motion-enabled="false"] .tg-motion-card,
.tg-flow[data-motion-enabled="false"] .tg-step,
[data-motion-enabled="false"] .tg-nora-scene,
[data-motion-enabled="false"] .tg-nora-scene *{
  animation:none!important;transition:none!important;transform:none!important;
}
@media(prefers-reduced-motion:reduce){
  .tg-brand-hero .tg-hero-art,.tg-motion-card,.tg-flow .tg-step,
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
