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
_RESULT_ACTIVE = '.st-key-sar-results-graphics [role="tabpanel"]:not([hidden])'
_RESULT_CARDS = '.st-key-sar-results-graphics :is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"],.st-key-sar-reaction-detail,.tg-evidence-inventory .tg-record,.tg-evidence-composition)'
_RESULT_ACTIVE_CARDS = _RESULT_ACTIVE + ' :is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"],.st-key-sar-reaction-detail,.tg-evidence-inventory .tg-record,.tg-evidence-composition)'
_RESULT_TAB_ART = '.st-key-sar-results-graphics [role="tab"][aria-selected="true"]::before'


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
    """Decorate local PNG scenes and card edges without moving evidence.

    Scene helpers opt in with ``data-motion-enabled`` on ``.tg-scene`` or
    ``.tg-brand-hero``; their decorative PNG uses ``.tg-scene-art``. Excipient
    cards have no preference attribute, so their rules are emitted only while
    enabled. All animation is finite and settles within twelve seconds. The
    scientific containers, labels, numbers and molecular graphs never animate.
    Scene PNGs only shrink slightly inward, preserving uncropped contain-fit art.
    Menu PNGs greet once; result-reading guides highlight only an empty edge,
    in reading order, without implying analysis progress or changing outcomes.
    """
    enabled = enabled is True
    rules = """
@keyframes tg-ambient-pan{
  0%,100%{transform:scale(1.02) translate3d(0,0,0);}
  55%{transform:scale(1.04) translate3d(.6%,-.3%,0);}
}
@keyframes tg-card-enter{
  0%,100%{opacity:0;}
  35%,60%{opacity:.7;}
}
@keyframes tg-step-enter{
  0%,100%{opacity:0;}
  40%,65%{opacity:.8;}
}
@keyframes tg-scene-art-settle{
  0%,100%{transform:translate3d(0,0,0) scale(1);}
  45%{transform:translate3d(0,0,0) scale(.992);}
  75%{transform:translate3d(0,0,0) scale(.997);}
}
@keyframes tg-scene-ambient{
  0%,100%{opacity:.24;transform:translate3d(0,0,0) scale(1);}
  45%{opacity:.5;transform:translate3d(5px,-4px,0) scale(1.025);}
  75%{opacity:.32;transform:translate3d(2px,-1px,0) scale(1.01);}
}
@keyframes tg-light-sweep{
  0%,12%{opacity:0;transform:translate3d(-75%,0,0) skewX(-16deg);}
  40%{opacity:.32;}
  78%,100%{opacity:0;transform:translate3d(90%,0,0) skewX(-16deg);}
}
@keyframes tg-menu-icon-greet{
  0%,100%{transform:scale(1);}
  35%{transform:scale(.92);}
  68%{transform:scale(.98);}
}
@keyframes tg-result-guide-stage{
  0%,100%{opacity:0;}
  25%,65%{opacity:.92;}
}
@keyframes tg-guide-halo{
  0%,100%{opacity:0;transform:scale(.96);}
  35%,65%{opacity:.85;transform:scale(1.08);}
}
@keyframes tg-guide-link-flow{
  0%{opacity:0;transform:translate3d(0,0,0);}
  20%{opacity:1;transform:translate3d(0,0,0);}
  80%{opacity:1;transform:translate3d(var(--tg-guide-travel-x,16px),var(--tg-guide-travel-y,0px),0);}
  100%{opacity:0;transform:translate3d(var(--tg-guide-travel-x,16px),var(--tg-guide-travel-y,0px),0);}
}
@keyframes tg-scene-orbit-pass{
  0%,100%{opacity:.65;transform:translate3d(0,0,0);}
  6.25%{transform:translate3d(19.13%,3.81%,0);}
  12.5%{transform:translate3d(35.36%,14.64%,0);}
  18.75%{transform:translate3d(46.19%,30.87%,0);}
  25%{transform:translate3d(50%,50%,0);}
  31.25%{transform:translate3d(46.19%,69.13%,0);}
  37.5%{transform:translate3d(35.36%,85.36%,0);}
  43.75%{transform:translate3d(19.13%,96.19%,0);}
  50%{opacity:1;transform:translate3d(0,100%,0);}
  56.25%{transform:translate3d(-19.13%,96.19%,0);}
  62.5%{transform:translate3d(-35.36%,85.36%,0);}
  68.75%{transform:translate3d(-46.19%,69.13%,0);}
  75%{transform:translate3d(-50%,50%,0);}
  81.25%{transform:translate3d(-46.19%,30.87%,0);}
  87.5%{transform:translate3d(-35.36%,14.64%,0);}
  93.75%{transform:translate3d(-19.13%,3.81%,0);}
}
@keyframes tg-role-halo{
  0%,100%{opacity:0;transform:scale(.95);}
  38%,65%{opacity:.9;transform:scale(1.03);}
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
.st-key-analysis-navigation button[data-variant="segmented_control"]::before,
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"])::before{
  animation:tg-menu-icon-greet 3s ease-in-out 1 both;transform-origin:center;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="1"]::after,
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="2"]::after,
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="3"]::after{
  animation:tg-result-guide-stage 2s ease-in-out 1 both;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="1"]::after{
  animation-delay:0s;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="2"]::after{
  animation-delay:1.5s;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="3"]::after{
  animation-delay:3s;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-halo::before{
  animation:tg-guide-halo 1.8s ease-out 1 both;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="2"] .tg-result-guide-halo::before{
  animation-delay:1.5s;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="3"] .tg-result-guide-halo::before{
  animation-delay:3s;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-connector::before{
  animation:tg-guide-link-flow 1.2s ease-in-out .7s 1 both;
}
.tg-result-guide[data-motion-enabled="true"] .tg-result-guide-step[data-stage="2"] .tg-result-guide-connector::before{
  animation-delay:2.2s;
}
.tg-scene[data-motion-enabled="true"] .tg-scene-orbit-dot{
  animation:tg-scene-orbit-pass 8s linear 1 forwards;
}
.tx-role-story[data-motion-enabled="true"] .tx-role-art::before{
  animation:tg-role-halo 2.6s ease-out 1 both;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-hero-art{
  animation:tg-ambient-pan 10s ease-in-out 1 forwards;
}
.tg-scene[data-motion-enabled="true"] .tg-scene-art,
.tg-brand-hero[data-motion-enabled="true"] .tg-scene-art{
  animation:tg-scene-art-settle 8s ease-in-out 1 forwards;
}
.tg-scene[data-motion-enabled="true"] .tg-scene-art[data-art-source="local-png"]::before,
.tg-brand-hero[data-motion-enabled="true"] .tg-hero-art::before{
  animation:tg-scene-ambient 10s ease-in-out 1 forwards;
}
.tg-scene[data-motion-enabled="true"] .tg-scene-art[data-art-source="local-png"]::after,
.tg-brand-hero[data-motion-enabled="true"] .tg-hero-art::after{
  animation:tg-light-sweep 10s ease-in-out 1 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-body{
  animation:tg-nora-greet 6s ease-in-out 2 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-orbit{
  animation:tg-nora-orbit-sway 10s ease-in-out 1 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-spark{
  animation:tg-nora-spark-drift 6s ease-in-out 1 forwards;
}
.tg-brand-hero[data-motion-enabled="true"] .tg-nora-spark-b{
  animation-delay:.5s;
}
[data-motion-enabled="true"] .tg-motion-card,
.tx-exc-graphics .tx-exc-card,
.tx-exc-graphics .tx-exc-env-tile{
  transition:box-shadow 180ms ease-out,outline-color 180ms ease-out;
}
[data-motion-enabled="true"] .tg-motion-card::before,
.tx-exc-graphics .tx-exc-card::before,
.tx-exc-graphics .tx-exc-env-tile::before{
  animation:tg-card-enter 2.6s ease-out 1 backwards;
  animation-delay:var(--tg-enter-delay,0ms);
}
[data-motion-enabled="true"].tg-flow .tg-step.active::after{
  animation:tg-step-enter 2.6s ease-out 1 backwards;
}
[data-motion-enabled="true"] .tg-impurity-grid>li.tg-motion-card:nth-child(3n+2),
[data-motion-enabled="true"] .tg-assay-grid>li.tg-motion-card:nth-child(3n+2),
.tx-exc-graphics .tx-exc-card:nth-child(3n+2),
.tx-exc-graphics .tx-exc-env-tile:nth-child(3n+2){--tg-enter-delay:55ms;}
[data-motion-enabled="true"] .tg-impurity-grid>li.tg-motion-card:nth-child(3n),
[data-motion-enabled="true"] .tg-assay-grid>li.tg-motion-card:nth-child(3n),
.tx-exc-graphics .tx-exc-card:nth-child(3n),
.tx-exc-graphics .tx-exc-env-tile:nth-child(3n){--tg-enter-delay:110ms;}
@media(hover:hover) and (pointer:fine){
  [data-motion-enabled="true"] .tg-motion-card:hover{
    box-shadow:0 10px 28px #172B3A1A;
  }
  .tx-exc-graphics .tx-exc-card:hover:not(:focus-within),
  .tx-exc-graphics .tx-exc-env-tile:hover:not(:focus-within){
    box-shadow:0 7px 22px #172B3A12;outline-color:#ADC5CF;
  }
  .tg-record:hover,.tg-note:hover,.tg-next:hover,.tg-result:hover{
    box-shadow:0 8px 24px #172B3A0D;border-color:#9ABEC4;
  }
  .tg-flow .tg-step:hover{
    border-color:#8AB8BE;background-color:#F0F7F7;
  }
}
""" if enabled else ""
    if enabled:
        # Selection activates decoration; widths, values and graph paths do not move.
        rules += (_RESULT_TAB_ART + "{animation:tg-menu-icon-greet 2.6s ease-in-out 1 both;}\n" +
                  _RESULT_ACTIVE + " .tg-result-section-art img{animation:tg-menu-icon-greet 2.8s ease-in-out 1 both;}\n" +
                  _RESULT_ACTIVE_CARDS + "::after{animation:tg-card-enter 3s ease-out 1 both;}\n")
    # Base rules keep text-bearing containers visible from the first frame.
    # Only empty pseudo-elements carry card highlights. Scene decoration sits
    # behind content and does not capture clicks, focus or pointer movement.
    base = """
.tg-motion-card,.tg-flow .tg-step,
.tg-result-guide,.tg-result-guide .tg-result-guide-step,
.tx-exc-graphics .tx-exc-card,.tx-exc-graphics .tx-exc-env-tile{
  opacity:1;animation:none;transform:none;position:relative;isolation:isolate;
}
.tx-exc-graphics .tx-exc-card,.tx-exc-graphics .tx-exc-env-tile{
  outline:1px solid transparent;outline-offset:2px;
}
.tg-motion-card::before,
.tx-exc-graphics .tx-exc-card::before,
.tx-exc-graphics .tx-exc-env-tile::before{
  content:"";position:absolute;inset:-3px;z-index:-1;pointer-events:none;
  border:1px solid #B2CAD8;border-radius:inherit;box-shadow:0 0 0 3px #719CAF12;opacity:0;
}
.tg-motion-card::before{border-radius:18px;}
.tg-result-guide .tg-result-guide-step::after{
  content:"";position:absolute;inset:0;z-index:1;pointer-events:none;
  border:2px solid #55A6B2;border-radius:inherit;
  box-shadow:0 0 0 3px #5BA4B31A;opacity:0;
}
.tg-result-guide-marker,.tg-result-guide-marker .tg-icon,
.tg-result-guide-number,.tg-result-guide-copy,
.tg-result-guide-halo,.tg-result-guide-connector{
  opacity:1;animation:none;transform:none;
}
.tg-result-guide-halo::before{
  content:"";position:absolute;inset:0;pointer-events:none;opacity:0;
  border:1px solid #3BA6B3;border-radius:inherit;box-shadow:0 0 0 3px #57B4BE1F;
}
.tg-result-guide-connector::before{
  content:"";position:absolute;left:0;top:-2px;width:5px;height:5px;
  pointer-events:none;border-radius:50%;background:#188994;box-shadow:0 0 0 3px #3CACBA1A;opacity:0;
}
.tg-scene-orbit,.tg-scene-orbit-dot{pointer-events:none;user-select:none;}
.tg-scene-orbit-dot{position:absolute;inset:0;transform-origin:center;opacity:.65;}
.tg-scene-orbit-dot::before{
  content:"";position:absolute;left:calc(50% - 3px);top:-3px;width:6px;height:6px;box-sizing:border-box;
  border:1px solid #FFFFFF;border-radius:50%;background:#3A9FAE;box-shadow:0 0 0 4px #78C7D02B;
}
.tx-role-art::before{
  content:"";position:absolute;inset:10%;z-index:-1;pointer-events:none;
  border:1px solid #71BCC5;border-radius:50%;opacity:0;
  background:radial-gradient(ellipse,#9DE0E329,transparent 70%);box-shadow:0 0 0 5px #79C6CD14;
}

.tg-flow .tg-step::after{
  content:"";position:absolute;inset:0;pointer-events:none;
  border:1px solid #8EADB9;border-radius:inherit;box-shadow:0 0 0 3px #719CAF12;opacity:0;
}
.tg-scene{position:relative;isolation:isolate;}
.tg-scene .tg-scene-art,.tg-brand-hero .tg-scene-art{
  transform-origin:50% 60%;
}
.tg-scene .tg-scene-art[data-art-source="local-png"]::before,
.tg-brand-hero .tg-hero-art::before{
  content:"";position:absolute;inset:2%;z-index:1;pointer-events:none;opacity:0;
  border-radius:inherit;
  background:radial-gradient(ellipse at 72% 46%,#56BFCB35 0%,#A9DCE01A 30%,transparent 64%),
    radial-gradient(circle at 18% 24%,#A4CEDC 0 1.5px,transparent 2.5px),
    radial-gradient(circle at 82% 18%,#C4D9E0 0 2px,transparent 3px),
    radial-gradient(circle at 91% 72%,#9AC8D4 0 1.5px,transparent 2.5px),
    radial-gradient(circle at 30% 85%,#B7D8DE 0 1px,transparent 2px);
}
.tg-brand-hero .tg-hero-art::before{z-index:0;}
.tg-scene .tg-scene-art[data-art-source="local-png"]::after,
.tg-brand-hero .tg-hero-art::after{
  content:"";position:absolute;inset:0;z-index:1;pointer-events:none;opacity:0;
  border-radius:inherit;
  background:linear-gradient(108deg,transparent 28%,#BADCE91A 42%,#FFFFFF38 48%,#BADCE91A 54%,transparent 68%);
}
.tg-brand-hero .tg-hero-art::after{z-index:0;}
.tg-motion-card:focus-within,.tg-record:focus-within,.tg-note:focus-within,
.tg-next:focus-within,.tg-result:focus-within,
.tx-exc-graphics .tx-exc-card:focus-within,.tx-exc-graphics .tx-exc-env-tile:focus-within{
  outline:2px solid #168C94;outline-offset:3px;box-shadow:0 0 0 5px #168C9414;
}
"""
    base += (_RESULT_CARDS + "{position:relative;isolation:isolate;opacity:1;animation:none;transform:none;}\n" +
             _RESULT_CARDS + '::after{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;'
             'border:1px solid #8EADB9;border-radius:inherit;box-shadow:inset 0 0 0 2px #719CAF12;opacity:0;}\n' +
             '.tg-result-section-copy{opacity:1;animation:none;transform:none;}\n')
    # A disabled rerun must also stop effects from any previously emitted CSS.
    # Both hover subjects and pseudo-elements are explicit, so disabling motion
    # cannot leave an animated edge, glow or PNG active by selector specificity.
    stop_selectors = """
.st-key-analysis-navigation button[data-variant="segmented_control"]::before,
.st-key-analysis-navigation button[data-variant="segmented_control"]:hover::before,
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"])::before,
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]):hover::before,
.tg-result-guide,.tg-result-guide:hover,
.tg-result-guide .tg-result-guide-step,.tg-result-guide .tg-result-guide-step:hover,
.tg-result-guide .tg-result-guide-step::before,.tg-result-guide .tg-result-guide-step::after,
.tg-result-guide .tg-result-guide-step:hover::before,.tg-result-guide .tg-result-guide-step:hover::after,
.tg-result-guide-halo::before,.tg-result-guide-halo:hover::before,
.tg-result-guide-connector::before,.tg-result-guide-connector:hover::before,
.tg-scene-orbit,.tg-scene-orbit-dot,.tg-scene-orbit-dot::before,
.tx-role-art::before,.tx-role-art:hover::before,
.tg-brand-hero .tg-hero-art,.tg-brand-hero .tg-hero-art::before,
.tg-brand-hero .tg-hero-art::after,.tg-brand-hero .tg-scene-art,
.tg-brand-hero .tg-scene-art:hover,
.tg-scene,.tg-scene:hover,
.tg-scene .tg-scene-art,.tg-scene .tg-scene-art:hover,
.tg-scene .tg-scene-art::before,.tg-scene .tg-scene-art::after,
.tg-scene .tg-scene-art:hover::before,.tg-scene .tg-scene-art:hover::after,
.tg-motion-card,.tg-motion-card:hover,.tg-motion-card::before,
.tg-flow .tg-step,.tg-flow .tg-step:hover,.tg-flow .tg-step::after,
.tg-nora-scene,.tg-nora-scene *,
.tx-exc-graphics .tx-exc-card,.tx-exc-graphics .tx-exc-card:hover,
.tx-exc-graphics .tx-exc-card::before,.tx-exc-graphics .tx-exc-card:hover::before,
.tx-exc-graphics .tx-exc-env-tile,.tx-exc-graphics .tx-exc-env-tile:hover,
.tx-exc-graphics .tx-exc-env-tile::before,.tx-exc-graphics .tx-exc-env-tile:hover::before
""".strip()
    stop_selectors += (',\n.st-key-sar-results-graphics [role="tab"]::before,'
                       '\n.st-key-sar-results-graphics [role="tab"]:hover::before,'
                       '\n.tg-result-section-art img,\n.tg-result-section-art:hover img,\n.tg-result-section-copy,'
                       '\n' + _RESULT_CARDS + ',\n' + _RESULT_CARDS + '::after,\n' + _RESULT_CARDS + ':hover::after')
    stop_declarations = "animation:none!important;transition:none!important;transform:none!important;"
    decorations = """
.tg-result-guide .tg-result-guide-step::after,
.tg-result-guide-halo::before,.tg-result-guide-connector::before,
.tx-role-art::before,
.tg-scene .tg-scene-art[data-art-source="local-png"]::before,
.tg-scene .tg-scene-art[data-art-source="local-png"]::after,
.tg-brand-hero .tg-hero-art::before,.tg-brand-hero .tg-hero-art::after,
.tg-motion-card::before,.tg-flow .tg-step::after,
.tx-exc-graphics .tx-exc-card::before,.tx-exc-graphics .tx-exc-env-tile::before
""".strip()
    decorations += ',\n' + _RESULT_CARDS + '::after'
    hover_reset = """
.tg-motion-card:hover{box-shadow:none!important;}
.tx-exc-graphics .tx-exc-card:hover:not(:focus-within),
.tx-exc-graphics .tx-exc-env-tile:hover:not(:focus-within){
  box-shadow:0 3px 12px #1A445009!important;outline-color:transparent!important;
}
"""
    stopped = (stop_selectors + "{" + stop_declarations + "}\n" +
               decorations + "{opacity:0!important;}\n" + hover_reset)
    if not enabled:
        rules = stopped
    # Per-scene false attributes take precedence even when global motion is on.
    overrides = """
.tg-result-guide[data-motion-enabled="false"],.tg-result-guide[data-motion-enabled="false"]:hover,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step:hover,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step::before,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step::after,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step:hover::before,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step:hover::after,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-halo::before,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-connector::before,
.tx-role-story[data-motion-enabled="false"] .tx-role-art::before{
  animation:none!important;transition:none!important;transform:none!important;
}
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-step::after,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-halo::before,
.tg-result-guide[data-motion-enabled="false"] .tg-result-guide-connector::before,
.tx-role-story[data-motion-enabled="false"] .tx-role-art::before{
  opacity:0!important;
}
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art,
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art::before,
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art::after,
.tg-brand-hero[data-motion-enabled="false"] .tg-scene-art,
.tg-brand-hero[data-motion-enabled="false"] .tg-scene-art:hover,
.tg-scene[data-motion-enabled="false"],.tg-scene[data-motion-enabled="false"]:hover,
.tg-scene[data-motion-enabled="false"] .tg-scene-art::before,
.tg-scene[data-motion-enabled="false"] .tg-scene-art::after,
.tg-scene[data-motion-enabled="false"] .tg-scene-art,
.tg-scene[data-motion-enabled="false"] .tg-scene-art:hover,
.tg-scene[data-motion-enabled="false"] .tg-scene-orbit,
.tg-scene[data-motion-enabled="false"] .tg-scene-orbit-dot,
.tg-scene[data-motion-enabled="false"] .tg-scene-orbit-dot::before,
[data-motion-enabled="false"] .tg-motion-card,
[data-motion-enabled="false"] .tg-motion-card:hover,
[data-motion-enabled="false"] .tg-motion-card::before,
.tg-flow[data-motion-enabled="false"] .tg-step,
.tg-flow[data-motion-enabled="false"] .tg-step::after,
[data-motion-enabled="false"] .tg-nora-scene,
[data-motion-enabled="false"] .tg-nora-scene *{
  animation:none!important;transition:none!important;transform:none!important;
}
.tg-scene[data-motion-enabled="false"] .tg-scene-art[data-art-source="local-png"]::before,
.tg-scene[data-motion-enabled="false"] .tg-scene-art[data-art-source="local-png"]::after,
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art::before,
.tg-brand-hero[data-motion-enabled="false"] .tg-hero-art::after{
  opacity:0!important;
}
"""
    overrides += "\n@media(prefers-reduced-motion:reduce){\n" + stopped + "\n}\n"
    overrides += """
@media(hover:none),(pointer:coarse){
  .tg-motion-card:hover,.tg-flow .tg-step:hover,
  .tx-exc-graphics .tx-exc-card:hover,.tx-exc-graphics .tx-exc-env-tile:hover{
    transition:none!important;transform:none!important;
  }
}
"""
    policy = "enabled" if enabled else "disabled"
    st.html(f'<style data-motion-policy="{policy}">{rules}{base}{overrides}</style>')
