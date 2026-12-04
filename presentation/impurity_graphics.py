"""Escaped, local-only graphics for impurity references and assay reports.

These are presentation summaries, without toxicity scores or result aggregation.
Chemical depictions arrive only from the caller's graph-bound RDKit renderer.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import base64
import hashlib
from html import escape
import re
from typing import Any
from xml.etree import ElementTree

from presentation.i18n import t
from presentation.motion import motion_enabled


_STYLE = """<style>
.tg-impurity-view,.tg-assay-view,.tg-evidence-facts{color:#172B3A;font-family:inherit;line-height:1.5;max-width:100%;}
.tg-impurity-overview{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:0 0 16px;}
.tg-overview-item{padding:10px 14px;background:#EEF5F6;border:1px solid #D9E6E8;border-radius:12px;}
.tg-overview-item strong{font-size:1.35rem;font-weight:700;display:block;color:#172B3A;}
.tg-overview-item span{font-size:.8rem;color:#425D6B;}
.tg-impurity-grid,.tg-assay-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:0;padding:0;list-style:none;}
.tg-impurity-view .tg-impurity-grid,.tg-assay-view .tg-assay-grid{padding:0;}
.tg-impurity-grid>li,.tg-assay-grid>li{min-width:0;margin:0;}
.tg-impurity-card{height:100%;box-sizing:border-box;display:flex;flex-direction:column;border:1px solid #D7E1E6;border-radius:16px;background:#FFFFFF;overflow:hidden;}
.tg-impurity-card[data-selected="true"]{border:2px solid #168C94;box-shadow:0 0 0 2px #168C941A;}
.tg-card-top{display:flex;justify-content:space-between;gap:8px;align-items:center;padding:12px 14px 0;}
.tg-card-number{color:#516D7A;font-size:.78rem;font-weight:700;letter-spacing:.08em;}
.tg-selected-label{color:#126B72;background:#E6F2F3;border-radius:8px;padding:2px 7px;font-size:.75rem;font-weight:650;}
.tg-card-figure{height:132px;display:flex;align-items:center;justify-content:center;margin:4px 12px 8px;background:#FFFFFF;}
.tg-card-figure img{display:block;max-width:100%;max-height:132px;width:100%;height:132px;object-fit:contain;}
.tg-unknown-structure{display:flex;flex-direction:column;align-items:center;gap:4px;color:#526A78;text-align:center;padding:12px;font-size:.85rem;}
.tg-unknown-structure strong{color:#425D6B;font-size:.95rem;font-weight:600;}
.tg-card-body{padding:0 15px 14px;min-width:0;flex:1;}
.tg-card-name{font-size:1rem;font-weight:650;line-height:1.45;margin:0 0 7px;overflow-wrap:anywhere;}
.tg-card-source{font-size:.8rem;line-height:1.5;color:#516D7A;margin:0 0 10px;overflow-wrap:anywhere;}
.tg-scope-label{display:inline-block;background:#EFF4F7;border-radius:7px;padding:4px 7px;margin-bottom:7px;font-size:.75rem;color:#254857;line-height:1.5;}
.tg-card-identity{font-size:.78rem;line-height:1.5;margin:0;color:#425D6B;overflow-wrap:anywhere;}
.tg-card-coverage{border-top:1px solid #E0E9ED;padding:10px 14px;background:#F6F9FA;font-size:.78rem;line-height:1.55;}
.tg-card-coverage strong{font-weight:600;display:block;color:#254857;}
.tg-card-coverage small{font-size:.73rem;color:#516D7A;display:block;}
.tg-assay-grid{grid-template-columns:repeat(2,minmax(0,1fr));}
.tg-assay-card{height:100%;box-sizing:border-box;padding:15px 17px;border:1px solid #D7E1E6;border-radius:14px;background:#FFFFFF;overflow-wrap:anywhere;}
.tg-assay-top{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 10px;}
.tg-result-label{display:inline-block;border:1px solid #66818D;border-radius:7px;padding:3px 8px;color:#172B3A;background:#F1F5F7;font-size:.78rem;font-weight:650;}
.tg-result-label[data-outcome="positive"]{color:#912C42;background:#FCEBF0;border-color:#D58697;}
.tg-result-label[data-outcome="negative"]{color:#165944;background:#E8F5EE;border-color:#7EB49E;}
.tg-result-label[data-outcome="equivocal"]{color:#7A5015;background:#FFF4DD;border-color:#C8A055;}
.tg-outcome-symbol{font-weight:750;margin-right:5px;}
.tg-assay-card[data-outcome="positive"]{border-left:3px solid #B83E56;}
.tg-assay-card[data-outcome="negative"]{border-left:3px solid #2D806A;}
.tg-assay-card[data-outcome="equivocal"]{border-left:3px solid #B67A17;}
.tg-outcome-legend{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 12px;}
.tg-outcome-legend>span:first-child{font-size:.78rem;color:#425D6B;}
.tg-context-label{font-size:.73rem;line-height:1.5;color:#425D6B;background:#F3F7F8;border-radius:7px;padding:3px 7px;}
.tg-assay-name{font-size:.96rem;line-height:1.4;margin:0 0 8px;font-weight:650;}
.tg-assay-summary{font-size:.85rem;line-height:1.65;margin:0 0 9px;}
.tg-assay-qualification{font-size:.77rem;line-height:1.55;margin:0 0 10px;padding-left:9px;border-left:2px solid #168C94;color:#254857;}
.tg-assay-context{font-size:.75rem;line-height:1.6;margin:0;color:#516D7A;}
.tg-assay-context strong{font-weight:600;color:#425D6B;}
.tg-assay-source{font-size:.72rem;margin:10px 0 0;color:#516D7A;}
.tg-assay-limitation{font-size:.75rem;line-height:1.55;color:#425D6B;margin:9px 0 0;}
.tg-assay-more{font-size:.75rem;line-height:1.55;color:#425D6B;margin-top:7px;}
.tg-assay-more summary{cursor:pointer;color:#254857;}
.tg-assay-more ul{padding-left:18px;margin:6px 0 0;}
.tg-evidence-facts{display:grid;gap:12px;margin:0;}
.tg-evidence-facts>div{padding-bottom:10px;border-bottom:1px solid #E0E9ED;min-width:0;}
.tg-evidence-facts dt{font-size:.76rem;line-height:1.5;color:#516D7A;font-weight:600;margin-bottom:3px;}
.tg-evidence-facts dd{font-size:.87rem;line-height:1.6;margin:0;overflow-wrap:anywhere;}
@media(max-width:1050px){.tg-impurity-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:600px){.tg-impurity-grid,.tg-assay-grid{grid-template-columns:minmax(0,1fr);}.tg-impurity-overview{grid-template-columns:repeat(2,minmax(0,1fr));}.tg-assay-card{padding:14px;}}
@media(max-width:600px){.tg-outcome-legend>span:first-child{flex-basis:100%;}}
</style>"""


def _text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    return value


def _escaped(value: Any) -> str:
    return escape(_text(value), quote=True)


def _result_badge(outcome: str) -> str:
    tone = outcome if outcome in {"positive", "negative", "equivocal"} else "unknown"
    symbol = {"positive": "+", "negative": "−", "equivocal": "?", "unknown": "·"}[tone]
    label = {"positive": t("보고상 양성", "Reported positive"), "negative": t("보고상 음성", "Reported negative"),
             "equivocal": t("보고상 불명확", "Reported equivocal"), "unknown": t("보고 결과 미확인", "Reported result unknown")}[tone]
    return (f'<span class="tg-result-label" data-outcome="{tone}">'
            f'<span class="tg-outcome-symbol" aria-hidden="true">{symbol}</span>' + _escaped(label) + '</span>')


def _local_svg_uri(value: Any) -> str | None:
    """Accept a local SVG image without scripts or external image references."""
    text = _text(value)
    prefix = "data:image/svg+xml;base64,"
    if not text.startswith(prefix) or not re.fullmatch(r"[A-Za-z0-9+/=]+", text[len(prefix):]):
        return None
    try:
        root = ElementTree.fromstring(base64.b64decode(text[len(prefix):], validate=True))
    except (ValueError, ElementTree.ParseError):
        return None
    allowed = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "title", "desc", "defs", "clipPath"}
    if root.tag.rsplit("}", 1)[-1] != "svg":
        return None
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] not in allowed:
            return None
        if any(key.lower().startswith("on") or key.rsplit("}", 1)[-1].lower() in {"href", "src"}
               or "url(" in val.lower() for key, val in element.attrib.items()):
            return None
    return text


def impurity_cards_html(cards: Sequence[Mapping[str, Any]], *, selected_id: str) -> str:
    """Build local structure cards; callers supply already-validated row facts."""
    articles = []
    for card in cards:
        row_id = _text(card.get("row_id"))
        title_id = "tg-impurity-" + hashlib.sha256(row_id.encode()).hexdigest()[:16]
        image = _local_svg_uri(card.get("image_uri"))
        if image:
            alt = _text(card.get("image_alt")) or t("이 항목의 참고 구조. 동일성·고객 시료 검출 확인이 아닙니다.", "Reference structure for this item. Identity and presence in a customer sample are not verified.")
            figure = f'<img data-structure-depiction="true" src="{_escaped(image)}" alt="{_escaped(alt)}" loading="lazy" />'
        else:
            figure = '<div class="tg-unknown-structure"><strong>' + _escaped(t("구조 미표시", "Structure not displayed")) + '</strong><span>' + _escaped(card.get("structure_label")) + '</span></div>'
        selected = row_id == selected_id
        selected_label = '<span class="tg-selected-label">' + _escaped(t("선택한 항목", "Selected item")) + '</span>' if selected else ""
        subheading = _text(card.get("subheading"))
        secondary = ('<p class="tg-card-source">' + _escaped(subheading) + '</p>') if subheading and subheading != _text(card.get("headline")) else ""
        articles.append(
            f'<li class="tg-motion-card" data-motion-role="card-container"><article class="tg-impurity-card" data-row-id="{_escaped(row_id)}" '
            f'data-row-name="{_escaped(card.get("name"))}" '
            f'data-identity-status="{_escaped(card.get("identity_status"))}" data-structure-status="{_escaped(card.get("structure_status"))}" '
            f'data-selected="{str(selected).lower()}" aria-labelledby="{title_id}">'
            f'<div class="tg-card-top"><span class="tg-card-number">{_escaped(card.get("number"))}</span>{selected_label}</div>'
            f'<div class="tg-card-figure">{figure}</div><div class="tg-card-body">'
            f'<h4 class="tg-card-name" id="{title_id}">{_escaped(card.get("headline"))}</h4>'
            f'{secondary}'
            f'<span class="tg-scope-label">{_escaped(card.get("origin_label"))}</span>'
            f'<p class="tg-card-identity">{_escaped(card.get("identity_label"))}</p></div>'
            f'<div class="tg-card-coverage"><strong>{_escaped(card.get("coverage_label"))}</strong>'
            f'<small>{_escaped(card.get("source_label"))}</small></div></article></li>'
        )
    structure_count = sum(_local_svg_uri(card.get("image_uri")) is not None for card in cards)
    study_count = sum(card.get("has_studies") is True for card in cards)
    overview = "".join(f'<div class="tg-overview-item"><strong>{value}</strong><span>{label}</span></div>'
        for label, value in ((t("표시 자료 항목", "Displayed records"), len(cards)), (t("구조 표시", "Structures displayed"), structure_count),
                            (t("구조 미표시", "Structures unavailable"), len(cards) - structure_count), (t("시험 요약 연결 항목", "Items with study summaries"), study_count)))
    motion = "true" if motion_enabled() else "false"
    return (_STYLE + '<section class="tg-impurity-view" data-motion-enabled="' + motion + '" aria-label="' + _escaped(t("불순물 참고·후보 자료 비교. 구조와 시험 자료의 표시 범위이며 위험 점수가 아닙니다.", "Comparison of impurity references and candidates. Counts describe displayed structures and study records, not risk scores.")) + '">'
            + '<div class="tg-impurity-overview" aria-label="' + _escaped(t("현재 표시 자료의 적재 범위", "Coverage of the currently displayed records")) + '">' + overview + '</div>'
            + '<ol class="tg-impurity-grid">' + "".join(articles) + '</ol></section>')


def assay_tiles_html(studies: Sequence[Mapping[str, Any]]) -> str:
    """Colour individual reported outcomes while retaining conditions and limits."""
    articles = []
    for study in studies:
        identifier = _text(study.get("study_id"))
        outcome = _text(study.get("reported_result"))
        tone = outcome if outcome in {"positive", "negative", "equivocal"} else "unknown"
        title_id = "tg-assay-" + hashlib.sha256(identifier.encode()).hexdigest()[:16]
        qualifier = _text(study.get("qualification"))
        qualification = ('<p class="tg-assay-qualification"><strong>' + _escaped(t("보고자의 조건·평가", "Reporter qualifications")) + '</strong> · ' + _escaped(qualifier) + '</p>') if qualifier else ""
        limits = study.get("limitations")
        limits = [_text(value) for value in limits if _text(value)] if isinstance(limits, list) else []
        limitation = ('<p class="tg-assay-limitation"><strong>' + _escaped(t("해석 한계", "Interpretation limit")) + '</strong> · ' + _escaped(limits[0]) + '</p>') if limits else ""
        if len(limits) > 1:
            limitation += ('<details class="tg-assay-more"><summary>' + _escaped(t("추가 해석 한계 {count}건", "{count} additional interpretation limits", count=len(limits) - 1)) + '</summary><ul>'
                           + "".join('<li>' + _escaped(value) + '</li>' for value in limits[1:]) + '</ul></details>')
        articles.append(
            f'<li class="tg-motion-card" data-motion-role="card-container"><article class="tg-assay-card" data-study-id="{_escaped(identifier)}" '
            f'data-outcome="{tone}" '
            f'data-source-group-id="{_escaped(study.get("source_group_id"))}" data-reported-result="{_escaped(study.get("reported_result"))}" '
            f'data-reporter-qualification="{_escaped(study.get("qualification_raw"))}" data-endpoint="{_escaped(study.get("endpoint"))}" '
            f'aria-labelledby="{title_id}"><div class="tg-assay-top">'
            + _result_badge(outcome) +
            f'<span class="tg-context-label">{_escaped(study.get("type_label"))}</span></div>'
            f'<h4 class="tg-assay-name" id="{title_id}">{_escaped(study.get("assay"))}</h4>'
            f'<p class="tg-assay-summary">{_escaped(study.get("summary"))}</p>{qualification}'
            f'<p class="tg-assay-context"><strong>{_escaped(t("시험계", "Test system"))}</strong> · {_escaped(study.get("system"))}<br />'
            f'<strong>{_escaped(t("조건", "Conditions"))}</strong> · {_escaped(study.get("context"))}</p>{limitation}'
            f'<p class="tg-assay-source">{_escaped(study.get("source_label"))}</p></article></li>'
        )
    legend = ('<div class="tg-outcome-legend" aria-label="' + _escaped(t("개별 시험 보고 결과의 색상 범례", "Legend for individual reported assay outcomes")) + '"><span>' + _escaped(t("개별 시험 보고 결과", "Individual reported assay outcomes")) + '</span>'
              + "".join(_result_badge(outcome) for outcome in ("positive", "negative", "equivocal")) + '</div>')
    motion = "true" if motion_enabled() else "false"
    return (_STYLE + '<section class="tg-assay-view" data-motion-enabled="' + motion + '" aria-label="' + _escaped(t("시험별 유전독성 보고 비교. 결과는 개별 시험 조건에 한정하며 종합 독성 판정이 아닙니다.", "Comparison of reported genotoxicity assays. Results apply to individual test conditions and are not an overall toxicity conclusion.")) + '">'
            + legend
            + '<ol class="tg-assay-grid">' + "".join(articles) + '</ol></section>')


def definition_list_html(facts: Mapping[str, str], *, label: str) -> str:
    """Keep metadata readable on narrow screens with labels above values."""
    rows = "".join('<div><dt>' + _escaped(key) + '</dt><dd>' + _escaped(value) + '</dd></div>'
                   for key, value in facts.items())
    return _STYLE + '<dl class="tg-evidence-facts" aria-label="' + _escaped(label) + '">' + rows + '</dl>'
