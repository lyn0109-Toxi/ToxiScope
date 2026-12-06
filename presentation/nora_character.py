"""Local NORA guide artwork: interface decoration, never an analysis state."""
from __future__ import annotations

import base64
from html import escape
from pathlib import Path

from presentation.i18n import t
from presentation.motion import motion_asset_uri


_NORA_ASSET = Path(__file__).resolve().parents[1] / "assets" / "nora-guide.png"

_STYLE = """<style>
.tg-nora-scene{position:relative;isolation:isolate;box-sizing:border-box;width:100%;max-width:250px;aspect-ratio:1;margin:0;min-width:0;}
.tg-nora-visual{position:absolute;inset:0 0 24px;pointer-events:none;}
.tg-nora-visual::before{content:"";position:absolute;inset:8% 3% 1%;border-radius:50%;background:radial-gradient(ellipse,#2BAAA02B 0%,#197C8314 45%,transparent 70%);}
.tg-nora-body{position:absolute;z-index:2;inset:0 6% 0;transform-origin:50% 75%;will-change:auto;}
.tg-nora-body img,.tg-nora-body>svg{display:block;width:100%;height:100%;object-fit:contain;user-select:none;}
.tg-nora-orbit{position:absolute;inset:8% 0 0;width:100%;height:92%;z-index:1;transform-origin:center;opacity:.8;}
.tg-nora-spark{position:absolute;z-index:3;width:8px;height:8px;background:#65D1D0;border-radius:2px;box-shadow:0 0 12px #65D1D044;transform:rotate(45deg);}
.tg-nora-spark-a{left:8%;top:24%;}.tg-nora-spark-b{right:7%;top:56%;width:5px;height:5px;background:#D4B580;}
.tg-nora-caption{position:absolute;bottom:0;left:0;right:0;display:flex;justify-content:center;align-items:center;gap:7px;white-space:nowrap;line-height:1.4;}
.tg-nora-caption b{display:inline-block;border:1px solid #92D6D04D;background:#122F3F;padding:3px 8px;border-radius:7px;color:#D8F5F1;font-size:10px;font-weight:650;letter-spacing:1.4px;}
.tg-nora-caption span{font-size:10px;color:#C4DCE3;letter-spacing:.1px;}
.tg-nora-scene[data-compact="true"] .tg-nora-visual{bottom:16px;}
.tg-nora-scene[data-compact="true"] .tg-nora-caption b{padding:1px 5px;font-size:8px;border-radius:4px;letter-spacing:1px;}
.tg-nora-scene[data-compact="true"] .tg-nora-caption span{display:none;}
.tg-nora-scene[data-compact="true"] .tg-nora-spark{width:4px;height:4px;}
@media(max-width:640px){.tg-nora-caption{gap:0;}.tg-nora-caption span{display:none;}.tg-nora-caption b{font-size:8px;padding:2px 6px;}.tg-nora-visual{bottom:20px;}}
</style>"""

# A small local vector alternative keeps the guide visible when optional PNG
# artwork is missing. It has no chemical, assay or calculation meaning.
_FALLBACK = """<svg viewBox="0 0 180 200" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="shield" x2="1" y2="1"><stop stop-color="#EAF6FF"/><stop offset="1" stop-color="#89C8F5"/></linearGradient><linearGradient id="ribbon" x2="1" y2="1"><stop stop-color="#57D9FF"/><stop offset=".55" stop-color="#0D73D9"/><stop offset="1" stop-color="#38B9F8"/></linearGradient></defs>
<ellipse cx="65" cy="183" rx="18" ry="10" fill="#F1F7FC"/><ellipse cx="116" cy="182" rx="18" ry="10" fill="#F1F7FC"/>
<path d="M90 17L148 45Q158 50 155 75L151 99Q145 145 90 176Q35 145 29 99L25 66Q24 51 34 46Z" fill="url(#shield)" stroke="#9FDBFA" stroke-width="6"/>
<path d="M90 31L137 54Q145 58 142 78L139 100Q132 135 90 160Q48 135 41 100L38 69Q37 61 44 57Z" fill="#ECF7FF" stroke="#D5F1FF" stroke-width="2"/>
<path d="M57 44C20 75 62 85 99 105S148 143 101 165" fill="none" stroke="url(#ribbon)" stroke-width="22" stroke-linecap="round"/>
<ellipse cx="87" cy="70" rx="5" ry="7" fill="#123D95" transform="rotate(-12 87 70)"/><ellipse cx="116" cy="63" rx="5" ry="7" fill="#123D95" transform="rotate(-12 116 63)"/>
<circle cx="88" cy="67" r="1.5" fill="#FFF"/><circle cx="117" cy="60" r="1.5" fill="#FFF"/>
<path d="M30 112q-16-9-16 8q1 16 17 17M151 114q14-19 20-3q14 9-1 19l-18 2" fill="#F5F8FD" stroke="#D8EAF7" stroke-width="2" stroke-linejoin="round"/>
<rect x="16" y="89" width="32" height="30" rx="4" fill="#F3F8FE" stroke="#CADFED" transform="rotate(-8 32 104)"/><rect x="32" y="94" width="10" height="4" rx="2" fill="#F3BA2C"/>
</svg>"""

_ORBIT = """<svg viewBox="0 0 240 240" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg">
<ellipse cx="120" cy="120" rx="108" ry="69" fill="none" stroke="#7BD8D5" stroke-opacity=".32" stroke-width="1" transform="rotate(-28 120 120)"/>
<circle cx="30" cy="166" r="3.5" fill="#7BD8D5"/><circle cx="209" cy="76" r="2.5" fill="#D4B580"/></svg>"""


def _svg_uri(markup: str) -> str:
    # Streamlit sanitizes raw inline SVG. Local data images preserve these
    # decorative vectors without remote assets, scripts or active content.
    return "data:image/svg+xml;base64," + base64.b64encode(markup.encode("utf-8")).decode("ascii")


def nora_character_html(*, compact: bool = False) -> str:
    """Return guide decoration with a bilingual caption and local fallback.

    Motion is supplied by the same parent policy as the surrounding header.
    Rendering this guide does not start a model, network request or computation.
    """
    asset = motion_asset_uri(_NORA_ASSET)
    portrait_uri = asset if asset else _svg_uri(_FALLBACK)
    portrait = f'<img src="{escape(portrait_uri, quote=True)}" alt="" draggable="false" decoding="async">'
    size = "true" if compact else "false"
    source = "local-png" if asset else "local-vector"
    label = escape(t("탐색 안내", "Interface guide"))
    return (_STYLE + f'<figure class="tg-nora-scene" data-character="nora" data-compact="{size}" data-art-source="{source}">'
            + '<div class="tg-nora-visual" data-decorative="true" aria-hidden="true">'
            + f'<img class="tg-nora-orbit" src="{_svg_uri(_ORBIT)}" alt="" draggable="false">'
            + '<span class="tg-nora-spark tg-nora-spark-a"></span><span class="tg-nora-spark tg-nora-spark-b"></span>'
            + f'<div class="tg-nora-body">{portrait}</div></div>'
            + f'<figcaption class="tg-nora-caption"><b>NORA</b><span>{label}</span></figcaption></figure>')
