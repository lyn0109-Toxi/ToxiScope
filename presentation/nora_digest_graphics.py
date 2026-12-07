"""Local, bounded NORA decoration around stationary evidence summaries."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from presentation.i18n import language, t
from presentation.nora_character import nora_character_html


_STYLE = """<style>
.tg-digest-launcher{display:flex;gap:16px;align-items:center;padding:16px 19px;background:#FFFFFF;border:1px solid #BDDAE0;border-radius:15px;margin:12px 0 6px;color:#172B3A;}
.tg-digest-launch-avatar{width:68px;height:68px;flex:none;display:grid;place-items:center;pointer-events:none;}
.tg-digest-launch-avatar .tg-nora-scene{width:68px;max-height:68px;}.tg-digest-launch-avatar .tg-nora-caption{display:none;}
.tg-digest-launch-copy{min-width:0;line-height:1.65;}.tg-digest-launch-copy strong{display:block;font-size:17px;font-weight:650;}
.tg-digest-launch-copy p{font-size:14px;color:#3D5564;margin:4px 0 0;overflow-wrap:anywhere;}
.tg-digest-stage{position:relative;isolation:isolate;display:grid;grid-template-columns:185px minmax(0,1fr);gap:22px;align-items:center;padding:22px 24px;background:#081E2D;border:1px solid #285563;border-radius:19px;overflow:hidden;margin:0 0 18px;}
.tg-digest-avatar{position:relative;isolation:isolate;width:180px;height:180px;display:grid;place-items:center;pointer-events:none;}
.tg-digest-avatar .tg-nora-scene{width:166px;max-height:174px;z-index:2;}
.tg-digest-orbit{position:absolute;inset:6px;border-radius:50%;pointer-events:none;}
.tg-digest-orbit::before,.tg-digest-orbit::after{content:"";position:absolute;inset:0;border-radius:50%;border:1px solid #81DCD499;box-shadow:0 0 20px #65D1D025;}
.tg-digest-orbit::after{inset:12px -7px;border-color:#CFAB7270;}
.tg-digest-trail{position:absolute;width:24px;height:3px;border-radius:8px;background:#8CE5DC;box-shadow:0 0 16px #8CE5DC88;left:6px;top:28px;}
.tg-digest-trail-b{left:auto;right:2px;top:auto;bottom:31px;width:15px;background:#D6B97C;}
.tg-digest-copy{position:relative;z-index:3;min-width:0;color:#F7FBFC;line-height:1.7;}
.tg-digest-copy h2{font-size:25px;line-height:1.35;letter-spacing:-.4px;margin:0 0 9px;color:#F7FBFC;}
.tg-digest-copy p{font-size:14px;color:#DFECF0;line-height:1.7;margin:6px 0 0;}
.tg-digest-scope{display:inline-block;font-size:13px;line-height:1.6;border:1px solid #A2CDCE55;border-radius:6px;padding:3px 7px;color:#E3F1F0;margin-bottom:9px;}
.tg-digest-copy,.tg-digest-copy *,.tg-digest-launch-copy,.tg-digest-launch-copy *,.tg-digest-fact,.tg-digest-fact *{opacity:1;animation:none;transform:none;}
.tg-digest-fact{padding:13px 15px;margin:10px 0;border:1px solid #D6E2E8;border-radius:11px;background:#FFFFFF;color:#172B3A;font-size:15px;line-height:1.7;overflow-wrap:anywhere;}
.tg-digest-outcome{display:inline-block;margin:0 0 8px;padding:4px 9px;border:1px solid #66818D;border-radius:7px;background:#F1F5F7;color:#172B3A;font-size:14px;line-height:1.6;font-weight:650;}
.tg-digest-outcome[data-outcome="positive"]{color:#912C42;background:#FCEBF0;border-color:#D58697;}
.tg-digest-outcome[data-outcome="negative"]{color:#165944;background:#E8F5EE;border-color:#7EB49E;}
.tg-digest-outcome[data-outcome="equivocal"]{color:#7A5015;background:#FFF4DD;border-color:#C8A055;}
.tg-digest-fact p{margin:0;}.tg-digest-fact small{display:block;margin-top:6px;color:#3D5564;font-size:14px;line-height:1.65;}
.tg-digest-source-ids{margin-top:7px;}.tg-digest-source-ids summary{color:#3D5564;font-size:14px;line-height:1.65;cursor:pointer;}.tg-digest-source-ids summary:focus-visible{outline:2px solid #168C94;outline-offset:3px;border-radius:3px;}
.tg-digest-story{padding:18px 20px;margin:0 0 15px;border-left:4px solid #3689A6;border-radius:0 12px 12px 0;background:#F0F7FB;color:#172B3A;font-size:18px;line-height:1.8;overflow-wrap:anywhere;}
.tg-digest-story p{margin:0;}.tg-digest-story,.tg-digest-story *,.tg-digest-story-card,.tg-digest-story-card *{opacity:1;animation:none;transform:none;}
.tg-digest-story-card{padding:16px 18px;margin:0 0 6px;border:1px solid #CDDDE5;border-radius:12px;background:#FFFFFF;color:#172B3A;font-size:15px;line-height:1.75;overflow-wrap:anywhere;}
.tg-digest-story-card h4{font-size:17px;line-height:1.6;margin:0 0 8px;color:#173D56;}.tg-digest-story-card p{margin:6px 0;}
.tg-digest-story-card small{display:block;color:#3D5564;font-size:14px;line-height:1.7;margin:8px 0 0;}
.tg-digest-story-card blockquote{margin:8px 0 12px;padding:9px 12px;border-left:3px solid #A7C8D9;background:#F4F8FA;color:#243D4D;font-size:14px;line-height:1.75;white-space:pre-wrap;}
.tg-digest-story-card[data-evidence-status="not_loaded"]{background:#F8FAFC;}
@keyframes tg-digest-greet{0%,100%{transform:translate3d(0,0,0) rotate(0deg);}30%{transform:translate3d(0,-8px,0) rotate(-2deg);}60%{transform:translate3d(0,-3px,0) rotate(2deg);}}
@keyframes tg-digest-orbit{0%,100%{transform:rotate(0deg);}50%{transform:rotate(18deg);}}
@keyframes tg-digest-rim{0%,100%{opacity:.3;transform:rotate(0deg);}50%{opacity:.9;transform:rotate(-24deg);}}
@keyframes tg-digest-trail{0%,100%{transform:translate3d(0,0,0);opacity:.4;}50%{transform:translate3d(13px,7px,0);opacity:1;}}
.tg-digest-stage[data-motion-enabled="true"] .tg-nora-body{animation:tg-digest-greet 6s ease-in-out 2 forwards;}
.tg-digest-stage[data-motion-enabled="true"] .tg-nora-orbit{animation:tg-digest-orbit 12s ease-in-out 1 forwards;}
.tg-digest-stage[data-motion-enabled="true"] .tg-digest-orbit::before{animation:tg-digest-rim 12s ease-in-out 1 forwards;}
.tg-digest-stage[data-motion-enabled="true"] .tg-digest-orbit::after{animation:tg-digest-rim 14s ease-in-out 1 reverse forwards;}
.tg-digest-stage[data-motion-enabled="true"] .tg-digest-trail{animation:tg-digest-trail 6s ease-in-out 2 forwards;}
.tg-digest-stage[data-motion-enabled="true"] .tg-digest-trail-b{animation-delay:1s;}
.tg-digest-stage[data-motion-enabled="false"] .tg-nora-scene *,
.tg-digest-stage[data-motion-enabled="false"] .tg-digest-orbit,
.tg-digest-stage[data-motion-enabled="false"] .tg-digest-orbit::before,
.tg-digest-stage[data-motion-enabled="false"] .tg-digest-orbit::after,
.tg-digest-stage[data-motion-enabled="false"] .tg-digest-trail{animation:none!important;transition:none!important;transform:none!important;}
@media(prefers-reduced-motion:reduce){.tg-digest-stage .tg-nora-scene *,.tg-digest-stage .tg-digest-orbit,.tg-digest-stage .tg-digest-orbit::before,.tg-digest-stage .tg-digest-orbit::after,.tg-digest-stage .tg-digest-trail{animation:none!important;transition:none!important;transform:none!important;}}
@media(max-width:640px){.tg-digest-stage{grid-template-columns:120px minmax(0,1fr);gap:13px;padding:17px 14px;}.tg-digest-avatar{width:120px;height:140px;}.tg-digest-avatar .tg-nora-scene{width:116px;max-height:136px;}.tg-digest-copy h2{font-size:21px;}.tg-digest-copy p{font-size:14px;}.tg-digest-launcher{padding:14px;gap:12px;}.tg-digest-launch-avatar{width:56px;height:60px;}.tg-digest-launch-avatar .tg-nora-scene{width:56px;max-height:60px;}}
@media(max-width:410px){.tg-digest-stage{grid-template-columns:1fr;gap:7px;}.tg-digest-avatar{justify-self:center;width:146px;height:146px;}.tg-digest-avatar .tg-nora-scene{width:140px;max-height:146px;}}
</style>"""


def plain(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        value.encode("utf-8")
    except UnicodeError:
        return ""
    return value


def display_text(value: Any) -> str:
    if isinstance(value, Mapping):
        preferred = plain(value.get(language()))
        return preferred or plain(value.get("en")) or plain(value.get("ko"))
    return plain(value)


def launcher_html(compound_name: Any, *, summary: str) -> str:
    return (_STYLE + '<section class="tg-digest-launcher" data-nora-digest="launcher">'
            + '<div class="tg-digest-launch-avatar" aria-hidden="true">' + nora_character_html(compact=True) + '</div>'
            + '<div class="tg-digest-launch-copy"><strong>' + escape(t("NORA · 근거 압축 보기", "NORA · evidence digest")) + '</strong>'
            + '<p>' + escape(plain(compound_name)) + '</p><p>' + escape(summary) + '</p></div></section>')


def stage_html(compound_name: Any, *, motion: bool, context_label: Any = None) -> str:
    name = plain(compound_name)
    context = plain(context_label)
    scope = ('<span class="tg-digest-scope">' + escape(context) + '</span>') if context else ""
    return (_STYLE + '<section class="tg-digest-stage" data-nora-digest="window" data-motion-enabled="' + str(motion is True).lower() + '">'
            + '<div class="tg-digest-avatar"><div class="tg-digest-orbit" aria-hidden="true"></div>'
            + '<span class="tg-digest-trail" aria-hidden="true"></span><span class="tg-digest-trail tg-digest-trail-b" aria-hidden="true"></span>'
            + nora_character_html(compact=False) + '</div><div class="tg-digest-copy">' + scope
            + '<h2>' + escape(t("NORA 근거 요약", "NORA evidence digest")) + '</h2><p>' + escape(name) + '</p>'
            + '<p>' + escape(t("불러온 자료를 구조화해 요약합니다. 독성·안전성·규제 판정이 아닙니다.", "A structured summary of loaded records. Not a toxicity, safety or regulatory decision."))
            + '</p></div></section>')


def fact_html(text: str, *, kind: str = "", qualifications: list[str] | None = None, source_ids: list[str] | None = None,
              reported_result: str | None = None) -> str:
    badge = ""
    if kind == "reported_study":
        outcome = reported_result if reported_result in {"positive", "negative", "equivocal"} else "unknown"
        label = {
            "positive": t("해당 시험 보고: 양성", "Reported assay: positive"),
            "negative": t("해당 시험 보고: 음성", "Reported assay: negative"),
            "equivocal": t("해당 시험 보고: 불명확", "Reported assay: equivocal"),
            "unknown": t("해당 시험 보고: 미확인", "Reported assay: unknown"),
        }[outcome]
        badge = '<span class="tg-digest-outcome" data-outcome="' + outcome + '">' + escape(label) + '</span>'
    details = "".join('<small>' + escape(value) + '</small>' for value in (qualifications or []) if plain(value))
    identifiers = [plain(value) for value in (source_ids or []) if plain(value)]
    references = ', '.join(identifiers)
    if references:
        details += ('<details class="tg-digest-source-ids"><summary>'
                    + escape(t("출처 연결 {count}건 · ID 보기", "{count} source links · show IDs", count=len(identifiers)))
                    + '</summary><small>' + escape(t("출처 ID: ", "Source IDs: ") + references) + '</small></details>')
    return ('<article class="tg-digest-fact" data-fact-kind="' + escape(kind, quote=True) + '">' + badge + '<p>'
            + escape(text) + '</p>' + details + '</article>')


def story_lead_html(text: str, *, target_id: str) -> str:
    return ('<section class="tg-digest-story" data-nora-story="lead" data-target-id="'
            + escape(plain(target_id), quote=True) + '"><p>' + escape(plain(text)) + '</p></section>')


def story_card_html(title: str, text: str, *, section: str, status: str,
                    excerpts: list[Mapping[str, Any]] | None = None, item_count: int = 0) -> str:
    """Show bounded original excerpts; full quotations stay in provenance views."""
    entries = []
    for item in excerpts or []:
        quote = plain(item.get("quote"))
        authored = plain(item.get("quote_language")) == "authored_curated_bilingual_paraphrase"
        if authored:
            item_text = display_text(item.get("text"))
            if item_text:
                entries.append('<small>' + escape(t("사전 작성 공개 라벨 참고 요약", "Authored public-label reference summary"))
                    + '</small><p>' + escape(item_text) + '</p>')
            continue
        if not quote:
            continue
        context = ""
        if item.get("quote_language") == "original_source_summary":
            item_text = display_text(item.get("text"))
            context = '<p>' + escape(item_text) + '</p>' if item_text else ""
            conditions = item.get("conditions")
            if isinstance(conditions, Mapping):
                labels = {
                    "test_system": t("시험계", "Test system"), "species": t("종", "Species"),
                    "metabolic_activation": t("대사활성화", "Metabolic activation"), "route": t("경로", "Route"),
                    "dose_text": t("용량·농도", "Dose/concentration"), "exposure_time": t("노출·채취", "Exposure/sampling"),
                    "study_date": t("기록된 시험일", "Recorded study date"),
                }
                context += ''.join('<small>' + escape(label + ": " + plain(conditions.get(field))) + '</small>'
                    for field, label in labels.items() if plain(conditions.get(field)))
        shortened = len(quote) > 420
        excerpt = quote[:420] + "…" if shortened else quote
        label = (t("기존 시험 요약의 원문 · 번역하지 않음", "Retained assay-summary wording · original language")
            if item.get("quote_language") == "original_source_summary" else
            t("출처 원문 · 번역하지 않음", "Source wording · original language"))
        if shortened or item.get("value_truncated"):
            label += t(" · 표시 발췌·전체 기록은 아래 근거에서 확인", " · display excerpt; see evidence below for the full retained record")
        details = "".join('<small>' + escape(value) + '</small>' for value in _display_lines(item.get("qualifications")))
        entries.append(context + '<small>' + escape(label) + '</small><blockquote>' + escape(excerpt) + '</blockquote>' + details)
    count_text = (t("연결된 근거 {count}개 · 아래에서 조건별 전체 기록 확인", "{count} linked evidence entries · read all conditions below", count=item_count)
        if not entries else t("근거 항목 {shown}/{count}개 표시 · 아래에서 전체 근거 확인", "Showing {shown}/{count} evidence entries · all evidence below",
            shown=len(entries), count=item_count))
    count = ('<small>' + escape(count_text) + '</small>') if item_count > len(entries) else ""
    return ('<article class="tg-digest-story-card" data-nora-story="' + escape(section, quote=True)
            + '" data-evidence-status="' + escape(status, quote=True) + '"><h4>' + escape(title)
            + '</h4><p>' + escape(text) + '</p>' + ''.join(entries) + count + '</article>')


def _display_lines(value: Any) -> list[str]:
    return [text for item in value if (text := display_text(item))] if isinstance(value, list) else []
