"""Small, self-contained line icons for labelled review information."""
from html import escape
import base64

import streamlit as st


_PATHS = {
    "molecule": '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9M8 5.3l8 4.4"/>',
    "scan": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5M8 10.5h5M10.5 8v5"/>',
    "document": '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v5h4M9 12h6M9 16h6"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5ZM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    "route": '<circle cx="6" cy="5" r="2"/><circle cx="18" cy="19" r="2"/><path d="M6 7v7a5 5 0 0 0 5 5h5M8 5h7a3 3 0 0 1 0 6h-3"/>',
    "flask": '<path d="M9 3h6M10 3v6L4 19a1.3 1.3 0 0 0 1 2h14a1.3 1.3 0 0 0 1-2L14 9V3M7 15h10"/>',
    "scale": '<path d="M12 3v18M5 21h14M4 6h16M6 6l-4 8h8ZM18 6l-4 8h8Z"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
    "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    "download": '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
    "chart": '<path d="M4 3v18h17M8 16v-5M13 16V7M18 16v-8"/>',
}


def svg_icon(name, size=22):
    """Decorative only: callers provide the adjacent, persistent text label."""
    path = _PATHS.get(name, _PATHS["info"])
    # st.html intentionally strips inline SVG. A self-contained image retains
    # that sanitization boundary and needs neither a remote font nor a CDN.
    source = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
              f'fill="none" stroke="#11777F" stroke-width="1.65" stroke-linecap="round" '
              f'stroke-linejoin="round">{path}</svg>')
    encoded = base64.b64encode(source.encode()).decode("ascii")
    return (f'<img class="tg-icon" width="{int(size)}" height="{int(size)}" '
            f'src="data:image/svg+xml;base64,{encoded}" alt="" aria-hidden="true" />')


def install_visual_styles():
    st.html("""<style>
/* Typography and spacing stay separate from outcome colours and state. */
[data-testid="stMainBlockContainer"]{max-width:1480px;margin-inline:auto;padding-top:4rem;padding-inline:clamp(1rem,3vw,3rem);padding-bottom:4rem;}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] li{font-size:16px;line-height:1.75;max-width:78ch;overflow-wrap:anywhere;}
[data-testid="stMain"] [data-testid="stMetricValue"] p{font-size:inherit;line-height:1.3;max-width:100%;}
[data-testid="stMain"] [data-testid="stMetricLabel"] [data-testid="stMarkdownContainer"]{white-space:normal;overflow:visible;text-overflow:clip;}
.st-key-excipient-profile [data-testid="stMetricValue"]{font-size:clamp(22px,2.4vw,30px);}
.st-key-excipient-profile [data-testid="stMetricValue"] [data-testid="stMarkdownContainer"],
.st-key-excipient-profile [data-testid="stMetricValue"] p{white-space:normal;overflow:visible;text-overflow:clip;overflow-wrap:anywhere;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] li{font-size:15px;line-height:1.7;overflow-wrap:anywhere;}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] :is(h2,h3,h4),
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] :is(h2,h3,h4){line-height:1.4;overflow-wrap:anywhere;}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] :is(ul,ol){padding-inline-start:1.4rem;}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] li+li{margin-top:.35rem;}
[data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p{font-size:15px;line-height:1.55;margin-bottom:.3rem;}
[data-testid="stMain"] :is(input,textarea),
[data-testid="stSidebar"] :is(input,textarea){font-size:16px;line-height:1.6;}
[data-testid="stMain"] [data-baseweb="select"],
[data-testid="stSidebar"] [data-baseweb="select"]{font-size:16px;line-height:1.6;}
[data-testid="stMain"] :is([data-testid="stButton"],[data-testid="stDownloadButton"],[data-testid="stLinkButton"]) :is(button,a),
[data-testid="stSidebar"] :is([data-testid="stButton"],[data-testid="stDownloadButton"],[data-testid="stLinkButton"]) :is(button,a){min-height:44px;font-size:15px;line-height:1.5;white-space:normal;overflow-wrap:anywhere;}
[data-testid="stMain"] :is([data-testid="stCheckbox"],[data-testid="stToggle"]) label,
[data-testid="stSidebar"] :is([data-testid="stCheckbox"],[data-testid="stToggle"]) label,
[data-testid="stMain"] [data-testid="stRadio"] [data-baseweb="radio"],
[data-testid="stSidebar"] [data-testid="stRadio"] [data-baseweb="radio"]{min-height:44px;}
[data-testid="stMain"] [data-testid="stExpander"] summary,
[data-testid="stSidebar"] [data-testid="stExpander"] summary{min-height:44px;padding-block:10px;line-height:1.55;}
[data-testid="stMain"] [data-testid="stExpander"] summary p,
[data-testid="stSidebar"] [data-testid="stExpander"] summary p{font-size:15px;line-height:1.55;}
[data-testid="stMain"] [data-testid="stText"] pre,
[data-testid="stMain"] [data-testid="stCodeBlock"] pre{font-size:14px;line-height:1.7;}
/* Native selection remains native; do not replace focus or disabled styling. */
[data-testid="stTabs"] [data-baseweb="tab-list"]{min-height:52px;height:auto;gap:5px;max-width:100%;overflow-x:auto;overflow-y:visible;padding:4px 2px 7px;scroll-padding-inline:6px;scrollbar-width:thin;}
[data-testid="stTabs"] [role="tab"]{min-height:44px;height:auto;flex:0 0 auto;padding:10px 15px;font-size:15px;line-height:1.5;white-space:nowrap;}
[data-testid="stTabs"] [role="tab"] p{font-size:15px;line-height:1.5;white-space:nowrap;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]:not(:disabled):not([aria-disabled="true"]){color:#105E66;background-color:#EAF5F5;font-weight:650;border-radius:8px 8px 0 0;}
[data-testid="stTabs"] [data-baseweb="tab-highlight"]{background-color:#168C94;}
[data-testid="stButtonGroup"] :is([role="group"],[role="radiogroup"]):has(button[data-variant="segmented_control"]){max-width:100%;flex-wrap:nowrap;overflow-x:auto;overflow-y:visible;padding:4px 2px;margin-block:0;scroll-padding-inline:6px;scrollbar-width:thin;}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]{min-height:44px;height:auto;min-width:fit-content;flex:0 0 auto;padding:9px 15px;font-size:15px;line-height:1.5;white-space:nowrap;}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] p{font-size:15px;line-height:1.5;white-space:nowrap;}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-selected]:not([data-disabled]):not(:disabled):not([aria-disabled="true"]):not(:focus-visible):not([data-focus-visible]){background-color:#E7F3F3;border-color:#168C94;color:#105E66;font-weight:650;}
/* Keep native source notes readable in both work areas. */
[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"]{opacity:1;color:#3D5564;}
[data-testid="stMain"] [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{font-size:15px;line-height:1.7;color:#3D5564;}
.tg-icon{flex:none;vertical-align:middle}
.tg-section-title{display:flex;align-items:center;gap:10px;margin:8px 0 16px;font-size:22px;font-weight:650;letter-spacing:-.4px;line-height:1.5;color:#172B3A}
.tg-section-title .tg-icon{color:#11777F}
.tg-result{display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding:22px 24px;border:1px solid #D0DDE5;border-radius:15px;background:#FFFFFF;margin:6px 0 22px;line-height:1.65}
.tg-result-symbol{display:flex;align-items:center;justify-content:center;width:48px;height:48px;border-radius:12px;background:#E9F3F4;color:#11777F;flex:none}
.tg-result-copy{flex:1;min-width:0}.tg-eyebrow{font-size:14px;letter-spacing:.4px;color:#3D5564;margin:0 0 7px;line-height:1.6}
.tg-result h2{font-size:clamp(22px,2.1vw,28px);line-height:1.45;font-weight:650;margin:0 0 8px;letter-spacing:-.5px}
.tg-result p{font-size:15px;color:#3D5564;margin:0;line-height:1.7}
.tg-result-meta{display:flex;gap:10px;flex-wrap:wrap;align-items:center;flex-basis:100%;margin-left:64px;font-size:14px;color:#3D5564;line-height:1.65;min-width:0;}
.tg-result-meta span{padding:6px 10px;border:1px solid #E0E7EC;border-radius:7px;background:#F6F8FA;max-width:100%;overflow-wrap:anywhere;}
.tg-rule-list{display:grid;gap:10px}.tg-rule{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:12px 14px;background:#F7F9FA;border:1px solid #E0E7EC;border-radius:9px;font-size:14px;line-height:1.65;color:#304859}
.tg-rule-label{display:flex;align-items:center;gap:9px;min-width:0;overflow-wrap:anywhere;}.tg-rule-label .tg-icon{color:#496575}
.tg-rule-state{white-space:nowrap;color:#3D5564;font-size:14px;line-height:1.6;}.tg-rule-state.matched{background:#FBF0DE;color:#79531E;padding:4px 8px;border-radius:6px}
.tg-note{display:flex;gap:11px;align-items:flex-start;padding:15px 17px;border-left:3px solid #679EA6;background:#F1F7F8;border-radius:0 9px 9px 0;margin-top:16px;color:#304E5D;font-size:15px;line-height:1.7}
.tg-note .tg-icon{margin-top:2px;color:#11777F}
.tg-feature-grid,.tg-record-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}
.tg-feature{padding:12px 13px;background:#FFFFFF;border:1px solid #D7E2E8;border-radius:10px;color:#3D5564;font-size:14px;line-height:1.65;min-width:0;overflow-wrap:anywhere;}
.tg-feature b{display:block;color:#172B3A;font-size:19px;font-weight:650}
.tg-record{padding:19px 18px;border:1px solid #D0DDE5;border-radius:13px;background:#FFFFFF;min-width:0;overflow-wrap:anywhere;}
.tg-record .tg-icon{color:#11777F;margin-bottom:10px}.tg-record p{font-size:15px;color:#3D5564;margin:0 0 9px;line-height:1.7}
.tg-record strong{font-size:27px;color:#172B3A;font-weight:600;line-height:1.2}
.tg-next{display:flex;gap:15px;align-items:center;padding:19px 20px;background:#F0F6F7;border:1px solid #D4E3E8;border-radius:13px;margin:16px 0;color:#304E5D}
.tg-next strong{display:block;font-size:16px;line-height:1.6;color:#172B3A;margin-bottom:6px}.tg-next p{font-size:15px;line-height:1.7;margin:0}
.tg-next .tg-icon{color:#11777F}
@media(max-width:640px){.tg-result{padding:18px 16px;align-items:flex-start;gap:12px;flex-wrap:wrap}.tg-result-symbol{width:40px;height:40px}.tg-result-copy{flex-basis:calc(100% - 55px)}.tg-result-meta{margin-left:0;gap:8px;}.tg-result h2{font-size:22px}.tg-section-title{font-size:20px}.tg-rule{padding:11px 12px;font-size:14px;flex-wrap:wrap;align-items:flex-start;}.tg-rule-state{white-space:normal;}.tg-feature-grid,.tg-record-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;}.tg-record{padding:15px 13px}.tg-record p{font-size:14px}.tg-record strong{font-size:24px}.tg-feature{padding:11px;font-size:14px}.tg-feature b{font-size:19px}.tg-note{padding:14px;font-size:14px;}.tg-next{padding:16px;}.tg-next p{font-size:14px;}}
@media(max-width:640px){[data-testid="stMainBlockContainer"]{padding-top:4rem;padding-inline:1rem;}[data-testid="stTabs"] [role="tab"],[data-testid="stButtonGroup"] button[data-variant="segmented_control"]{padding-inline:12px;}.tg-record p{line-height:1.7;}}
</style>""")


def icon_heading(label, icon="document", level=3):
    level = level if level in (2, 3, 4) else 3
    st.html(f'<h{level} class="tg-section-title">{svg_icon(icon)}{escape(str(label))}</h{level}>')


def note(label, icon="info"):
    st.html(f'<div class="tg-note">{svg_icon(icon)}<span>{escape(str(label))}</span></div>')
