"""PNG accents for native navigation; widget labels and values stay native."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from presentation.visual_assets import _cached_asset_uri, _file_version, _MAX_ASSET_BYTES


_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"
NAV_ASSETS = {
    scene: _ASSET_DIR / f"nav-{scene}-v1.png"
    for scene in ("structure", "impurity", "excipient", "dissolution", "project")
}


def nav_asset_uri(scene: str) -> str | None:
    """Load one registered local PNG through the existing static-image guard."""
    if not isinstance(scene, str):
        return None
    scene = "impurity" if scene == "evidence" else scene
    if scene not in NAV_ASSETS:
        return None
    try:
        candidate = Path(NAV_ASSETS[scene]).resolve(strict=True)
        if not candidate.is_relative_to(_ASSET_DIR.resolve(strict=True)) or not candidate.is_file():
            return None
        info = candidate.stat()
        if not 45 <= info.st_size <= _MAX_ASSET_BYTES:
            return None
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    return _cached_asset_uri(str(candidate), _file_version(info))


_STYLE = """
/* Only these two existing native widgets become navigation cards. */
.st-key-analysis-navigation,.st-key-workspace-navigation{min-width:0;max-width:100%;}
.st-key-analysis-navigation [data-testid="stElementContainer"]:has(>[data-testid="stButtonGroup"]),
.st-key-analysis-navigation [data-testid="stButtonGroup"]{width:100%;max-width:100%;min-width:0;}
.st-key-analysis-navigation [data-testid="stButtonGroup"] :is([role="radiogroup"],[role="group"]):has(>button[data-variant="segmented_control"]){display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;width:100%;max-width:100%;min-width:0;overflow:visible;padding:4px 2px 8px;margin:0;mask-image:none;-webkit-mask-image:none;box-sizing:border-box;}
.st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"]{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;min-height:96px;height:auto;min-width:0;max-width:100%;width:100%;flex:none;padding:12px 10px 16px;border-radius:13px;box-sizing:border-box;white-space:normal;text-align:center;line-height:1.45;overflow:visible;}
.st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"]:not([data-disabled]):not(:disabled):not([aria-disabled="true"]):not([data-focus-visible]):not(:focus-visible){border:1px solid #C9DCE3;background:#FFFFFF;color:#294B5B;}
.st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"] [data-testid="stMarkdownContainer"],
.st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"] p{max-width:100%;min-width:0;white-space:normal;word-break:keep-all;overflow-wrap:anywhere;text-overflow:clip;overflow:visible;text-align:center;font-size:16px;font-weight:600;line-height:1.45;margin:0;}
.st-key-analysis-navigation button[data-variant="segmented_control"]::before{content:"";display:block;width:36px;height:36px;flex:0 0 36px;pointer-events:none;background:#E8F2F4;background-repeat:no-repeat;background-position:center;background-size:contain;border-radius:50%;}
.st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-selected]:not([data-disabled]):not(:disabled):not([aria-disabled="true"]):not([data-focus-visible]):not(:focus-visible){border:2px solid #168C94;background:#EAF6F5;color:#105E66;}
.st-key-analysis-navigation button[data-variant="segmented_control"][data-selected]::after{content:"";position:absolute;bottom:6px;left:35%;right:35%;height:3px;border-radius:3px;background:#168C94;pointer-events:none;}
.st-key-analysis-navigation button[data-variant="segmented_control"][data-selected]:is([data-disabled],:disabled,[aria-disabled="true"])::after{content:none;}
/* Preserve the native radio input, circle, keyboard focus and disabled state. */
.st-key-workspace-navigation [data-testid="stElementContainer"]:has(>[data-testid="stRadio"]),
.st-key-workspace-navigation [data-testid="stRadio"]{width:100%;max-width:100%;min-width:0;}
.st-key-workspace-navigation [data-testid="stRadio"] [role="radiogroup"]{display:flex;flex-direction:column;gap:9px;width:100%;max-width:100%;min-width:0;}
.st-key-workspace-navigation [data-testid="stRadio"] [role="radiogroup"]>div{width:100%;min-width:0;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]){position:relative;display:flex;align-items:center;gap:10px;min-height:76px;width:100%;max-width:100%;min-width:0;padding:12px 11px;border-radius:12px;box-sizing:border-box;white-space:normal;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]):not(:has(input:disabled)):not([aria-disabled="true"]):not(:has(input:focus-visible)){border:1px solid #C9DCE3;background:#FFFFFF;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"])::before{content:"";display:block;width:32px;height:32px;flex:0 0 32px;pointer-events:none;background:#E8F2F4;background-repeat:no-repeat;background-position:center;background-size:contain;border-radius:50%;}
.st-key-workspace-navigation [data-testid="stRadio"] label[data-testid="stRadioOption"]>div{min-width:0;flex:1;gap:8px;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]) [data-testid="stMarkdownContainer"],
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]) p{min-width:0;max-width:100%;margin:0;white-space:normal;word-break:keep-all;overflow-wrap:anywhere;overflow:visible;text-overflow:clip;font-size:16px;font-weight:600;line-height:1.5;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]):has(input:checked):not(:has(input:disabled)):not([aria-disabled="true"]):not(:has(input:focus-visible)){border:2px solid #168C94;background:#EAF6F5;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]):has(input:checked)::after{content:"";position:absolute;bottom:5px;left:calc(50% - 14px);width:28px;height:3px;border-radius:3px;background:#168C94;pointer-events:none;}
.st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]):has(input:disabled)::after{content:none;}
@media(max-width:640px){
 .st-key-analysis-navigation [data-testid="stButtonGroup"] :is([role="radiogroup"],[role="group"]):has(>button[data-variant="segmented_control"]){grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}
 .st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"]{flex-direction:row;justify-content:flex-start;gap:9px;min-height:68px;height:auto;padding:12px 11px 15px;min-width:0;}
 .st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"]:last-child{grid-column:1/-1;}
 .st-key-analysis-navigation button[data-variant="segmented_control"]::before{width:28px;height:28px;flex-basis:28px;}
 .st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"] [data-testid="stMarkdownContainer"],
 .st-key-analysis-navigation [data-testid="stButtonGroup"] button[data-variant="segmented_control"] p{font-size:15px;line-height:1.5;text-align:left;}
 .st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]){min-height:68px;padding:11px 10px;gap:8px;}
 .st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"])::before{width:28px;height:28px;flex-basis:28px;}
 .st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]) [data-testid="stMarkdownContainer"],
 .st-key-workspace-navigation [data-testid="stRadio"] label:is([data-testid="stRadioOption"],[data-baseweb="radio"]) p{font-size:15px;}
}
"""


def install_navigation_styles() -> None:
    """Accent existing native controls without replacing labels or callbacks."""
    variables, rules = [], []
    for index, scene in enumerate(NAV_ASSETS, 1):
        uri = nav_asset_uri(scene)
        if uri is None:
            continue
        # The validated encoder emits base64 only; no user text enters CSS URLs.
        variables.append(f'--tg-nav-{scene}:url("{uri}");')
        rules.append(f'.st-key-analysis-navigation button[data-variant="segmented_control"]:nth-child({index})::before'
                     '{background-image:var(--tg-nav-' + scene + ');background-color:transparent;border-radius:0;}')
        if scene in {"structure", "impurity"}:
            position = 1 if scene == "structure" else 2
            rules.append(f'.st-key-workspace-navigation [data-testid="stRadio"] label[data-baseweb="radio"]:nth-of-type({position})::before'
                         '{background-image:var(--tg-nav-' + scene + ');background-color:transparent;border-radius:0;}')
            rules.append(f'.st-key-workspace-navigation [data-testid="stRadio"] [role="radiogroup"]>div:nth-child({position})>label[data-testid="stRadioOption"]::before'
                         '{background-image:var(--tg-nav-' + scene + ');background-color:transparent;border-radius:0;}')
    assets = '.st-key-analysis-navigation,.st-key-workspace-navigation{' + "".join(variables) + '}'
    st.html('<style data-navigation-design="native-png-cards">' + _STYLE + assets + "".join(rules) + '</style>')
