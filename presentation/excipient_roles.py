"""Role-first, source-preserving formulation illustrations.

The small diagrams are abstract illustrations, not process or compatibility
data. Roles and dosage-form contexts remain independent source fields.
"""
from __future__ import annotations

from collections.abc import Mapping
from html import escape

import streamlit as st

from .i18n import language
from .motion import motion_enabled


_STYLE = """<style>
.tx-role-story{color:#173642;line-height:1.65;margin:4px 0 24px;max-width:100%;min-width:0;}
.tx-role-story *{box-sizing:border-box;}
.tx-role-title{display:flex;align-items:center;gap:10px;margin:0 0 14px;}
.tx-role-title h4{font-size:20px;line-height:1.45;margin:0;font-weight:700;}
.tx-role-title>span{width:7px;height:25px;flex:0 0 7px;border-radius:5px;background:#2A8991;box-shadow:4px 0 0 #2A89911A;}
.tx-role-layout{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:18px;align-items:stretch;}
.tx-role-board{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,155px),1fr));gap:12px;min-width:0;}
.tx-role-card{min-width:0;padding:14px 14px 18px;border:1px solid #ADCED2;border-radius:20px;background:linear-gradient(155deg,#FFFFFF,#F0F9F8);box-shadow:0 6px 18px #234F5A09,inset 0 1px 0 #FFFFFF;text-align:center;display:flex;flex-direction:column;justify-content:center;gap:10px;}
.tx-role-art{position:relative;isolation:isolate;display:flex;justify-content:center;align-items:center;min-height:112px;padding:12px 5px;color:#267C86;border:1px solid #D2E5E6;border-radius:15px;background:radial-gradient(ellipse at 50% 26%,#FFFFFF 12%,#EFF8F8 65%,#D9EBEE);box-shadow:inset 0 1px 0 #FFFFFF,0 5px 0 -2px #C7DFE2;}
.tx-role-art::after{content:"";position:absolute;z-index:-1;left:17%;right:17%;bottom:10px;height:15px;pointer-events:none;border-radius:50%;background:radial-gradient(ellipse,#3D90961C,transparent 70%);}
.tx-role-art svg{position:relative;width:190px;max-width:100%;height:96px;display:block;filter:drop-shadow(0 3px 2px #245E6D14);}
.tx-role-card h5{margin:0;font-size:19px;line-height:1.5;overflow-wrap:anywhere;color:#174D56;}
.tx-role-card small{align-self:center;max-width:100%;padding:3px 9px;border:1px solid #D3E5E5;border-radius:20px;background:#FFFFFF;font-size:13px;line-height:1.6;color:#46656D;overflow-wrap:anywhere;}
.tx-role-purpose{min-width:0;padding:23px 25px;border:1px solid #D5E5E8;border-left:4px solid #78B5BD;border-radius:18px;background:linear-gradient(145deg,#FFFFFF,#F8FCFC);box-shadow:0 5px 18px #234F5A06;display:flex;flex-direction:column;justify-content:center;}
.tx-role-purpose h5,.tx-role-forms h5{margin:0 0 10px;font-size:15px;line-height:1.6;color:#46616E;font-weight:650;}
.tx-role-purpose p{font-size:17px;line-height:1.8;margin:0;overflow-wrap:anywhere;}
.tx-role-diagram-note{font-size:13px;color:#526B76;line-height:1.7;margin:9px 2px 16px;}
.tx-role-forms{min-width:0;}
.tx-role-form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;}
.tx-role-form{min-width:0;display:flex;align-items:center;gap:12px;padding:13px 16px;background:linear-gradient(135deg,#FFFFFF,#F2F7FA);border:1px solid #D4E1E8;border-radius:13px;box-shadow:0 3px 10px #234F5A05;}
.tx-role-form svg{flex:0 0 42px;width:42px;height:42px;padding:6px;border:1px solid #D4E4EA;border-radius:12px;background:#EDF4F8;color:#4A6981;}
.tx-role-form span{font-size:15px;line-height:1.7;color:#284653;overflow-wrap:anywhere;}
.tx-role-scope{font-size:13px;line-height:1.75;color:#526B76;margin:10px 2px 0;}
.tx-role-grade{margin-top:14px;border-top:1px solid #DCE7EC;padding-top:11px;}
.tx-role-grade summary{font-size:14px;color:#355A68;cursor:pointer;line-height:1.7;}
.tx-role-grade p{font-size:15px;line-height:1.8;margin:10px 0 0;overflow-wrap:anywhere;}
@media(max-width:700px){.tx-role-layout{grid-template-columns:minmax(0,1fr);gap:12px;}.tx-role-title h4{font-size:19px;}.tx-role-purpose{padding:17px 18px;}.tx-role-purpose p{font-size:16px;}.tx-role-card{padding:12px 12px 16px;}.tx-role-card h5{font-size:18px;}.tx-role-form-grid{grid-template-columns:minmax(0,1fr);}.tx-role-art{min-height:100px;}.tx-role-art svg{height:82px;}.tx-role-board{grid-template-columns:repeat(auto-fit,minmax(min(100%,140px),1fr));}}
@media(max-width:420px){.tx-role-card{padding:14px;}.tx-role-art{min-height:112px;}.tx-role-art svg{height:96px;}.tx-role-purpose{padding:18px 16px;}.tx-role-form{padding:12px;}.tx-role-form svg{flex-basis:38px;width:38px;height:38px;}}
</style>"""


def _l(ko, en, locale):
    return en if locale == "en" else ko


def _local(value, locale):
    if isinstance(value, Mapping):
        value = value.get(locale) or value.get("en") or value.get("ko")
    return value if isinstance(value, str) else ""


def _e(value):
    return escape(value if isinstance(value, str) else "", quote=True)


def _role_kind(value):
    """Choose an illustration only; never add or rewrite a source role."""
    value = value.casefold()
    for words, kind in (
        (("binder",), "binder"), (("disintegrant",), "disintegrant"),
        (("filler", "diluent", "bulking"), "filler"),
        (("lubric", "glidant", "anticaking"), "flow"),
        (("coating", "film", "membrane", "release", "retarding"), "film"),
        (("buffer", "ph modifier", "ph-adjust", "acid", "alkali"), "buffer"),
        (("solub", "solvent", "surfactant", "emuls", "wetting", "suspend", "thick", "gelling", "viscos", "rheology"), "liquid"),
        (("stabil", "preserv", "antioxidant", "chelat", "sequestrant"), "protect"),
    ):
        if any(word in value for word in words):
            return kind
    return "general"


_ROLE_ART = {
    "binder": '<g fill="#8EC7C7" stroke="none"><circle cx="20" cy="20" r="7"/><circle cx="34" cy="45" r="7"/><circle cx="13" cy="54" r="5"/></g><path d="M47 38h21m-6-6 6 6-6 6"/><rect x="81" y="13" width="52" height="50" rx="15" fill="#D9EEEE"/><path d="m97 29 20 19m-1-20-19 21"/><g fill="#3D9096" stroke="none"><circle cx="97" cy="28" r="7"/><circle cx="118" cy="28" r="7"/><circle cx="97" cy="49" r="7"/><circle cx="118" cy="49" r="7"/></g>',
    "disintegrant": '<rect x="9" y="18" width="46" height="38" rx="18" fill="#D9EEEE"/><path d="m25 20 7 11-6 11 9 12M64 38h20m-6-6 6 6-6 6"/><g fill="#72B5BA" stroke="none"><path d="m103 12 14 7-11 13-9-8ZM123 35l13 5-4 13-15-3ZM100 47l10 9-8 13-12-10Z"/></g>',
    "filler": '<rect x="24" y="12" width="94" height="52" rx="25" fill="#E5F1F2"/><path d="M71 14v48"/><g fill="#68ADB5" stroke="none"><circle cx="43" cy="30" r="5"/><circle cx="56" cy="44" r="5"/><circle cx="42" cy="48" r="4"/><circle cx="91" cy="29" r="5"/><circle cx="103" cy="43" r="5"/><circle cx="86" cy="47" r="5"/></g>',
    "flow": '<path d="M23 10v56m94-56v56M17 10h12m82 0h12M17 66h12m82 0h12"/><rect x="38" y="20" width="64" height="36" rx="17" fill="#D9EEEE"/><path d="M47 38h44m-7-6 7 6-7 6M30 26h3m-3 13h3m-3 13h3m74-26h3m-3 13h3m-3 13h3"/>',
    "film": '<rect x="23" y="11" width="96" height="54" rx="26" fill="#CEE7E8"/><rect x="31" y="19" width="80" height="38" rx="18" fill="#FFFFFF"/><path d="m72 20-1 36"/><path d="m110 11 8-7m7 21 10-2m-21 43 8 5"/>',
    "buffer": '<path d="M22 14h33m-28 0v47h24V14m36 0h33m-28 0v47h24V14"/><path d="M28 41h22m43-12h22"/><path d="M62 28h15m-4-4 4 4-4 4M77 47H62m4-4-4 4 4 4"/><path d="M33 48h12m-6-6v12m60-7h10"/>',
    "liquid": '<path d="M32 10v45q0 10 12 10h55q12 0 12-10V10M26 10h92"/><path d="M34 38q12-7 24 0t24 0t27 0"/><g fill="#81BBC1" stroke="none"><circle cx="48" cy="50" r="5"/><circle cx="72" cy="48" r="4"/><circle cx="94" cy="54" r="5"/></g><path d="M72 5c-5 6-8 10-8 13a8 8 0 0 0 16 0c0-3-3-7-8-13Z" fill="#D9EEEE"/>',
    "protect": '<rect x="47" y="17" width="48" height="44" rx="11" fill="#D9EEEE"/><path d="M58 9h26M60 4h22m-48 14-8-6m-2 25H13m21 19-8 7m82-45 8-6m2 25h11m-21 19 8 7"/><circle cx="71" cy="38" r="10"/><path d="M64 38h14"/>',
    "general": '<circle cx="71" cy="38" r="23" fill="#D9EEEE"/><path d="M40 38H20m102 0h-20M71 7v-3m0 68v-3"/><circle cx="71" cy="38" r="9"/><circle cx="20" cy="38" r="5"/><circle cx="122" cy="38" r="5"/>',
}


def _role_svg(kind):
    return ('<svg viewBox="0 0 142 76" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" '
            'data-decorative="true" focusable="false">' + _ROLE_ART[kind] + '</svg>')


def _form_svg(value):
    lower = value.casefold()
    if any(word in lower for word in ("inject", "parenteral", "lyophil")):
        drawing = '<path d="M9 3h14v5H9zm2 5v3l-4 5v13h18V16l-4-5V8M8 21h16"/>'
    elif any(word in lower for word in ("cream", "ointment", "semisolid", "topical", "gel")):
        drawing = '<path d="M5 13h22v16H5zm-1 0V8h24v5M10 19h12"/>'
    elif any(word in lower for word in ("liquid", "suspens", "aqueous", "emulsion")):
        drawing = '<path d="M16 3c-3 6-10 11-10 17a10 10 0 0 0 20 0c0-6-7-11-10-17ZM11 21a5 5 0 0 0 5 5"/>'
    elif any(word in lower for word in ("film", "coated", "coating", "patch")):
        drawing = '<rect x="4" y="6" width="24" height="20" rx="4"/><path d="M8 10h16M8 15h16m-16 5h10"/>'
    else:
        drawing = '<rect x="3" y="8" width="26" height="16" rx="8"/><path d="m12 9 8 14"/>'
    return ('<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" '
            'data-decorative="true" focusable="false">' + drawing + '</svg>')


def role_overview_html(record, locale="ko", *, motion=False):
    """Render each authored role and form exactly once, without pairwise edges."""
    functions = record.get("functions")
    functions = functions if isinstance(functions, list) else []
    forms = record.get("dosage_forms")
    forms = forms if isinstance(forms, list) else []
    role_cards = []
    for function in functions:
        label = _local(function, locale)
        raw = _local(function, "en")
        if not label:
            continue
        kind = _role_kind(raw)
        role_cards.append('<article class="tx-role-card" data-function="' + _e(raw) + '">'
                          '<div class="tx-role-art">' + _role_svg(kind) + '</div><h5>' + _e(label) + '</h5>'
                          '<small>' + _e(_l("자료에 기재된 기능", "Role recorded in the source", locale)) + '</small></article>')
    if not role_cards:
        role_cards.append('<div class="tx-role-card"><h5>' + _e(_l("기능 자료 미기록", "Role not recorded", locale)) + '</h5></div>')
    form_cards = []
    for form in forms:
        label, raw = _local(form, locale), _local(form, "en")
        if label:
            form_cards.append('<div class="tx-role-form" data-form="' + _e(raw) + '">' + _form_svg(raw) + '<span>' + _e(label) + '</span></div>')
    form_content = ''.join(form_cards) or '<p>' + _e(_l("제형 맥락 미기록", "Dosage-form context not recorded", locale)) + '</p>'
    purpose = _local(record.get("summary"), locale) or _l("사용 목적의 설명이 기록되지 않았습니다.", "A purpose description is not recorded.", locale)
    grade = _local(record.get("grade_note"), locale) or _l("등급별 검토사항 미기록", "Grade-specific review points not recorded", locale)
    enabled = str(motion is True).lower()
    return (_STYLE + '<section class="tx-role-story" data-motion-enabled="' + enabled + '" data-record-id="' + _e(record.get("id")) + '">'
            '<div class="tx-role-title"><span aria-hidden="true"></span><h4>' + _e(_l("제형에서 맡는 역할", "Role in the formulation", locale)) + '</h4></div>'
            '<div class="tx-role-layout"><div class="tx-role-board">' + ''.join(role_cards) + '</div>'
            '<div class="tx-role-purpose"><h5>' + _e(_l("자료가 설명하는 쓰임", "Purpose described in the source", locale)) + '</h5><p>' + _e(purpose) + '</p></div></div>'
            '<p class="tx-role-diagram-note">' + _e(_l("그림은 기능을 구분하는 개념 도식입니다.", "Diagrams illustrate role categories.", locale)) + '</p>'
            '<div class="tx-role-forms"><h5>' + _e(_l("이 품목에 기재된 제형 맥락", "Dosage-form contexts recorded for this material", locale)) + '</h5>'
            '<div class="tx-role-form-grid">' + form_content + '</div></div>'
            '<p class="tx-role-scope">' + _e(_l("역할과 제형은 품목별로 기재된 맥락입니다. 실제 적용은 등급·배합·공정 조건과 함께 검토하세요.",
                "Roles and dosage forms are material-level contexts. Review the grade, formulation and process conditions for the intended application.", locale)) + '</p>'
            '<details class="tx-role-grade"><summary>' + _e(_l("등급·공정에서 확인할 점", "Grade and process considerations", locale)) + '</summary><p>' + _e(grade) + '</p></details></section>')


def render_role_overview(record):
    # All source strings are escaped above. Markdown's local SVG path preserves
    # these fixed conceptual diagrams across supported Streamlit releases.
    st.markdown(role_overview_html(record, language(), motion=motion_enabled()), unsafe_allow_html=True)
