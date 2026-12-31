"""Graphic, offline PDF records of a verified compound review snapshot.

The report preserves separate rule, statistical-model and user-evidence lanes.
It does not execute a model, certify a study, adopt an AI or assign a final class.
"""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from io import BytesIO
import json
import math
from numbers import Real
from pathlib import Path
from threading import RLock

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .ndsri_pdf_export import _CRITERIA, _GAPS, _Text, _code, _fit_image, _font, _safe_url

SCHEMA = "compound-graphic-pdf.v1"
VERSION = "compound-graphic-pdf.2026-12-31.v1"
DEFAULT_FONT_PATH = Path(__file__).resolve().parents[1] / "assets/fonts/NotoSansKR-Regular.ttf"
_PDF_LOCK = RLock()
_PW, _PH = landscape(A4)
_MARGIN = 34
_WIDTH = _PW - 2 * _MARGIN
_NAVY = colors.HexColor("#193e50")
_TEAL = colors.HexColor("#428995")
_ORANGE = colors.HexColor("#bc703c")
_AMBER = colors.HexColor("#a07d47")
_MUTED = colors.HexColor("#647b86")
_PALE = colors.HexColor("#eef4f6")
_LINE = colors.HexColor("#d4e1e6")
_GRAY = colors.HexColor("#b8c8ce")
_WHITE = colors.white


class CompoundPdfExportError(ValueError):
    """The selected compound review could not be truthfully exported."""


def _l(ko, en, locale):
    return en if locale == "en" else ko


def _localized(value, locale, fallback=""):
    return str(value.get(locale) or value.get("en") or fallback) if isinstance(value, Mapping) else str(value or fallback)


def _number(value):
    return float(value) if isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value) else None


def _table(rows, widths, text, *, headers=True, compact=False):
    data = [[cell if isinstance(cell, (Paragraph, Image, Drawing)) else text.p(cell, "white" if headers and i == 0 else "small")
             for cell in row] for i, row in enumerate(rows)]
    table = LongTable(data, colWidths=widths, repeatRows=1 if headers else 0,
                      hAlign="LEFT", splitByRow=1, splitInRow=1)
    pad = 3 if compact else 6
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 7),
             ("RIGHTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), pad),
             ("BOTTOMPADDING", (0, 0), (-1, -1), pad), ("LINEBELOW", (0, 0), (-1, -1), .35, _LINE)]
    if headers:
        style += [("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                  ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_WHITE, _PALE])]
    table.setStyle(TableStyle(style))
    return table


def _lines(value, font, size, width, maximum=3):
    """Wrap already-normalized text by font metrics; keep chart boxes bounded."""
    lines, current = [], ""
    for char in str(value):
        if char == "\n" or (current and pdfmetrics.stringWidth(current + char, font, size) > width):
            lines.append(current); current = "" if char == "\n" else char
        else:
            current += char
    if current: lines.append(current)
    if len(lines) > maximum:
        lines = lines[:maximum]
        tail = lines[-1]
        while tail and pdfmetrics.stringWidth(tail + "...", font, size) > width: tail = tail[:-1]
        lines[-1] = tail + "..."
    return lines or [""]


def _label(drawing, text, x, y, width, value, *, size=9, color=_NAVY, maximum=3, leading=None):
    lines = _lines(text.plain(value), text.font_name, size, width, maximum)
    for index, line in enumerate(lines):
        drawing.add(String(x, y - index * (leading or size * 1.35), line,
                           fontName=text.font_name, fontSize=size, fillColor=color))
    return y - len(lines) * (leading or size * 1.35)


def _card(text, title, value, detail, width, height=100, color=_TEAL):
    d = Drawing(width, height)
    d.add(Rect(0, 0, width, height, rx=9, ry=9, fillColor=_PALE, strokeColor=_LINE, strokeWidth=.6))
    d.add(Rect(0, height - 6, width, 6, fillColor=color, strokeWidth=0))
    _label(d, text, 12, height - 24, width - 24, title, size=9, color=_MUTED, maximum=1)
    _label(d, text, 12, height - 45, width - 24, value, size=14, color=color, maximum=2, leading=18)
    _label(d, text, 12, 24, width - 24, detail, size=7.7, color=_MUTED, maximum=2, leading=10)
    return d


def _cards(cards, text, *, height=100):
    gap = 10; width = (_WIDTH - gap * (len(cards) - 1)) / len(cards)
    cells = []
    for i, values in enumerate(cards):
        if i: cells.append(Spacer(gap, 1))
        cells.append(_card(text, *values[:3], width, height, values[3] if len(values) > 3 else _TEAL))
    widths = [width if i % 2 == 0 else gap for i in range(2 * len(cards) - 1)]
    table = Table([cells], colWidths=widths, hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return table


def _model_state(model, locale):
    labels = {"not_performed": ("모델 미실행", "Model not performed"), "completed": ("저장된 실행 패킷 재검토", "Saved execution packet replayed"),
              "failed": ("오류·연결 미확인", "Failed / unverified binding"), "unavailable": ("실행 환경 미확인", "Runtime unavailable"),
              "unsupported_input": ("지원 입력 범위 밖", "Unsupported model input")}
    return _l(*labels.get(model.get("run_status"), ("결과 표시 보류", "Result display withheld")), locale)


def _signal(value, locale):
    labels = {"positive": ("모델 신호: 양성", "Model signal: positive"), "negative": ("모델 신호: 음성", "Model signal: negative"),
              "equivocal": ("모델 신호: 불명확", "Model signal: equivocal"), "undetermined": ("모델 신호: 미확정", "Model signal: undetermined")}
    return _l(*labels.get(value, labels["undetermined"]), locale)


def _domain(value, locale):
    labels = {"in_domain": ("모델 적용영역 내", "Inside model domain"), "potentially_outside": ("적용영역 밖일 가능성", "Potentially outside domain"),
              "outside": ("모델 적용영역 밖", "Outside model domain"), "not_available": ("적용영역 미기록", "Domain not available")}
    return _l(*labels.get(value, ("적용영역 미확립", "Domain not established")), locale)


def _structure(data):
    from rdkit.Chem.Draw import rdMolDraw2D
    from .structure import canonical_molecule_from_smiles
    assessment = data["assessment"]
    mol, audit = canonical_molecule_from_smiles(assessment.get("canonical_smiles"))
    expected = assessment.get("structure_audit", {})
    atom_audit = data.get("atom_audit", {})
    atoms = atom_audit.get("trusted_highlight_atoms", [])
    if (mol is None or audit.get("status") != "passed" or audit.get("graph_fingerprint") != expected.get("graph_fingerprint")
            or not isinstance(atoms, list) or any(type(a) is not int or not 0 <= a < mol.GetNumAtoms() for a in atoms)):
        raise CompoundPdfExportError("The structure and audited highlight atoms are not current")
    draw = rdMolDraw2D.MolDraw2DCairo(1200, 660)
    draw.drawOptions().addAtomIndices = True; draw.drawOptions().padding = .12; draw.drawOptions().baseFontSize = .6
    rdMolDraw2D.PrepareAndDrawMolecule(draw, mol, highlightAtoms=atoms,
        highlightAtomColors={a: (1.0, .73, .48) for a in atoms})
    draw.FinishDrawing()
    return draw.GetDrawingText()


def _category_chart(view, text, locale):
    rows = view.get("categories", [])
    height = max(92, 32 + len(rows) * 19)
    d = Drawing(_WIDTH, height)
    maximum = max((r.get("total_rules", 0) for r in rows), default=1) or 1
    x, bar_width = 255, 352
    for i, row in enumerate(rows):
        y = height - 18 - i * 19
        _label(d, text, 0, y, 245, row.get("category_label", ""), size=8.3, maximum=1)
        cursor = x
        for key, color in (("matched_rules", _ORANGE), ("unmatched_rules", _GRAY), ("withheld_rules", _AMBER)):
            count = row.get(key)
            if type(count) is int and count > 0:
                width = bar_width * count / maximum
                d.add(Rect(cursor, y - 2, width, 12, fillColor=color, strokeWidth=0)); cursor += width
        label = f"{row.get('matched_rules', '-')} / {row.get('unmatched_rules', '-')} / {row.get('withheld_rules', '-')}"
        _label(d, text, x + bar_width + 12, y, _WIDTH - x - bar_width - 12, label, size=8, maximum=1)
    _label(d, text, 0, 6, _WIDTH, _l("막대와 오른쪽 수치: 일치 / 비일치 / 보류 규칙 수. 전체 독성 범위나 위험도 비율이 아닙니다.",
        "Bars and counts: matched / unmatched / withheld rules. Not toxicological coverage or risk ratios.", locale), size=7.3, color=_MUTED, maximum=1)
    return d


def _rule_tiles(view, text, locale):
    rows = view.get("rows", [])
    columns, gap, height = 4, 6, 39
    width = (_WIDTH - gap * (columns - 1)) / columns
    d = Drawing(_WIDTH, math.ceil(max(1, len(rows)) / columns) * (height + gap))
    for i, row in enumerate(rows):
        x = (i % columns) * (width + gap); y = d.height - (i // columns + 1) * (height + gap)
        count = row.get("match_count")
        color = _ORANGE if type(count) is int and count > 0 else _GRAY if type(count) is int else _AMBER
        d.add(Rect(x, y, width, height, rx=5, ry=5, fillColor=_PALE, strokeColor=_LINE, strokeWidth=.5))
        d.add(Rect(x, y, 4, height, fillColor=color, strokeWidth=0))
        _label(d, text, x + 10, y + 30, width - 43, row.get("label", ""), size=7.6, maximum=2, leading=10)
        _label(d, text, x + width - 30, y + 18, 24, str(count) if type(count) is int else "-", size=16, color=color, maximum=1)
    return d


def _adi_chart(model, text, locale):
    d = Drawing(_WIDTH, 95)
    app = model.get("applicability", {}) if isinstance(model.get("applicability"), Mapping) else {}
    adi = _number(app.get("adi")) if model.get("run_status") == "completed" else None
    adi = adi if adi is not None and 0 <= adi <= 1 else None
    _label(d, text, 0, 77, _WIDTH, _l("적용영역 지수 ADI - 독성·안전 확률이 아닙니다", "Applicability-domain index ADI - not a toxicity or safety probability", locale), size=10, color=_TEAL, maximum=1)
    x, width = 0, _WIDTH - 170
    if adi is None:
        d.add(Rect(x, 36, width, 14, rx=4, ry=4, fillColor=_PALE, strokeColor=_LINE))
        _label(d, text, width + 15, 39, 155, _l("미기록 / 0이 아님", "Unavailable / not zero", locale), size=9, color=_MUTED, maximum=1)
    else:
        for start, end, color in ((0, .65, _GRAY), (.65, .9, colors.HexColor("#ddcbaa")), (.9, 1, _TEAL)):
            d.add(Rect(x + width * start, 36, width * (end - start), 14, fillColor=color, strokeWidth=0))
        d.add(Line(x + width * adi, 31, x + width * adi, 58, strokeColor=_NAVY, strokeWidth=1.6))
        _label(d, text, width + 15, 39, 155, f"ADI {adi:g}", size=13, color=_TEAL, maximum=1)
    for value in (0, .65, .9, 1):
        _label(d, text, x + value * width - (8 if value else 0), 20, 38, str(value), size=7.5, color=_MUTED, maximum=1)
    _label(d, text, 0, 4, _WIDTH, _l("모델 정책 기준: 0.9 이상 적용영역 내 / 0.65 이상 0.9 미만 밖일 가능성 / 0.65 미만 밖.",
        "Model policy: >=0.9 in domain / >=0.65 and <0.9 potentially outside / <0.65 outside.", locale), size=7.3, color=_MUTED, maximum=1)
    return d


def _ich_grid(review, text, locale):
    matrix = review.get("classification", {}).get("matrix", [])
    criteria = list(dict.fromkeys(k for row in matrix for k in row.get("required", [])))
    d = Drawing(_WIDTH, 330)
    if not matrix:
        _label(d, text, 20, 280, _WIDTH - 40, _l("근거 행렬 표시 보류", "Evidence matrix display withheld", locale), size=18, color=_AMBER)
        _label(d, text, 20, 245, _WIDTH - 40, _l("현재 구조·출처·검토 입력의 연결이 확인되지 않았습니다. 미검토·보류는 음성 결과가 아닙니다.",
            "Current graph, source or review-input linkage is unconfirmed. Unreviewed or withheld is not a negative result.", locale), size=11, color=_MUTED)
        return d
    start, step, top = 286, min(48, (_WIDTH - 310) / max(1, len(criteria))), 292
    for i, criterion in enumerate(criteria):
        _label(d, text, start + i * step - 3, top + 22, 24, chr(65 + i), size=9, color=_TEAL, maximum=1)
    states = {"supported_review_path": ("조건부 기준 입력", "Conditional criteria entered"),
              "evidence_missing": ("추가 근거 필요", "Additional evidence needed"),
              "blocked_scope": ("별도 범위 검토", "Specialist scope review"), "conflicting": ("상충 근거", "Conflicting evidence")}
    for i, row in enumerate(matrix):
        y = top - i * 35
        d.add(Rect(0, y - 21, _WIDTH, 33, fillColor=_PALE if i % 2 == 0 else _WHITE, strokeWidth=0))
        _label(d, text, 8, y - 2, 75, "Class " + str(row.get("class")), size=11, maximum=1)
        status = row.get("status"); color = _TEAL if status == "supported_review_path" else _AMBER if status in {"blocked_scope", "conflicting"} else _MUTED
        _label(d, text, 91, y - 2, 185, _l(*states.get(status, ("표시 보류", "Display withheld")), locale), size=8.5, color=color, maximum=1)
        for j, criterion in enumerate(criteria):
            x = start + j * step
            if criterion not in row.get("required", []):
                d.add(Line(x - 4, y, x + 4, y, strokeColor=_GRAY, strokeWidth=1))
            elif criterion in row.get("met", []):
                d.add(Circle(x, y, 5, fillColor=_TEAL, strokeColor=_TEAL))
            else:
                d.add(Circle(x, y, 5, fillColor=_WHITE, strokeColor=_GRAY, strokeWidth=1.2))
    for i, criterion in enumerate(criteria):
        column, line = i % 3, i // 3
        label = chr(65 + i) + "  " + _code(criterion, locale, _CRITERIA)
        _label(d, text, column * (_WIDTH / 3), 117 - line * 25, _WIDTH / 3 - 10, label, size=7.4, maximum=2, leading=9)
    d.add(Circle(6, 18, 4, fillColor=_TEAL, strokeColor=_TEAL))
    _label(d, text, 17, 15, 180, _l("충족 입력", "Entered criterion met", locale), size=8, maximum=1)
    d.add(Circle(221, 18, 4, fillColor=_WHITE, strokeColor=_GRAY))
    _label(d, text, 232, 15, 240, _l("누락 기준", "Criterion missing", locale), size=8, maximum=1)
    _label(d, text, 478, 15, 280, _l("- 해당 경로의 필수 기준 아님", "- Not required for this path", locale), size=8, color=_MUTED, maximum=1)
    return d


def _review_state(data, locale):
    state = data.get("context", {}).get("review_state")
    if state == "withheld" or data.get("intake_review", {}).get("status") != "current":
        return _l("근거 연결 보류", "Evidence binding withheld", locale)
    request = data.get("intake_review", {}).get("request", {})
    if state == "default_unreviewed" or not (request.get("human_review_confirmed") and request.get("reviewer")):
        return _l("미검토 / 기본 입력", "Unreviewed / default inputs", locale)
    return _l("사용자 근거 입력 연결", "User evidence inputs linked", locale)


def _candidate(review, locale):
    value = review.get("classification", {}).get("candidate_class")
    return "Class " + str(value) if type(value) is int and 1 <= value <= 5 else _l("미결정", "Unassigned", locale)


def render_compound_pdf(snapshot, *, font_path=None):
    """Render the current source-bound compound snapshot, with vector charts."""
    from .compound_report_snapshot import validate_compound_report_snapshot
    try:
        data = validate_compound_report_snapshot(snapshot)
        font_name, coverage = _font(font_path)
    except Exception as exc:
        raise CompoundPdfExportError("The compound snapshot or embedded font is unavailable") from exc
    assessment, review, model, view, metadata = (data[k] for k in ("assessment", "intake_review", "model", "dashboard", "metadata"))
    locale = metadata.get("locale", "ko")
    if locale not in {"ko", "en"}: raise CompoundPdfExportError("Unsupported report language")
    text = _Text(font_name, coverage)
    text.styles["body"].fontSize = 8.5; text.styles["body"].leading = 12
    text.styles["small"].fontSize = 7.5; text.styles["small"].leading = 10.5
    title = _l("화합물 구조·유전독성 근거 검토", "Compound structure and genotoxicity evidence review", locale)
    name = str(metadata.get("compound_name") or _l("입력 화합물", "Submitted compound", locale))
    visible_name = name if len(name) <= 130 else name[:127] + "..."
    structure = assessment.get("structure_audit", {})
    binding = metadata.get("input_binding", {})
    inventory = assessment.get("screening_inventory", {})
    story = [text.p("ToxiScope / ToxiGuard", "small"), text.p(title, "title"), text.p(visible_name, "heading"),
        text.p(_l("현재 입력 구조의 경고 패턴, 저장된 QSAR 결과, ICH M7 검토 근거를 서로 다른 방법으로 읽습니다.",
            "Read structural patterns, saved QSAR outputs and ICH M7 evidence as distinct review methods.", locale)), Spacer(1, 8)]
    from rdkit.Chem import Descriptors, rdMolDescriptors
    from .structure import canonical_molecule_from_smiles
    molecule, _ = canonical_molecule_from_smiles(assessment["canonical_smiles"])
    formula = rdMolDescriptors.CalcMolFormula(molecule)
    weight = Descriptors.MolWt(molecule)
    dose = binding.get("daily_dose_mg")
    identity = "\n".join([_l("분자식: ", "Formula: ", locale) + formula,
        _l("분자량: ", "Molecular weight: ", locale) + f"{weight:.3f} g/mol " + _l("(계산값)", "(calculated)", locale),
        _l("원자 수 / 강조 원자 수: ", "Atoms / highlighted atoms: ", locale) + f"{molecule.GetNumAtoms()} / {len(data.get('atom_audit', {}).get('trusted_highlight_atoms', []))}",
        _l("입력 용량: ", "Entered dose: ", locale) + (f"{dose:g} mg/day" if _number(dose) is not None else _l("미입력", "Not entered", locale)),
        _l("구조 연결: ", "Graph binding: ", locale) + str(structure.get("graph_fingerprint", ""))[:20],
        _l("주황색: 현재 규칙의 일치 원자. 원자 번호는 0 기반 인덱스입니다.",
            "Orange: atoms matched by current rules. Atom labels are zero-based indices.", locale)])
    picture = _fit_image(_structure(data), 345, 177)
    story += [_table([[picture, text.p(identity, "body")]], [360, _WIDTH - 360], text, headers=False), Spacer(1, 10)]
    rule_value = str(view.get("matched_rules")) if type(view.get("matched_rules")) is int else _l("보류", "Withheld", locale)
    story += [_cards([
        (_l("구조 경고 · 일치 규칙", "Structural alert · matched rules", locale), rule_value,
         _l("실제 규칙 수 / 독성 강도 아님", "Actual rule count / not toxicity severity", locale), _ORANGE),
        (_l("통계 QSAR", "Statistical QSAR", locale), _model_state(model, locale),
         _l("실험 결과와 구분", "Separate from experimental evidence", locale), _TEAL),
        (_l("ICH M7 · 조건부 후보 / 최종", "ICH M7 · candidate / final", locale),
         _candidate(review, locale) + " / " + _l("미결정", "Unassigned", locale),
         _review_state(data, locale), _MUTED)], text, height=93), Spacer(1, 9),
        text.p(_l("경고 비일치·모델 미실행·적용영역 밖·근거 미검토는 음성 또는 안전 판정이 아닙니다. 보고서 생성은 모델을 새로 실행하지 않습니다.",
            "Unmatched patterns, models not performed, outside-domain outputs and unreviewed evidence are not negative or safety findings. Export does not run a model.", locale), "small")]
    story += _rule_section(data, text, locale)
    story += _model_section(data, text, locale)
    story += _ich_section(data, text, locale)
    story += _evidence_section(data, text, locale)
    story += _trace_section(data, text, locale, snapshot)
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=_MARGIN, rightMargin=_MARGIN,
        topMargin=37, bottomMargin=34, title=title, author="ToxiGuard / Young Lee",
        subject="Source-bound compound review; no final class or adopted AI", pageCompression=1)
    def decorate(canv, document):
        canv.saveState(); canv.setStrokeColor(_LINE); canv.line(_MARGIN, _PH - 24, _PW - _MARGIN, _PH - 24)
        canv.setFont(font_name, 7); canv.setFillColor(_TEAL); canv.drawString(_MARGIN, _PH - 17, "TOXISCOPE / COMPOUND EVIDENCE")
        canv.drawString(_MARGIN, 17, text.plain(str(metadata.get("snapshot_fingerprint", ""))[:16] + " | " + SCHEMA))
        canv.drawRightString(_PW - _MARGIN, 17, text.plain(_l("검토 기록", "Review record", locale)) + " | " + str(document.page)); canv.restoreState()
    def stable_canvas(*args, **kwargs):
        kwargs["invariant"] = 1
        return canvas.Canvas(*args, **kwargs)
    try:
        with _PDF_LOCK:
            if validate_compound_report_snapshot(snapshot) != data:
                raise CompoundPdfExportError("Source or review changed while preparing report graphics")
            doc.build(story, onFirstPage=decorate, onLaterPages=decorate, canvasmaker=stable_canvas)
        if validate_compound_report_snapshot(snapshot) != data:
            raise CompoundPdfExportError("Source or review changed during report pagination")
    except CompoundPdfExportError: raise
    except Exception as exc:
        raise CompoundPdfExportError("The current compound report could not be rendered") from exc
    return output.getvalue()


def _rule_section(data, text, locale):
    view = data["dashboard"]
    inventory = data["assessment"].get("screening_inventory", {})
    return [PageBreak(), text.p(_l("01 / 구조 경고 패턴 지도", "01 / Structural-alert pattern map", locale), "heading"),
        text.p(_l("전체 실행 규칙: ", "Full executed-rule inventory: ", locale) + str(inventory.get("executed_rule_count", "-"))
            + _l(" · 표시한 경고 규칙: ", " · Displayed alert rules: ", locale) + str(view.get("total_rules", "-"))
            + _l(" · 패턴 발생 수: ", " · Pattern occurrences: ", locale) + str(view.get("recorded_matches", "-")), "small"),
        _category_chart(view, text, locale), Spacer(1, 8), _rule_tiles(view, text, locale), Spacer(1, 6),
        text.p(_l("타일의 숫자는 규칙별 패턴 발생 수입니다. 겹칠 수 있으며 독립 화학 부위·시험 수·독성 강도·확률이 아닙니다. 전체 이름·규칙 ID·원자 위치·근거 URL은 부록에 있습니다.",
            "Tile numbers are per-rule pattern occurrences. Overlap is retained; these are not independent sites, studies, toxicity severity or probabilities. Full names, rule IDs, atom locations and source URLs follow in the appendix.", locale), "small")]


def _model_section(data, text, locale):
    model, view = data["model"], data["dashboard"]
    model_view = view.get("statistical_model", {})
    complete = model.get("run_status") == "completed"
    raw = model.get("reported_prediction") if complete else None
    signal = model.get("prediction") if model_view.get("prediction_displayed") is True else "undetermined"
    app = model.get("applicability", {})
    matched = view.get("matched_rules")
    rule_state = (_l("경고 규칙 일치", "Alert-rule match", locale) if matched > 0 else _l("표시 규칙 비일치", "Displayed rules not matched", locale)) if type(matched) is int else _l("규칙 표시 보류", "Rule display withheld", locale)
    story = [PageBreak(), text.p(_l("02 / QSAR 결과와 적용영역", "02 / QSAR outputs and applicability domain", locale), "heading"),
        _cards([(_l("전문가 규칙 · 패턴 선별", "Expert rules · pattern screen", locale),
            rule_state,
            _l("SMARTS 패턴 / 통계 모델과 구분", "SMARTS patterns / separate from statistical model", locale), _ORANGE),
            (_l("통계 모델 · 별도 방법", "Statistical model · separate method", locale), _model_state(model, locale),
             "VEGA " + str(model.get("model_id") or "-") + " / " + str(model.get("model_version") or "-"), _TEAL)], text, height=96), Spacer(1, 12),
        _cards([(_l("모델이 보고한 원문 분류", "Raw model-reported class", locale), str(raw or _l("미보고", "Not reported", locale)),
            _l("원문 보존 / 적용영역과 별도", "Original output / separate from domain support", locale), _MUTED),
            (_l("적용영역 확인 후 사용 가능한 신호", "Applicability-qualified usable signal", locale), _signal(signal, locale),
             _domain(app.get("status"), locale), _TEAL if signal != "undetermined" else _MUTED)], text, height=102), Spacer(1, 10),
        _adi_chart(model, text, locale),
        text.p(_l("저장 패킷 재검토는 입력 구조·모델 정책·보고 원문의 기술적 일관성 확인입니다. 실제 실행 이력이나 원 연구자료를 독립 인증한 것이 아닙니다. 적용영역 밖의 원문 음성값은 사용 가능한 음성 신호로 전환하지 않습니다.",
            "Saved-packet replay checks technical consistency of graph, model policy and reported raw output. It does not independently certify execution history or original studies. A raw negative outside the supported domain is not converted into a usable negative signal.", locale), "small"),
        text.p(_l("본 앱의 외부 예측 성능 검증과 전문가 규칙에 대한 독립 상보성은 미확립입니다. 규칙과 모델 결과를 합산하거나 최종 ICH M7 분류로 전환하지 않습니다.",
            "App-specific external predictive validation and independent complementarity to expert rules are not established. Rule and model outputs are not summed or converted into a final ICH M7 class.", locale), "small")]
    observation = model.get("reported_training_observation")
    if isinstance(observation, Mapping):
        story.append(text.p(_l("모델 부속 참고 데이터의 기록: ", "Bundled model reference-data observation: ", locale)
            + str(observation.get("reported_value", "")) + _l(". 원 연구자료를 검토하지 않았으며 고객 시료의 시험 결과가 아닙니다.",
                ". Original study not independently reviewed; this is not a customer-sample assay.", locale), "small"))
    return story


def _ich_section(data, text, locale):
    review = data["intake_review"]
    story = [PageBreak(), text.p(_l("03 / ICH M7 근거 경로", "03 / ICH M7 evidence paths", locale), "heading"),
        _cards([(_l("현재 근거 입력", "Current evidence inputs", locale), _review_state(data, locale),
            _l("연결됨은 사람의 검토 완료가 아님", "Binding does not establish completed human review", locale), _MUTED),
            (_l("조건부 검토 후보", "Conditional review candidate", locale), _candidate(review, locale),
             _l("입력된 기준에 따른 후보", "Candidate from entered criteria", locale), _TEAL),
            (_l("최종 분류 / 채택 AI", "Final class / adopted AI", locale), _l("미결정 / 미결정", "Unassigned / unassigned", locale),
             _l("자동 결정하지 않음", "No automatic final decision", locale), _MUTED)], text, height=88), Spacer(1, 10),
        _ich_grid(review, text, locale),
        text.p(_l("충족 점은 현재 입력으로 계산한 기준입니다. 독립 검증된 시험이나 최종 분류가 아닙니다. 구조 경고 하나만으로 Class 3을 확정하지 않으며, 모델 음성만으로 Class 5를 확정하지 않습니다.",
            "Filled dots represent criteria from current inputs, not independently verified studies or a final class. One alert does not establish Class 3; a model-negative result does not establish Class 5.", locale), "small")]
    return story


def _evidence_section(data, text, locale):
    review = data["intake_review"]
    classification = review.get("classification", {})
    request = review.get("request", {})
    story = [PageBreak(), text.p(_l("04 / 검토 근거와 사용자 확인 이력", "04 / Evidence and user-attestation provenance", locale), "heading"),
        text.p(_l("사용자 입력 결과와 적절성 확인은 진술 기록입니다. 원 연구자료, 시험 성적 또는 시료 동일성을 독립 검증한 것이 아닙니다.",
            "Entered results and adequacy confirmations are user attestations. Original studies, test reports and sample identity are not independently verified.", locale))]
    rows = [[_l("검토 항목", "Endpoint", locale), _l("입력 결과", "Entered result", locale),
        _l("적절성 확인 입력", "Adequacy attested", locale), _l("입력된 근거 출처", "Entered evidence source", locale)]]
    for row in classification.get("evidence", []):
        endpoint = _l("세균 변이원성", "Bacterial mutagenicity", locale) if row.get("endpoint") == "bacterial" else _l("발암성", "Carcinogenicity", locale)
        rows.append([endpoint, _code(row.get("result"), locale), _l("예", "Yes", locale) if row.get("qualified") is True else _l("아니오", "No", locale),
                     _safe_url(row.get("source_url")) or _l("미입력", "Not entered", locale)])
    if len(rows) > 1:
        story += [_table(rows, [_WIDTH * x for x in (.2, .18, .18, .44)], text), Spacer(1, 8)]
    else:
        story.append(text.p(_l("현재 입력에 연결된 시험 근거 표시는 보류되었습니다.", "Study evidence display is withheld for the current inputs.", locale)))
    story += [text.p(_l("검토자: ", "Reviewer: ", locale) + str(request.get("reviewer") or _l("미입력", "Not entered", locale))),
        text.p(_l("검토 메모: ", "Review notes: ", locale) + str(request.get("notes") or _l("미입력", "Not entered", locale))),
        text.p(_l("관련 물질 입력 구조: ", "Entered analogue structure: ", locale) + str(request.get("analogue_smiles") or _l("미입력", "Not entered", locale)), "small"),
        text.p(_l("관련 물질 근거 출처: ", "Entered analogue source: ", locale) + (_safe_url(request.get("analogue_source_url")) or _l("미입력", "Not entered", locale)), "small")]
    story += _attestation_details(review, text, locale)
    story += _reference_details(review, text, locale)
    return story


def _attestation_details(review, text, locale):
    request, classification = review.get("request", {}), review.get("classification", {})
    flags = {
        "human_review_confirmed": ("사용자 검토 확인", "User review confirmation"),
        "bacterial_study_adequacy_confirmed": ("세균 변이원성 자료 적절성", "Bacterial-study adequacy"),
        "carcinogenicity_study_adequacy_confirmed": ("발암성 자료 적절성", "Carcinogenicity-study adequacy"),
        "analogue_negative_adequacy_confirmed": ("관련 물질 음성 근거 적절성", "Analogue-negative evidence adequacy"),
        "same_alert_environment_confirmed": ("동일 경고 환경 확인", "Same alert environment confirmation"),
        "source_applicability_confirmed": ("출처 적용성 확인", "Source applicability confirmation"),
        "single_impurity_scope_confirmed": ("단일 불순물 범위 확인", "Single-impurity scope confirmation"),
    }
    rows = [[_l("사용자 확인 항목", "User attestation", locale), _l("입력값", "Entered value", locale)]]
    rows += [[_l(*label, locale), _l("예", "Yes", locale) if request.get(key) is True else _l("아니오 / 미입력", "No / not entered", locale)] for key, label in flags.items()]
    story = [_table(rows, [_WIDTH * .72, _WIDTH * .28], text, compact=True), PageBreak(),
        text.p(_l("ICH M7 경로별 충족·누락 세부 기준", "ICH M7 met/missing criteria by path", locale), "subheading")]
    rows = [[_l("경로", "Path", locale), _l("상태", "State", locale), _l("충족 입력", "Entered criteria met", locale), _l("누락 기준", "Missing criteria", locale)]]
    for row in classification.get("matrix", []):
        translate = lambda key: "\n".join(_code(v, locale, _CRITERIA) for v in row.get(key, [])) or _l("없음", "None", locale)
        rows.append(["Class " + str(row.get("class")) + "\n" + _localized(row.get("title"), locale), _code(row.get("status"), locale), translate("met"), translate("missing")])
    if len(rows) > 1: story.append(_table(rows, [_WIDTH * x for x in (.23, .18, .28, .31)], text))
    story += [Spacer(1, 8), text.p(_l("남은 검토 항목: ", "Remaining review gaps: ", locale)
        + "; ".join(_code(g, locale, _GAPS) for g in classification.get("gaps", [])), "small")]
    return story


def _reference_details(review, text, locale):
    story = []
    reference = review.get("intake", {}).get("reference")
    if isinstance(reference, Mapping):
        value = reference.get("ai_ng_day")
        story += [text.p(_l("별도 기관별 AI 참고자료", "Separate authority-specific AI reference", locale), "subheading"),
            text.p(str(reference.get("jurisdiction", "")) + " / " + (f"{value:g} ng/day" if _number(value) is not None else _l("보류", "Withheld", locale))
                + " / " + str(reference.get("source_date", ""))), text.p(_safe_url(reference.get("source_url")), "small"),
            text.p(_l("공표된 평생 AI 참고값입니다. 채택 AI·일반 TTC·최종 규격으로 자동 전환하지 않습니다. CPCA 범주는 ICH M7 class가 아닙니다.",
                "Published lifetime AI reference; not automatically an adopted AI, generic TTC or final specification. A CPCA category is not an ICH M7 class.", locale), "small")]
    else:
        story.append(text.p(_l("현재 구조·관할에 연결된 공식 AI 참고값 없음 또는 표시 보류. 일반 화합물에 니트로사민 AI나 일반 TTC를 자동 채택하지 않습니다.",
            "No current graph/authority AI reference is linked, or its display is withheld. Nitrosamine AI or generic TTC is not automatically adopted for a general compound.", locale), "small"))
    for url in review.get("source_urls", []):
        if _safe_url(url): story.append(text.p(_safe_url(url), "small"))
    return story


def _trace_section(data, text, locale, snapshot):
    assessment, model, metadata = data["assessment"], data["model"], data["metadata"]
    view = data["dashboard"]
    story = [PageBreak(), text.p(_l("05 / 규칙별 상세 근거", "05 / Detailed rule evidence", locale), "heading")]
    urls = list(dict.fromkeys(u for row in view.get("rows", []) for raw in row.get("source_urls", []) if (u := _safe_url(raw))))
    source_ids = {url: "S" + str(i + 1) for i, url in enumerate(urls)}
    rows = [[_l("규칙 / 식별자", "Rule / identifier", locale), _l("실행 / 발생 수", "Execution / occurrences", locale), _l("일치 원자 인덱스", "Matched atom indices", locale), _l("근거 ID", "Source IDs", locale)]]
    for row in view.get("rows", []):
        count = row.get("match_count")
        atoms = row.get("matched_atoms")
        atoms = "; ".join(", ".join(str(a) for a in match) for match in atoms) if isinstance(atoms, list) else "-"
        state = _l("완료", "Completed", locale) if row.get("execution_status") == "completed" else _l("보류", "Withheld", locale)
        rows.append([row.get("label", "") + "\n" + row.get("rule_id", ""), state + " / " + (str(count) if type(count) is int else "-"), atoms or "-",
                     ", ".join(source_ids[u] for raw in row.get("source_urls", []) if (u := _safe_url(raw)) in source_ids) or "-"])
    if len(rows) > 1: story.append(_table(rows, [_WIDTH * x for x in (.39, .15, .31, .15)], text, compact=True))
    for row in view.get("matched_rows", []):
        story += [Spacer(1, 6), text.p(str(row.get("label", "")), "subheading")]
        for key, label in (("scope", ("범위: ", "Scope: ")), ("exclusions", ("제외 조건: ", "Exclusions: ")), ("limitations", ("제한: ", "Limitations: "))):
            if row.get(key): story.append(text.p(_l(*label, locale) + str(row[key]), "small"))
    story += [Spacer(1, 8), text.p(_l("규칙 근거 출처", "Rule source references", locale), "subheading")]
    for url in urls: story.append(text.p(source_ids[url] + " / " + url, "small"))
    story += [PageBreak(), text.p(_l("06 / 입력·모델·출처 추적 정보", "06 / Input, model and source traceability", locale), "heading")]
    structure, binding = assessment.get("structure_audit", {}), metadata.get("input_binding", {})
    trace = [[_l("항목", "Item", locale), _l("현재 기록", "Current record", locale)],
        [_l("화합물명", "Compound name", locale), metadata.get("compound_name", "")],
        [_l("프로젝트 ID", "Project ID", locale), metadata.get("project_id") or _l("미입력", "Not entered", locale)],
        [_l("언어", "Language", locale), locale],
        [_l("원본 입력 구조", "Original entered structure", locale), structure.get("input_smiles", "")],
        ["Canonical SMILES", assessment.get("canonical_smiles", "")],
        ["Graph SHA-256", structure.get("graph_fingerprint", "")],
        [_l("원본 입력 SHA-256", "Original input SHA-256", locale), binding.get("input_sha256") or structure.get("input_sha256", "")],
        [_l("입력 용량 mg/day", "Entered dose mg/day", locale), str(binding.get("daily_dose_mg")) if binding.get("daily_dose_mg") is not None else _l("미입력", "Not entered", locale)],
        [_l("검토 연결 상태", "Review binding state", locale), _review_state(data, locale)],
        [_l("저장 패킷 실행 상태", "Saved-packet execution state", locale), _model_state(model, locale)],
        [_l("모델 ID / 버전", "Model ID / version", locale), str(model.get("model_id", "")) + " / " + str(model.get("model_version", ""))],
        [_l("엔진 / 어댑터 버전", "Engine / adapter version", locale), str(model.get("engine_version", "")) + " / " + str(model.get("adapter_version", ""))],
        [_l("모델 평가 항목 원문", "Recorded model endpoint", locale), model.get("endpoint", "")],
        [_l("기록된 실행 완료 시각 UTC", "Recorded completion time UTC", locale), model.get("completed_at_utc") or _l("미기록", "Not recorded", locale)],
        [_l("모델 보고 원문 분류", "Raw model-reported class", locale), model.get("reported_prediction") if model.get("run_status") == "completed" else _l("미보고", "Not reported", locale)],
        [_l("현재 보고서 버전", "Report version", locale), VERSION],
        [_l("비교 스냅샷 SHA-256", "Review snapshot SHA-256", locale), metadata.get("snapshot_fingerprint") or getattr(snapshot, "fingerprint", "")],
        [_l("현재 패키지 SHA-256", "Current package SHA-256", locale), metadata.get("package_fingerprint", "")],
        [_l("출처 스냅샷 날짜", "Source snapshot date", locale), metadata.get("snapshot_date") or _l("미기록", "Not recorded", locale)],
        [_l("자료집 SHA-256", "Catalogue SHA-256", locale), metadata.get("catalogue_fingerprint") or _l("미기록", "Not recorded", locale)],
        [_l("출처 집합 SHA-256", "Source set SHA-256", locale), metadata.get("source_fingerprint") or _l("미기록", "Not recorded", locale)]]
    for key, value in metadata.get("policy_versions", {}).items():
        trace.append([_l("계산 정책 / ", "Policy / ", locale) + str(key), value])
    provenance = model.get("provenance", {})
    for key, label in (("jar_sha256", ("정책 엔진 JAR SHA-256", "Policy engine JAR SHA-256")),
                       ("download_sha256", ("정책 배포 아티팩트 SHA-256", "Policy distribution artifact SHA-256")),
                       ("model_license", ("모델 라이선스", "Model licence"))):
        if provenance.get(key): trace.append([_l(*label, locale), provenance[key]])
    story += [_table(trace, [_WIDTH * .31, _WIDTH * .69], text, compact=True), Spacer(1, 10)]
    source_urls = list(provenance.get("source_urls") or [])
    source_urls += [provenance.get(k) for k in ("qmrf_url", "download_url", "vendor_source_contact_url")]
    for url in dict.fromkeys(u for raw in source_urls if (u := _safe_url(raw))): story.append(text.p(url, "small"))
    story += _scope_notices(data, text, locale)
    return story


def _scope_notices(data, text, locale):
    story = [Spacer(1, 10), text.p(_l("보고서 범위와 해석", "Report scope and interpretation", locale), "heading")]
    notices = [
        ("입력 그래프와 저장 기록의 소프트웨어 검토 자료입니다. 실제 시료의 성분 동정·함량·불순물 검출·제품 적합성을 입증하지 않습니다.",
         "This is a software review record of an entered graph and saved records. It does not establish physical-sample identity, assay, impurity occurrence or product applicability."),
        ("규칙 건수·패턴 발생 수·막대 길이는 위험 순위나 독성 강도·확률이 아닙니다. 규칙 비일치·미실행·자료 없음·보류를 음성 결과로 치환하지 않습니다.",
         "Rule counts, pattern occurrences and bar lengths are not risk rankings, toxicity severity or probabilities. Unmatched, not performed, unavailable and withheld states are not converted into negative findings."),
        ("통계 모델의 ADI는 개발자의 적용영역 지수이며 독성·안전 확률이 아닙니다. 원문 분류와 적용영역을 반영한 사용 가능 신호를 분리합니다.",
         "Statistical-model ADI is the developer's applicability-domain index, not a toxicity or safety probability. Raw reported class and applicability-qualified usable signal remain separate."),
        ("지원 모델의 평가 항목은 Ames 세균 변이원성입니다. 모든 유전독성 기전·염색체 손상·발암성을 평가한 결론으로 확대하지 않습니다. QMRF 일부 절의 발암성 문구와 모델 평가 항목의 차이를 구분합니다.",
         "The supported model endpoint is Ames bacterial mutagenicity. Do not extend it to all genotoxic mechanisms, chromosome damage or carcinogenicity. Inconsistent carcinogenicity wording in part of the QMRF is distinct from the supported model endpoint."),
        ("저장된 모델 패킷은 현재 구조와 정책에 맞춰 재해석했으며 새 모델 실행·외부 전송·다운로드를 수행하지 않았습니다. 실행 시각이 미기록이면 그 사실을 보존합니다.",
         "The saved model packet was reinterpreted against the current graph and policies. No new execution, external transmission or download was performed. Missing completion time remains explicitly unrecorded."),
        ("입력된 시험 결과·적절성·검토자 확인은 사용자 진술입니다. 독립 검증된 연구·상보적 QSAR·최종 ICH M7 분류 또는 채택 AI로 변환하지 않습니다.",
         "Entered study results, adequacy and reviewer confirmations remain user attestations. They are not converted into independently verified studies, complementary QSAR, a final ICH M7 class or an adopted AI."),
        ("현재 출처와 정책 버전을 생성 전후 확인했습니다. 기관 공지의 최신성·적용성·원 시험자료의 적절성은 실제 판단에 앞서 별도 검토해야 합니다.",
         "Current local source and policy versions were rechecked before and after generation. Publication currency, applicability and original-study adequacy require separate review before decisions."),
        ("폰트 미지원 문자는 조용히 누락하지 않고 [U+코드]로 표시합니다. 분자량·분자식은 입력 구조에서 계산한 값이며 측정값이 아닙니다.",
         "Characters outside font coverage appear as [U+code], rather than disappearing. Formula and molecular weight are calculated from the graph, not measured sample data."),
    ]
    for ko, en in notices: story += [text.p(_l(ko, en, locale), "small"), Spacer(1, 4)]
    for notice in data.get("source_notices", []):
        if isinstance(notice, Mapping):
            value = notice.get(locale) or notice.get("en")
            if value: story.append(text.p(value, "small"))
    if text.replacements:
        story.append(text.p("Font replacement codes: " + ", ".join(f"U+{cp:04X}" for cp in sorted(text.replacements)), "small"))
    return story
