"""Source-preserving excipient graphics, with explicit display languages.

The builders return escaped HTML and make no requests. Categories describe the
loaded evidence; their colours and glyphs are never numerical risk measures.
"""
from __future__ import annotations

from html import escape
import math
import re
from urllib.parse import urlsplit


_FACTORS = ("moisture", "heat", "light", "oxidation", "ph", "mechanical")
_FACTOR_LABELS = {
    "moisture": ("수분·습도", "Water and humidity"),
    "heat": ("온도·열", "Temperature and heat"),
    "light": ("빛", "Light"),
    "oxidation": ("산소·산화", "Oxygen and oxidation"),
    "ph": ("pH·전해질", "pH and electrolytes"),
    "mechanical": ("혼합·전단·압축", "Mixing, shear and compaction"),
}
_STATUS_LABELS = {
    "sensitive": ("취약성 보고", "Sensitivity reported"),
    "conditional": ("조건에 따라 영향", "Condition-dependent effect"),
    "not_established": ("자료 미확인", "Not established"),
}
_STATUS_GLYPHS = {"sensitive": "!", "conditional": "~", "not_established": "?"}
_ICON_PATHS = {
    "moisture": '<path d="M12 3C9 7 5 11 5 15a7 7 0 0 0 14 0c0-4-4-8-7-12Z"/><path d="M8 15a4 4 0 0 0 4 4"/>',
    "heat": '<path d="M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0Z"/><path d="M12 8v9"/><circle cx="12" cy="18" r="1"/>',
    "light": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
    "oxidation": '<circle cx="8" cy="12" r="4"/><circle cx="17" cy="8" r="3"/><path d="m11 10 3-1m-3 6 5 3"/><circle cx="18" cy="19" r="2"/>',
    "ph": '<path d="M9 3h6m-5 0v7l-5 8a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-8V3M8 15h8"/><path d="M10 18h.01M14 17h.01"/>',
    "mechanical": '<path d="M3 8h7l3-4m8 12h-7l-3 4M3 5v6m18 2v6M8 8l8 8M8 16l8-8"/>',
    "property": '<path d="M4 5h16M4 12h16M4 19h16"/><circle cx="9" cy="5" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="8" cy="19" r="2"/>',
    "form": '<path d="m12 3 8 4v10l-8 4-8-4V7l8-4Zm-8 4 8 4 8-4m-8 4v10"/>',
    "storage": '<path d="M4 8h16v13H4V8Zm-1 0 2-5h14l2 5M9 12h6"/>',
    "compatibility": '<circle cx="6" cy="7" r="3"/><circle cx="18" cy="17" r="3"/><path d="m8 9 8 6M15 4h5v5M4 15v5h5"/>',
}


def _is_en(locale: str) -> bool:
    return locale == "en"


def _text(ko: str, en: str, locale: str) -> str:
    return en if _is_en(locale) else ko


def _local(value, locale: str) -> str:
    if isinstance(value, dict):
        value = value.get("en" if _is_en(locale) else "ko", "")
    return "" if value is None else str(value)


def _e(value) -> str:
    return escape("" if value is None else str(value), quote=True)


def _icon(name: str) -> str:
    paths = _ICON_PATHS.get(name, _ICON_PATHS["property"])
    return ('<svg class="tx-exc-icon" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true" focusable="false">' + paths + "</svg>")


def _property_icon(item: dict) -> str:
    """Choose a pictogram by the authored property name, never its value."""
    name = _local(item.get("property"), "en").casefold()
    if re.search(r"\bph\b", name):
        return "ph"
    if re.search(r"melt|thermal|temperature|heat|soften|glass.transition|decompos", name):
        return "heat"
    if re.search(r"water|moisture|hygroscop|solubility|solvent", name):
        return "moisture"
    if re.search(r"oxid|peroxide", name):
        return "oxidation"
    if re.search(r"viscos|compress|flow|particle|shear", name):
        return "mechanical"
    if re.search(r"density|composition|substitut|molecular|formula", name):
        return "form"
    return "property"


def _status(item: dict) -> str:
    value = item.get("status")
    return value if value in _STATUS_LABELS else "not_established"


def _safe_url(value) -> str:
    value = str(value or "")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return ""
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username else ""
    except ValueError:
        return ""


def _sources_html(profile: dict, ids, locale: str) -> str:
    registry = {source.get("id"): (number, source)
                for number, source in enumerate(profile.get("sources", []), 1)}
    links = []
    for identifier in dict.fromkeys(ids or []):
        if identifier not in registry:
            label = _text("근거 미연결", "Source unavailable", locale)
            links.append(f'<span data-source-id="{_e(identifier)}">{_e(label)}</span>')
            continue
        number, source = registry[identifier]
        label = _text(f"근거{number}", f"Source{number}", locale)
        title = str(source.get("title", ""))
        url = _safe_url(source.get("url"))
        attrs = f'data-source-id="{_e(identifier)}" title="{_e(title)}"'
        if url:
            links.append(f'<a href="{_e(url)}" {attrs} target="_blank" rel="noopener noreferrer">{_e(label)}</a>')
        else:
            links.append(f'<span {attrs}>{_e(label)}</span>')
    if not links:
        return '<span class="tx-exc-muted">' + _e(_text("등록 근거 없음", "No source recorded", locale)) + "</span>"
    return '<div class="tx-exc-sources">' + " ".join(links) + "</div>"


def _details(profile: dict, ids, locale: str, conditions: str = "", handling: str = "") -> str:
    summary = _text("조건·근거", "Conditions and sources", locale)
    content = ""
    if conditions:
        content += '<p><strong>' + _e(_text("조건·범위", "Conditions and scope", locale)) + ":</strong> " + _e(conditions) + "</p>"
    if handling:
        content += '<p><strong>' + _e(_text("취급·검토", "Handling and review", locale)) + ":</strong> " + _e(handling) + "</p>"
    return ('<details class="tx-exc-details"><summary>' + _e(summary) + "</summary><div>" +
            content + _sources_html(profile, ids, locale) + "</div></details>")


def _legend(locale: str) -> str:
    keys = []
    for status in _STATUS_LABELS:
        label = _text(*_STATUS_LABELS[status], locale)
        keys.append(f'<span class="tx-exc-legend-key tx-exc-status--{status}">'
                    f'<b aria-hidden="true">{_STATUS_GLYPHS[status]}</b>{_e(label)}</span>')
    note = _text("자료 미확인은 그 환경에서 안정하다는 뜻이 아닙니다. 범주 간 위험 순위나 수치 점수는 부여하지 않습니다.",
                 "Missing evidence does not establish stability. Categories are not a numerical score or a risk ranking.", locale)
    return '<div class="tx-exc-legend">' + "".join(keys) + '</div><p class="tx-exc-legend-note">' + _e(note) + "</p>"


def chips_html(items: list[str]) -> str:
    """Render already-localized labels without interpreting their meaning."""
    return '<div class="tx-exc-chips">' + "".join('<span class="tx-exc-chip">' + _e(item) + "</span>" for item in items) + "</div>"


def environment_map_html(profile: dict, locale: str) -> str:
    """Six evidence categories; unknown is an explicitly labelled grey tile."""
    by_factor = {item.get("factor"): item for item in profile.get("vulnerabilities", [])}
    tiles = []
    for factor in _FACTORS:
        item = by_factor.get(factor, {})
        status = _status(item)
        name = _text(*_FACTOR_LABELS[factor], locale)
        label = _text(*_STATUS_LABELS[status], locale)
        full = " · ".join(filter(None, [name, label, _local(item.get("effect"), locale), _local(item.get("conditions"), locale)]))
        tiles.append(f'<div class="tx-exc-env-tile tx-exc-status--{status}" data-factor="{factor}" data-status="{status}" title="{_e(full)}">'
                     '<div class="tx-exc-tile-heading">' + _icon(factor) + '<span>' + _e(name) + "</span></div>"
                     f'<div class="tx-exc-status-label"><b aria-hidden="true">{_STATUS_GLYPHS[status]}</b><span>{_e(label)}</span></div></div>')
    label = _text("환경별 근거 요약", "Environmental evidence overview", locale)
    return '<section class="tx-exc-graphics" aria-label="' + _e(label) + '"><div class="tx-exc-environment-grid">' + "".join(tiles) + "</div>" + _legend(locale) + "</section>"


def property_cards_html(profile: dict, locale: str) -> str:
    """Keep complete values and original units; no numerical inference."""
    cards = []
    for index, item in enumerate(profile.get("physicochemical", [])):
        name, value = _local(item.get("property"), locale), _local(item.get("value"), locale)
        value_class = "tx-exc-value--short" if len(value) <= 28 else "tx-exc-value--text"
        cards.append(f'<article class="tx-exc-card" data-property-index="{index}">'
                     '<div class="tx-exc-card-heading">' + _icon(_property_icon(item)) + '<h4>' + _e(name) + "</h4></div>"
                     f'<div class="tx-exc-value {value_class}">{_e(value)}</div>' +
                     _details(profile, item.get("source_ids", []), locale, _local(item.get("conditions"), locale)) + "</article>")
    label = _text("물리화학적 특성", "Physicochemical properties", locale)
    return '<section class="tx-exc-graphics tx-exc-property-grid" aria-label="' + _e(label) + '">' + "".join(cards) + "</section>"


def localized_formula(variant: dict, locale: str) -> str:
    """Prefer authored display prose; retain an actual chemical formula."""
    display = _local(variant.get("formula_display"), locale)
    if display:
        return display
    raw = str(variant.get("formula", ""))
    # Legacy records combine language prose in a single formula field.
    known = {
        "조성 분포 / composition distribution": ("조성 분포", "Composition distribution"),
        "(C6H10O5)n + 말단기 / end groups": ("(C6H10O5)n + 말단기", "(C6H10O5)n + end groups"),
        "가변 혼합물 / variable mixture": ("가변 혼합물", "Variable mixture"),
        "약 10CaO·3P2O5·H2O / approximate": ("약 10CaO·3P2O5·H2O", "Approximately 10CaO·3P2O5·H2O"),
    }
    return _text(*known[raw], locale) if raw in known else raw


def _finite_positive(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def _number(value) -> str:
    return format(value, ",.10f").rstrip("0").rstrip(".")


def _mass_text(variant: dict, locale: str) -> str:
    mass = variant.get("molecular_weight", {})
    low, high = mass.get("range_min"), mass.get("range_max")
    unit = str(mass.get("unit", "g/mol"))
    if _finite_positive(low) and _finite_positive(high) and low <= high:
        return f"{_number(low)}–{_number(high)} {unit}"
    value = mass.get("value")
    if _finite_positive(value):
        return f"{_number(value)} {unit}"
    return _text("고정값 없음", "No single fixed value", locale)


def _statistic_text(variant: dict, locale: str) -> str:
    mass = variant.get("molecular_weight", {})
    display = _local(mass.get("statistic_display"), locale)
    if display:
        return display
    statistic = str(mass.get("statistic", ""))
    # Match an asserted statistic, not the words in 'not explicitly Mw/Mn'.
    match = re.match(r"^\s*(Mw|Mn)\b", statistic)
    if match:
        kind = match.group(1)
        label = _text("중량평균 Mw", "Weight average Mw", locale) if kind == "Mw" else _text("수평균 Mn", "Number average Mn", locale)
        methods = [method for method in ("SEC", "MALLS", "GPC") if re.search(r"\b" + method + r"\b", statistic)]
        return label + (" · " + "/".join(methods) if methods else "")
    if statistic:
        return _text("평균값 · 통계 유형 미명시", "Average · statistic unspecified", locale)
    if mass.get("range_min") is not None:
        return _text("범위 · 값의 의미 확인", "Range · consult the stated basis", locale)
    return ""


def form_cards_html(profile: dict, locale: str) -> str:
    """Show average/specification scope beside mass, never a fake distribution."""
    cards = []
    for index, variant in enumerate(profile.get("identity_variants", [])):
        mass = variant.get("molecular_weight", {})
        statistic = _statistic_text(variant, locale)
        badge = '<div class="tx-exc-form-statistic">' + _e(statistic) + "</div>" if statistic else ""
        basis = _local(mass.get("basis"), locale)
        units = variant.get("graph_formula_units", 1)
        unit_note = ""
        if isinstance(units, int) and not isinstance(units, bool) and units != 1:
            unit_note = _text(f"구조 그림: 화학식 단위 {units}개 · 질량: 화학식 단위 1개 기준",
                              f"Graph: {units} formula units · mass: per formula unit", locale)
        cards.append(f'<article class="tx-exc-card tx-exc-form-card" data-variant-index="{index}">'
                     '<div class="tx-exc-card-heading">' + _icon("form") + '<h4>' + _e(_local(variant.get("name"), locale)) + "</h4></div>"
                     '<div class="tx-exc-value tx-exc-value--short">' + _e(_mass_text(variant, locale)) + "</div>" + badge +
                     '<div class="tx-exc-formula">' + _e(localized_formula(variant, locale)) + "</div>"
                     '<p class="tx-exc-mass-basis">' + _e(basis) + "</p>" +
                     ('<p class="tx-exc-mass-basis">' + _e(unit_note) + "</p>" if unit_note else "") +
                     _details(profile, variant.get("source_ids", []), locale) + "</article>")
    label = _text("참고 형태·등급별 분자량", "Molecular masses by reference form and grade", locale)
    return '<section class="tx-exc-graphics tx-exc-form-grid" aria-label="' + _e(label) + '">' + "".join(cards) + "</section>"


def comparison_matrix_html(records: list[dict], locale: str) -> str:
    """Compare categorical evidence with full condition labels per cell."""
    first = _text("부형제", "Excipient", locale)
    headers = '<th scope="col">' + _e(first) + "</th>" + "".join(
        '<th scope="col">' + _icon(factor) + '<span>' + _e(_text(*_FACTOR_LABELS[factor], locale)) + "</span></th>" for factor in _FACTORS)
    rows = []
    for record in records:
        profile = record.get("material_profile", {})
        by_factor = {item.get("factor"): item for item in profile.get("vulnerabilities", [])}
        name = str(record.get("name_en" if _is_en(locale) else "name_ko", ""))
        cells = []
        for factor in _FACTORS:
            item = by_factor.get(factor, {})
            status = _status(item)
            label = _text(*_STATUS_LABELS[status], locale)
            full = " · ".join(filter(None, [name, _text(*_FACTOR_LABELS[factor], locale), label,
                                             _local(item.get("effect"), locale), _local(item.get("conditions"), locale),
                                             _local(item.get("handling"), locale)]))
            cells.append(f'<td class="tx-exc-status--{status}" data-factor="{factor}" data-status="{status}" title="{_e(full)}" aria-label="{_e(full)}">'
                         f'<b class="tx-exc-matrix-glyph" aria-hidden="true">{_STATUS_GLYPHS[status]}</b><span>{_e(label)}</span></td>')
        rows.append('<tr><th scope="row">' + _e(name) + "</th>" + "".join(cells) + "</tr>")
    caption = _text("6개 환경 인자의 근거 범주 비교", "Evidence categories for six environmental factors", locale)
    return '<section class="tx-exc-graphics"><div class="tx-exc-matrix-scroll"><table class="tx-exc-matrix"><caption>' + _e(caption) + \
        "</caption><thead><tr>" + headers + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>" + _legend(locale) + "</section>"


def selected_comparison_html(records: list[dict], field: str, locale: str) -> str:
    """Let a selected comparison field change the visible, qualified cards."""
    if field == "molecular_weight":
        groups = []
        for record in records:
            name = str(record.get("name_en" if _is_en(locale) else "name_ko", ""))
            groups.append('<section class="tx-exc-comparison-group"><h4>' + _e(name) + "</h4>" +
                          form_cards_html(record.get("material_profile", {}), locale) + "</section>")
        return '<section class="tx-exc-graphics" data-comparison-field="molecular_weight">' + "".join(groups) + "</section>"
    if field not in _FACTORS:
        return ""
    cards = []
    for record in records:
        name = str(record.get("name_en" if _is_en(locale) else "name_ko", ""))
        profile = record.get("material_profile", {})
        item = next((item for item in profile.get("vulnerabilities", []) if item.get("factor") == field), {})
        status = _status(item)
        cards.append(f'<article class="tx-exc-card tx-exc-status--{status}" data-factor="{field}" data-status="{status}">'
                     '<div class="tx-exc-card-heading">' + _icon(field) + '<h4>' + _e(name) + "</h4></div>"
                     '<div class="tx-exc-detail-status">' + _e(_text(*_FACTOR_LABELS[field], locale)) + " · " +
                     _e(_text(*_STATUS_LABELS[status], locale)) + "</div>"
                     '<p class="tx-exc-effect">' + _e(_local(item.get("effect"), locale)) + "</p>" +
                     _details(profile, item.get("source_ids", []), locale, _local(item.get("conditions"), locale), _local(item.get("handling"), locale)) + "</article>")
    return '<section class="tx-exc-graphics" data-comparison-field="' + _e(field) + '"><div class="tx-exc-property-grid">' + "".join(cards) + "</div>" + _legend(locale) + "</section>"


def environmental_detail_html(profile: dict, locale: str) -> str:
    by_factor = {item.get("factor"): item for item in profile.get("vulnerabilities", [])}
    cards = []
    for factor in _FACTORS:
        item = by_factor.get(factor, {})
        status = _status(item)
        cards.append(f'<article class="tx-exc-card tx-exc-status--{status}" data-factor="{factor}" data-status="{status}">'
                     '<div class="tx-exc-card-heading">' + _icon(factor) + '<h4>' + _e(_text(*_FACTOR_LABELS[factor], locale)) + "</h4></div>"
                     '<div class="tx-exc-detail-status">' + _e(_text(*_STATUS_LABELS[status], locale)) + "</div>"
                     '<p class="tx-exc-effect">' + _e(_local(item.get("effect"), locale)) + "</p>" +
                     _details(profile, item.get("source_ids", []), locale, _local(item.get("conditions"), locale), _local(item.get("handling"), locale)) + "</article>")
    return '<section class="tx-exc-graphics tx-exc-detail-grid">' + "".join(cards) + "</section>"


def compatibility_html(profile: dict, locale: str) -> str:
    storage = profile.get("storage", {})
    cards = ['<article class="tx-exc-card tx-exc-storage-card"><div class="tx-exc-card-heading">' + _icon("storage") +
             '<h4>' + _e(_text("보관·포장", "Storage and packaging", locale)) + '</h4></div><p class="tx-exc-effect">' +
             _e(_local(storage, locale)) + "</p>" + _details(profile, storage.get("source_ids", []), locale) + "</article>"]
    for item in profile.get("incompatibilities", []):
        cards.append('<article class="tx-exc-card"><div class="tx-exc-card-heading">' + _icon("compatibility") + '<h4>' +
                     _e(_local(item.get("partner"), locale)) + '</h4></div><p class="tx-exc-effect">' +
                     _e(_local(item.get("effect"), locale)) + "</p>" +
                     _details(profile, item.get("source_ids", []), locale, _local(item.get("conditions"), locale)) + "</article>")
    return '<section class="tx-exc-graphics tx-exc-detail-grid">' + "".join(cards) + "</section>"


_STYLES = """
<style>
.tx-exc-graphics{color:#203b47;font-family:inherit;font-size:16px;margin:12px 0 24px;line-height:1.65}
.tx-exc-graphics *{box-sizing:border-box}
.tx-exc-graphics .tx-exc-icon{width:26px;height:26px;flex:0 0 26px;color:#177d8a}
.tx-exc-environment-grid,.tx-exc-property-grid,.tx-exc-form-grid,.tx-exc-detail-grid{display:grid;gap:20px;align-items:stretch}
.tx-exc-environment-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
.tx-exc-property-grid,.tx-exc-form-grid,.tx-exc-detail-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
.tx-exc-card,.tx-exc-env-tile{background:#fff;border:1px solid #d3e3e8;border-radius:18px;min-width:0;overflow-wrap:anywhere}
.tx-exc-card{padding:24px;box-shadow:0 6px 20px #1A44500A,inset 0 1px 0 #FFFFFF}
.tx-exc-card:not([data-status]){background:linear-gradient(150deg,#FFFFFF,#F9FCFD)}
.tx-exc-card-heading,.tx-exc-tile-heading{display:flex;gap:12px;align-items:center;min-width:0}
.tx-exc-card-heading>.tx-exc-icon,.tx-exc-tile-heading>.tx-exc-icon{width:46px;height:46px;flex:0 0 46px;padding:10px;border:1px solid #CEE3E7;border-radius:13px;color:#177d8a;background:linear-gradient(140deg,#F5FCFC,#E0F0F2);box-shadow:inset 0 1px 0 #FFFFFF,0 3px 0 -1px #D0E2E6}
.tx-exc-card-heading h4,.tx-exc-tile-heading>span{min-width:0}
.tx-exc-card-heading h4{font-size:16px!important;line-height:1.6!important;margin:0!important;padding:0!important;font-weight:650!important;color:#365460!important}
.tx-exc-value{margin:20px 0 16px;font-size:16px;font-weight:650;line-height:1.6;letter-spacing:-.015em;color:#143d4a;white-space:pre-wrap}
.tx-exc-value--short{font-size:clamp(24px,2.3vw,30px);font-variant-numeric:tabular-nums}
.tx-exc-value--text{font-size:16px;font-weight:550;letter-spacing:0;line-height:1.7}
.tx-exc-env-tile{padding:20px;min-height:164px;border-top:3px solid currentColor;box-shadow:0 5px 16px #1A445008;}
.tx-exc-tile-heading{font-size:16px;line-height:1.6;font-weight:650;color:#294a58;align-items:flex-start}
.tx-exc-status-label{display:flex;gap:9px;align-items:center;margin:19px 0 0;font-size:14px;line-height:1.6;font-weight:650}
.tx-exc-status-label b,.tx-exc-legend-key b{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border:1px solid currentColor;border-radius:9px;background:#FFFFFF99;font-size:18px;flex:0 0 28px;line-height:1}
.tx-exc-status--sensitive{color:#9a5b26;background-color:#fffaf4}
.tx-exc-status--conditional{color:#256b82;background-color:#f3fafc}
.tx-exc-status--not_established{color:#62717b;background-color:#f4f6f7;border-color:#dbe1e5}
.tx-exc-status--not_established .tx-exc-icon{color:#74838d}
.tx-exc-status--sensitive .tx-exc-tile-heading>.tx-exc-icon,.tx-exc-status--sensitive .tx-exc-card-heading>.tx-exc-icon{color:#9A5B26;border-color:#E6CDAE;background:linear-gradient(140deg,#FFFCF8,#F6E8D6);box-shadow:inset 0 1px 0 #FFFFFF,0 3px 0 -1px #E5D3BC}
.tx-exc-status--conditional .tx-exc-tile-heading>.tx-exc-icon,.tx-exc-status--conditional .tx-exc-card-heading>.tx-exc-icon{color:#256B82;border-color:#C6E0EA;background:linear-gradient(140deg,#F7FCFE,#E0EFF5);box-shadow:inset 0 1px 0 #FFFFFF,0 3px 0 -1px #CDE0E8}
.tx-exc-status--not_established .tx-exc-tile-heading>.tx-exc-icon,.tx-exc-status--not_established .tx-exc-card-heading>.tx-exc-icon{color:#74838D;border-color:#D9E1E6;background:linear-gradient(140deg,#FAFBFC,#E9EEF1);box-shadow:inset 0 1px 0 #FFFFFF,0 3px 0 -1px #DAE2E6}
.tx-exc-legend{display:flex;flex-wrap:wrap;gap:12px 20px;margin:20px 0 10px}
.tx-exc-legend-key{display:inline-flex;gap:8px;align-items:center;font-size:14px;line-height:1.65;background:transparent}
.tx-exc-legend-key b{width:22px;height:22px;flex-basis:22px;border-radius:6px;font-size:16px}
.tx-exc-legend-note{font-size:14px!important;color:#4d6672;margin:8px 0 0!important;line-height:1.7!important}
.tx-exc-details{border-top:1px solid #dce7eb;padding-top:14px;margin-top:18px;font-size:14px;line-height:1.75;color:#425e6b}
.tx-exc-details summary{color:#1e6174;font-size:14px;line-height:1.7;font-weight:650;cursor:pointer;list-style-position:inside;padding:2px 0}
.tx-exc-details summary:focus-visible{outline:2px solid #24899b;outline-offset:4px;border-radius:3px}
.tx-exc-details p{font-size:14px!important;line-height:1.75!important;margin:12px 0!important;white-space:pre-wrap}
.tx-exc-sources{display:flex;gap:9px;flex-wrap:wrap;margin-top:14px}
.tx-exc-sources a,.tx-exc-sources>span{display:inline-block;padding:5px 10px;border:1px solid #cbdfe5;border-radius:7px;background:#f5fafb;font-size:14px;line-height:1.6;color:#175d70!important;text-decoration:none}
.tx-exc-sources a:hover{text-decoration:underline;background:#eaf5f7}
.tx-exc-muted{color:#506773;font-size:14px;line-height:1.7}
.tx-exc-chips{display:flex;gap:9px;flex-wrap:wrap;margin:10px 0 16px}
.tx-exc-chip{font-size:14px;padding:6px 12px;line-height:1.6;border-radius:20px;border:1px solid #d6e8eb;color:#286674;background:#f0f8f9;overflow-wrap:anywhere}
.tx-exc-formula{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:15px;color:#365664;line-height:1.75;margin:13px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.tx-exc-composition{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:20px;min-height:220px;width:100%;padding:28px;box-sizing:border-box;border:1px solid #dce8eb;border-radius:16px;background:#fff;text-align:center;overflow-wrap:anywhere}
.tx-exc-composition strong{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:clamp(18px,2vw,24px);font-weight:600;line-height:1.7;color:#254f5e;max-width:100%;white-space:pre-wrap}
.tx-exc-composition span{font-size:16px;line-height:1.75;color:#49616e;max-width:46ch}
.tx-exc-form-statistic{color:#266b7a;background:#eef7f9;border-radius:6px;display:inline-block;padding:5px 9px;font-size:14px;line-height:1.65;font-weight:600}
.tx-exc-mass-basis{font-size:14px!important;line-height:1.75!important;color:#425e6b;margin:14px 0!important;white-space:pre-wrap}
.tx-exc-effect{font-size:16px!important;line-height:1.75!important;color:#304c5a;margin:16px 0!important;white-space:pre-wrap}
.tx-exc-detail-status{font-size:14px;line-height:1.65;font-weight:650;margin-top:14px}
.tx-exc-comparison-group>h4{font-size:18px!important;line-height:1.6!important;font-weight:650!important;color:#2b5665!important;margin:24px 0 12px!important;padding:0!important}
.tx-exc-matrix-scroll{overflow-x:auto;border:1px solid #d4e2e8;border-radius:15px;background:#fff}
.tx-exc-matrix{border-collapse:separate;border-spacing:0;min-width:940px;width:100%;font-size:14px;line-height:1.65}
.tx-exc-matrix caption{text-align:left;color:#294b5a;font-size:16px;line-height:1.6;font-weight:650;padding:18px 20px;background:#f1f7f9;caption-side:top}
.tx-exc-matrix th,.tx-exc-matrix td{padding:16px 14px;border-right:1px solid #dce7ec;border-bottom:1px solid #dce7ec;vertical-align:middle;text-align:center;line-height:1.65}
.tx-exc-matrix thead th{background:#eef5f7;color:#2a4b59;font-size:14px;font-weight:650}
.tx-exc-matrix thead th span{display:block;margin-top:8px}
.tx-exc-matrix .tx-exc-icon{width:24px;height:24px}
.tx-exc-matrix tbody th{text-align:left;color:#294a58;background:#fff;max-width:240px;overflow-wrap:anywhere;font-size:14px;font-weight:650}
.tx-exc-matrix td span{display:block;font-size:14px;line-height:1.65}
.tx-exc-matrix-glyph{font-size:22px;display:block;margin:0 0 6px;line-height:1.3}
.tx-exc-matrix tr:last-child>*{border-bottom:0}.tx-exc-matrix tr>*:last-child{border-right:0}
@media(max-width:1100px){.tx-exc-environment-grid,.tx-exc-property-grid,.tx-exc-form-grid,.tx-exc-detail-grid{gap:18px}.tx-exc-card{padding:22px}}
@media(max-width:800px){.tx-exc-environment-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.tx-exc-card{padding:20px}.tx-exc-env-tile{padding:19px 18px}.tx-exc-value--short{font-size:22px}}
@media(max-width:610px){.tx-exc-property-grid,.tx-exc-form-grid,.tx-exc-detail-grid{grid-template-columns:minmax(0,1fr)}.tx-exc-environment-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.tx-exc-card{padding:20px 18px}.tx-exc-env-tile{padding:17px 14px;min-height:160px}.tx-exc-tile-heading{font-size:16px;gap:9px;flex-wrap:wrap}.tx-exc-status-label{font-size:14px;margin-top:16px;gap:7px}.tx-exc-graphics .tx-exc-icon{width:24px;height:24px;flex-basis:24px}.tx-exc-graphics :is(.tx-exc-card-heading,.tx-exc-tile-heading)>.tx-exc-icon{width:42px;height:42px;flex-basis:42px;padding:9px}.tx-exc-legend{gap:12px 16px}.tx-exc-composition{padding:23px 18px}}
@media(max-width:420px){.tx-exc-environment-grid{grid-template-columns:minmax(0,1fr)}.tx-exc-env-tile{min-height:0;padding:18px}.tx-exc-tile-heading{flex-wrap:nowrap}.tx-exc-status-label{margin-top:14px}.tx-exc-card-heading h4{font-size:15px!important}}
</style>
"""


def install_styles() -> None:
    """Install only styles owned by this module, without global app selectors."""
    import streamlit as st

    st.markdown(_STYLES, unsafe_allow_html=True)
