"""Decorative PNG headings and native-card styling for existing SAR results."""
from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from presentation.visual_assets import _cached_asset_uri, _file_version, _MAX_ASSET_BYTES


_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"
RESULT_ASSETS = {
    kind: _ASSET_DIR / f"result-{kind}-v1.png"
    for kind in ("evidence", "properties", "impurities", "export")
}


def result_asset_uri(kind: str) -> str | None:
    """Read a registered local static PNG without querying another service."""
    if not isinstance(kind, str) or kind not in RESULT_ASSETS:
        return None
    try:
        candidate = Path(RESULT_ASSETS[kind]).resolve(strict=True)
        if not candidate.is_relative_to(_ASSET_DIR.resolve(strict=True)) or not candidate.is_file():
            return None
        info = candidate.stat()
        if not 45 <= info.st_size <= _MAX_ASSET_BYTES:
            return None
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    return _cached_asset_uri(str(candidate), _file_version(info))


# Nested native tabs retain their own design and original navigation behaviour.
_TAB_LIST = '.st-key-sar-results-graphics [role="tablist"]:not([role="tabpanel"] [role="tablist"])'
_TAB = _TAB_LIST + ' >[role="tab"]'
_STYLE = """
.st-key-sar-results-graphics{min-width:0;max-width:100%;}
@TABLIST@{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;min-height:0;height:auto;width:100%;max-width:100%;min-width:0;padding:4px 2px 9px;overflow:visible;mask-image:none;-webkit-mask-image:none;box-sizing:border-box;}
@TAB@{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;width:100%;min-width:0;max-width:100%;min-height:92px;height:auto;flex:none;padding:13px 10px 17px;border-radius:13px;box-sizing:border-box;white-space:normal;text-align:center;font-size:16px;font-weight:600;line-height:1.5;overflow:visible;}
@TAB@:not(:disabled):not([aria-disabled="true"]):not([data-disabled]):not(:focus-visible):not([data-focus-visible]){border:1px solid #C9DCE3;background:#FFFFFF;color:#294B5B;}
@TAB@ [data-testid="stMarkdownContainer"],@TAB@ p{min-width:0;max-width:100%;white-space:normal;word-break:keep-all;overflow-wrap:anywhere;text-overflow:clip;overflow:visible;margin:0;font-size:16px;font-weight:600;line-height:1.5;text-align:center;}
@TAB@::before{content:"";display:block;width:32px;height:32px;flex:0 0 32px;border-radius:50%;background:#E8F2F4;background-position:center;background-repeat:no-repeat;background-size:contain;pointer-events:none;}
@TAB@[aria-selected="true"]:not(:disabled):not([aria-disabled="true"]):not([data-disabled]):not(:focus-visible):not([data-focus-visible]){border:2px solid #168C94;background:#EAF6F5;color:#105E66;}
@TAB@[aria-selected="true"]::after{content:"";position:absolute;left:36%;right:36%;bottom:6px;height:3px;border-radius:3px;background:#168C94;pointer-events:none;}
@TAB@[aria-selected="true"]:is(:disabled,[aria-disabled="true"],[data-disabled])::after{content:none;}
/* The floating one-row underline is replaced by each selected card's marker. */
.st-key-sar-results-graphics [data-baseweb="tab-highlight"]:not([role="tabpanel"] [data-baseweb="tab-highlight"]){display:none;}
.tg-result-section{display:flex;align-items:center;gap:15px;min-width:0;margin:10px 0 18px;padding:17px 19px;border:1px solid #D7E5EA;border-radius:14px;background:#FFFFFF;box-sizing:border-box;}
.tg-result-section .tg-result-section-art{display:grid;place-items:center;width:44px;height:44px;flex:0 0 44px;pointer-events:none;user-select:none;}
.tg-result-section .tg-result-section-art img{display:block;width:44px;height:44px;object-fit:contain;pointer-events:none;user-select:none;}
.tg-result-section .tg-result-section-art[data-art-source="css-fallback"]{border-radius:14px;background:radial-gradient(circle at 35% 30%,#CBE5E9,#EAF4F6);border:1px solid #D5E6EB;}
.tg-result-section .tg-result-section-copy{min-width:0;flex:1;}
.tg-result-section .tg-result-section-copy h3{margin:0;padding:0;color:#234957;font-size:21px;font-weight:650;line-height:1.45;word-break:keep-all;overflow-wrap:anywhere;}
.tg-result-section .tg-result-section-copy p{margin:6px 0 0;padding:0;max-width:82ch;color:#456471;font-size:15px;line-height:1.75;white-space:pre-wrap;word-break:keep-all;overflow-wrap:anywhere;}
/* Card surfaces change, while values and outcome/source colours stay native. */
.st-key-sar-results-graphics [data-testid="stMetric"]{min-width:0;max-width:100%;padding:16px 18px;border:1px solid #D7E5EA;border-radius:14px;background:#FFFFFF;box-sizing:border-box;}
.st-key-sar-results-graphics [data-testid="stMetricLabel"] [data-testid="stMarkdownContainer"],
.st-key-sar-results-graphics [data-testid="stMetricLabel"] p{font-size:15px;line-height:1.6;white-space:normal;overflow-wrap:anywhere;overflow:visible;text-overflow:clip;}
.st-key-sar-results-graphics [data-testid="stMetricValue"],
.st-key-sar-results-graphics [data-testid="stMetricValue"] [data-testid="stMarkdownContainer"],
.st-key-sar-results-graphics [data-testid="stMetricValue"] p{max-width:100%;white-space:normal;overflow-wrap:anywhere;overflow:visible;text-overflow:clip;}
.st-key-sar-results-graphics [data-testid="stMetric"] [data-testid="stMetricValue"] p{font-size:inherit;line-height:1.4;}
.st-key-sar-results-graphics [data-testid="stMetricValue"]{font-size:clamp(24px,2.4vw,32px);}
.st-key-sar-results-graphics :is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"],.st-key-sar-reaction-detail){position:relative;min-width:0;padding:20px;border:1px solid #D7E5EA;border-radius:14px;background:#FFFFFF;box-sizing:border-box;}
.st-key-sar-results-graphics :is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"])::before{content:"";position:absolute;right:16px;top:16px;width:28px;height:28px;pointer-events:none;background-repeat:no-repeat;background-position:center;background-size:contain;}
.st-key-sar-results-graphics [class*="st-key-sar-property-"]::before{background-image:var(--tg-result-properties);}
.st-key-sar-results-graphics [class*="st-key-sar-export-"]::before{background-image:var(--tg-result-export);}
.st-key-sar-results-graphics :is([class*="st-key-sar-property-"],[class*="st-key-sar-export-"]) [data-testid="stMarkdownContainer"] h4{padding-right:36px;font-size:18px;line-height:1.5;}
.st-key-sar-results-graphics [data-testid="stVerticalBlockBorderWrapper"],
.st-key-sar-results-graphics [data-testid="stExpander"],
.st-key-sar-results-graphics [data-testid="stDataFrame"],
.st-key-sar-results-graphics [data-testid="stTable"]{min-width:0;max-width:100%;border:1px solid #D7E5EA;border-radius:14px;background:#FFFFFF;box-sizing:border-box;}
.st-key-sar-results-graphics [data-testid="stMarkdownContainer"] p,
.st-key-sar-results-graphics [data-testid="stMarkdownContainer"] li{font-size:16px;line-height:1.75;white-space:normal;overflow-wrap:anywhere;}
.st-key-sar-results-graphics [data-testid="stCaptionContainer"] p{font-size:15px;line-height:1.75;white-space:normal;overflow-wrap:anywhere;}
.st-key-sar-results-graphics [data-testid="stExpander"] summary{min-height:46px;padding-block:12px;}
.st-key-sar-results-graphics [data-testid="stExpander"] summary p{font-size:15px;line-height:1.6;}
.st-key-sar-results-graphics [data-testid="stTable"] :is(th,td),
.st-key-sar-results-graphics [data-testid="stMarkdownContainer"] :is(th,td){padding:12px 14px;white-space:normal;overflow-wrap:anywhere;line-height:1.7;vertical-align:top;}
.st-key-sar-results-graphics [data-testid="stTable"] th,
.st-key-sar-results-graphics [data-testid="stMarkdownContainer"] th{font-size:15px;font-weight:650;}
.st-key-sar-results-graphics [data-testid="stTable"] td,
.st-key-sar-results-graphics [data-testid="stMarkdownContainer"] td{font-size:16px;}
.st-key-sar-results-graphics [data-testid="stText"] pre,
.st-key-sar-results-graphics [data-testid="stCodeBlock"] pre{font-size:14px;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere;}
@media(max-width:640px){
 @TABLIST@{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}
 @TAB@{min-height:82px;padding:12px 9px 16px;}
 .tg-result-section{align-items:flex-start;gap:12px;padding:15px;margin-bottom:15px;}
 .tg-result-section .tg-result-section-copy h3{font-size:19px;}
 .st-key-sar-results-graphics [data-testid="stMetric"]{padding:14px 12px;}
}
""".replace("@TABLIST@", _TAB_LIST).replace("@TAB@", _TAB)


def install_result_styles() -> None:
    """Accent the existing four native tabs without changing widget state."""
    variables, rules = [], []
    for index, kind in enumerate(RESULT_ASSETS, 1):
        uri = result_asset_uri(kind)
        if uri is None:
            continue
        variables.append(f'--tg-result-{kind}:url("{uri}");')
        rules.append(_TAB + f':nth-child({index})::before' +
                     '{background-image:var(--tg-result-' + kind + ');background-color:transparent;border-radius:0;}')
    assets = '.st-key-sar-results-graphics{' + "".join(variables) + '}'
    st.html('<style data-result-design="native-png-cards">' + _STYLE + assets + "".join(rules) + '</style>')


def render_result_heading(kind: str, title, subtitle=None) -> None:
    """Render caller-localized text and decorative art, never derived results."""
    if not isinstance(kind, str) or kind not in RESULT_ASSETS:
        return
    uri = result_asset_uri(kind)
    source = "local-png" if uri else "css-fallback"
    image = ('<img src="' + escape(uri, quote=True) + '" width="44" height="44" '
             'alt="" aria-hidden="true" data-decorative="true" draggable="false" decoding="async">') if uri else ""
    description = '<p>' + escape(str(subtitle), quote=True) + '</p>' if subtitle is not None else ""
    st.html('<section class="tg-result-section" data-area="' + escape(kind, quote=True) + '">'
            '<div class="tg-result-section-art" data-art-source="' + source + '" aria-hidden="true" data-decorative="true">' + image + '</div>'
            '<div class="tg-result-section-copy"><h3>' + escape(str(title), quote=True) + '</h3>' + description + '</div></section>')
