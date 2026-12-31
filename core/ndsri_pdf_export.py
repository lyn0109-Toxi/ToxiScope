"""Print verified NDSRI comparisons without adopting intake limits or classes.

The shared export snapshot is freshly verified before and after pagination.
Its canonical PNG and source evidence are embedded without network/model work.
"""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from pathlib import Path
import re
from threading import RLock
from urllib.parse import urlsplit

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle

SCHEMA = "ndsri-comparison-pdf.v1"
VERSION = "ndsri-comparison-pdf.2026-12-31.v1"
DEFAULT_FONT_PATH = Path(__file__).resolve().parents[1] / "assets/fonts/NotoSansKR-Regular.ttf"
_FONT_LOCK = RLock()
_PW, _PH = landscape(A4)
_MARGIN = 35
_WIDTH = _PW - 2 * _MARGIN
_NAVY, _TEAL = colors.HexColor("#183849"), colors.HexColor("#377c86")
_PALE, _LINE = colors.HexColor("#edf4f6"), colors.HexColor("#d4e0e5")
_M7_URL = "https://www.fda.gov/media/170461/download"


class NdsriPdfExportError(ValueError):
    """A report cannot truthfully represent the current comparison."""


_CRITERIA = {
    "reviewer_attestation": ("검토자 확인", "Reviewer attestation"),
    "structural_alert": ("구조 경고 일치", "Structural-rule match"),
    "bacterial_positive": ("적절성 확인된 세균 변이원성 양성", "Qualified bacterial mutagenicity positive"),
    "bacterial_negative": ("적절성 확인된 세균 변이원성 음성", "Qualified bacterial mutagenicity negative"),
    "bacterial_data_absence_reviewed": ("세균 변이원성 자료 부재 검토", "Bacterial data absence reviewed"),
    "carcinogenicity_positive": ("적절성 확인된 발암성 양성", "Qualified carcinogenicity positive"),
    "carcinogenicity_data_absence_reviewed": ("발암성 자료 부재 검토", "Carcinogenicity data absence reviewed"),
    "analogue_bacterial_negative": ("관련 물질의 적절한 음성 근거", "Adequate negative analogue evidence"),
    "same_alert_environment": ("동일한 경고 환경 확인", "Same alert environment confirmed"),
}
_STATES = {
    "current": ("현재 입력과 기술적으로 연결됨", "Technically bound to current inputs"),
    "not_reviewed": ("근거 미검토", "Evidence not reviewed"),
    "withheld": ("검토 표시 보류", "Review display withheld"),
    "supported_review_path": ("조건부 기준 입력 충족", "Conditional criteria entered"),
    "evidence_missing": ("추가 근거 필요", "Additional evidence needed"),
    "blocked_scope": ("별도 전문가 범위 검토", "Specialist scope review"),
    "conflicting": ("상충 근거", "Conflicting evidence"),
    "positive": ("양성", "Positive"), "negative": ("음성", "Negative"),
    "not_available": ("자료 없음으로 입력됨", "Entered as data unavailable"),
    "equivocal": ("불명확", "Equivocal"),
}
_BASIS = {
    "compound_specific_bacterial_mutation": ("공표된 물질별 세균 변이원성 근거", "Published compound-specific bacterial mutation evidence"),
    "cpca": ("공표된 CPCA 범주", "Published CPCA category"),
    "published_cpca_category": ("공표된 CPCA 범주", "Published CPCA category"),
    "published_read_across": ("공표된 유사물질 비교", "Published read-across"),
    "published_compound_specific": ("공표된 물질별 근거", "Published compound-specific evidence"),
    "published_enhanced_ames_test": ("공표된 강화 Ames 시험", "Published enhanced Ames test"),
}
_GAPS = {
    "reviewer_attestation_missing": ("검토자 확인 누락", "Reviewer attestation missing"),
    "bacterial_evidence_not_qualified": ("세균 변이원성 근거의 적절성 미확인", "Bacterial evidence not qualified"),
    "carcinogenicity_evidence_not_qualified": ("발암성 근거의 적절성 미확인", "Carcinogenicity evidence not qualified"),
    "nitrosamine_specific_followup_needed": ("니트로사민별 후속 검토 필요", "Nitrosamine-specific follow-up needed"),
    "conflicting_or_equivocal_evidence": ("상충되거나 불명확한 근거", "Conflicting or equivocal evidence"),
    "individual_impurity_graph_unconfirmed": ("단일 불순물 구조 미확인", "Individual impurity graph unconfirmed"),
    "rule_snapshot_unconfirmed": ("규칙 스냅샷 미확인", "Rule snapshot unconfirmed"),
    "local_qsar_not_experimental_or_complementarity_evidence": ("로컬 QSAR은 실험·상보적 근거가 아님", "Local QSAR is not experimental/complementarity evidence"),
    "carcinogenicity_negative_specialist_path_not_automated": ("발암성 음성 근거의 전문가 경로는 자동화되지 않음", "Carcinogenicity-negative specialist path not automated"),
}


def _l(ko, en, locale):
    return en if locale == "en" else ko


def _code(value, locale, mapping=_STATES):
    return _l(*mapping[value], locale) if value in mapping else str(value or _l("미기록", "Not recorded", locale))


def _safe_url(value):
    if not isinstance(value, str) or len(value) > 2000 or re.search(r"[\x00-\x20]", value):
        return ""
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else ""
    except ValueError:
        return ""


def _font(font_path):
    path = Path(font_path) if font_path is not None else DEFAULT_FONT_PATH
    try:
        payload = path.read_bytes()
        identity = "NdsriNotoKR_" + sha256(payload).hexdigest()[:16]
        with _FONT_LOCK:
            if identity not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(identity, BytesIO(payload)))
            coverage = pdfmetrics.getFont(identity).face.charToGlyph
            if not all(ord(c) in coverage for c in "구조 경고 허용섭취량 검토 근거 한글 ABC123"):
                raise NdsriPdfExportError("The report font must cover Korean and Latin text")
        return identity, coverage
    except NdsriPdfExportError:
        raise
    except Exception as exc:
        raise NdsriPdfExportError("A valid embedded Korean TrueType report font is required") from exc


class _Text:
    def __init__(self, font_name, coverage):
        self.font_name, self.coverage, self.replacements = font_name, coverage, set()
        self.styles = {name: ParagraphStyle(name, fontName=font_name, fontSize=size,
            leading=leading, textColor=color, wordWrap="CJK", spaceAfter=4,
            splitLongWords=1, allowWidows=0, allowOrphans=0) for name, size, leading, color in [
                ("body", 8.2, 12, _NAVY), ("small", 7, 10, _NAVY),
                ("title", 20, 27, _NAVY), ("heading", 12, 18, _TEAL),
                ("subheading", 10, 15, _NAVY), ("white", 8, 12, colors.white)]}

    def plain(self, value):
        value = str(value if value is not None else "").replace("\r\n", "\n").replace("\r", "\n")
        value = re.sub("[\u2010-\u2015\u2212]", "-", value).replace("\u00a0", " ")
        output = []
        for char in value:
            cp = ord(char)
            if char in "\n\t": output.append("\n" if char == "\n" else " ")
            elif cp < 32 or cp == 127: output.append(" ")
            elif cp not in self.coverage:
                self.replacements.add(cp); output.append(f"[U+{cp:04X}]")
            else: output.append(char)
        return "".join(output)

    def p(self, value, style="body"):
        return Paragraph(escape(self.plain(value)).replace("\n", "<br/>"), self.styles[style])


def _table(rows, widths, text, *, headers=True):
    data = [[text.p(v, "white" if headers and i == 0 else "small") if not isinstance(v, (Paragraph, Image)) else v
        for v in row] for i, row in enumerate(rows)]
    table = LongTable(data, colWidths=widths, repeatRows=1 if headers else 0,
        hAlign="LEFT", splitByRow=1, splitInRow=1)
    commands = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LINEBELOW", (0, 0), (-1, -1), .4, _LINE)]
    if headers:
        commands += [("BACKGROUND", (0, 0), (-1, 0), _NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _PALE])]
    table.setStyle(TableStyle(commands))
    return table


def _fit_image(payload, max_width, max_height):
    from PIL import Image as PilImage
    with PilImage.open(BytesIO(payload)) as im:
        width, height = im.size
        if im.format != "PNG" or width <= 0 or height <= 0:
            raise NdsriPdfExportError("The verified comparison chart must be a PNG")
    factor = min(max_width / width, max_height / height)
    return Image(BytesIO(payload), width=width * factor, height=height * factor, hAlign="CENTER")


def _structure_png(compound, row):
    """Canonical parser atom order and exactly the audited match union."""
    from rdkit.Chem.Draw import rdMolDraw2D
    from .structure import canonical_molecule_from_smiles
    mol, graph = canonical_molecule_from_smiles(compound["canonical_smiles"])
    if mol is None or graph.get("status") != "passed" or graph.get("graph_fingerprint") != compound["graph_id"]:
        raise NdsriPdfExportError("The report structure is not the selected canonical graph")
    alert = row.get("alerts", {})
    atoms = sorted({atom for rule in alert.get("rules", []) if rule.get("match_count", 0) > 0
        for match in rule.get("matched_atoms", []) for atom in match}) if alert.get("status") == "completed" else []
    if atoms != compound.get("highlight_atoms", []) or any(type(i) is not int or not 0 <= i < mol.GetNumAtoms() for i in atoms):
        raise NdsriPdfExportError("The structure highlight atoms differ from the current rule audit")
    draw = rdMolDraw2D.MolDraw2DCairo(1100, 540)
    draw.drawOptions().addAtomIndices = True
    draw.drawOptions().baseFontSize = .6
    draw.drawOptions().padding = .1
    rdMolDraw2D.PrepareAndDrawMolecule(draw, mol, highlightAtoms=atoms,
        highlightAtomColors={i: (1.0, .73, .48) for i in atoms})
    draw.FinishDrawing()
    return draw.GetDrawingText()


def _review_request(data, row):
    raw = data.get("review_request")
    if row["ich_m7"].get("review_state") != "current" or not isinstance(raw, Mapping): return {}
    request = raw.get("request") if isinstance(raw.get("request"), Mapping) else raw
    binding = request.get("input_binding")
    if request.get("jurisdiction") != row["jurisdiction"] or not isinstance(binding, Mapping) or binding.get("graph_fingerprint") != row["graph_fingerprint"]: return {}
    return request


def _matrix(row, locale, text):
    review = row["ich_m7"]
    rows = [[_l("분류 경로", "Class path", locale), _l("표시 상태", "Display state", locale),
        _l("입력된 충족 기준", "Entered criteria met", locale), _l("부족한 기준", "Criteria missing", locale)]]
    for c in review.get("matrix", []):
        title = c.get("title", {})
        title = title.get(locale, "") if isinstance(title, Mapping) else str(title)
        state = c.get("status") if review.get("review_state") == "current" else review.get("review_state")
        names = lambda key: "\n".join(_code(k, locale, _CRITERIA) for k in c.get(key, [])) or _l("없음", "None", locale)
        rows.append([f"Class {c['class']}\n{title}", _code(state, locale), names("met"), names("missing")])
    return _table(rows, [_WIDTH * x for x in (.22, .18, .27, .33)], text) if len(rows) > 1 else text.p(_l(
        "근거 행렬이 보류되었습니다. 음성 판정이 아닙니다.", "The evidence matrix is withheld. This is not a negative finding.", locale))


def render_ndsri_pdf(snapshot, png_bytes=None, *, font_path=None):
    """Return the PDF for exactly the verified snapshot's selected graphs.

    Optional chart bytes must equal the freshly rendered source-bound PNG.
    Copied data, arbitrary images, stale source or policy bindings fail shut.
    """
    from .ndsri_chart_export import validate_ndsri_export_snapshot, render_ndsri_comparison_png
    try:
        data = validate_ndsri_export_snapshot(snapshot)
        chart = render_ndsri_comparison_png(snapshot, font_path=font_path)["data"]
        if png_bytes is not None and (not isinstance(png_bytes, bytes) or png_bytes != chart):
            raise NdsriPdfExportError("The supplied chart does not match the verified selected comparison")
        if validate_ndsri_export_snapshot(snapshot) != data:
            raise NdsriPdfExportError("The comparison changed while preparing the report")
    except NdsriPdfExportError: raise
    except Exception as exc:
        raise NdsriPdfExportError("The NDSRI export snapshot is stale, invalid or unavailable") from exc
    comparison, view = data["comparison"], data["view"]
    selected, locale = list(data["graph_ids"]), view.get("locale", "ko")
    refs = [r for r in comparison["records"] if r["graph_fingerprint"] in selected]
    compounds = {c["graph_id"]: c for c in view["compounds"]}
    if not selected or len(set(selected)) != len(selected) or any(fp not in compounds for fp in selected):
        raise NdsriPdfExportError("Select at least one current NDSRI graph for the report")
    font_name, coverage = _font(font_path)
    text = _Text(font_name, coverage)
    title = _l("NDSRI 비교 검토 보고서", "NDSRI comparison review report", locale)
    story = [text.p("ToxiScope / ToxiGuard", "subheading"), text.p(title, "title"),
        text.p(_l("구조 경고 · 기관별 허용섭취량 참고값 · ICH M7 조건부 근거 검토",
            "Structural alerts · authority-specific intake references · conditional ICH M7 evidence review", locale), "subheading"), Spacer(1, 12)]
    counts = [
        [_l("선택한 구조", "Selected graphs", locale), len(selected), _l("선택한 기관별 근거", "Selected authority records", locale), len(refs)],
        [_l("필터 내 표시 가능 구조", "Available filtered graphs", locale), view.get("displayed_compound_count"), _l("필터 일치 기관별 근거", "Matched authority records", locale), comparison.get("matched_count")],
        [_l("전체 NDSRI 구조", "All catalogue NDSRI graphs", locale), comparison.get("total_compound_count"), _l("전체 NDSRI 기관별 근거", "All catalogue authority records", locale), comparison.get("total_reference_count")],
    ]
    story += [_table(counts, [_WIDTH * x for x in (.33, .1, .43, .14)], text, headers=False), Spacer(1, 12)]
    query = comparison.get("query", {})
    bindings = [
        [_l("검색 / 기관 / 언어", "Query / authority / language", locale), f"{query.get('text', '') or '(all)'} / {query.get('jurisdiction', 'all')} / {locale}"],
        [_l("자료 스냅샷 날짜", "Source snapshot date", locale), comparison.get("snapshot_date", "")],
        [_l("자료 버전", "Catalogue version", locale), comparison.get("catalogue_version", "")],
        ["Catalogue SHA-256", comparison.get("catalogue_fingerprint", "")],
        ["Chart PNG SHA-256", sha256(chart).hexdigest()], ["Report version", VERSION],
    ]
    trace_keys = {"snapshot_fingerprint", "policy_versions", "current_review", "current_package_fingerprint", "truncated", "limit"}
    trace_labels = {
        "snapshot_fingerprint": ("비교 스냅샷 SHA-256", "Comparison snapshot SHA-256"),
        "current_review": ("현재 검토 연결 정보", "Current review binding"),
        "current_package_fingerprint": ("연결 프로젝트 SHA-256", "Linked project SHA-256"),
        "truncated": ("검색 결과 제한 여부", "Search result truncated"),
        "limit": ("기관별 레코드 표시 한도", "Authority record limit"),
    }
    policy_labels = {
        "comparison": ("비교 정책 버전", "Comparison policy version"),
        "export": ("내보내기 정책 버전", "Export policy version"),
        "genotox_review": ("유전독성 검토 정책", "Genotoxicity review policy"),
        "intake_review": ("허용섭취량·분류 검토 정책", "Intake/classification review policy"),
        "parser_policy": ("구조 해석 정책", "Structure parser policy"),
        "screening_ruleset": ("구조 경고 규칙 버전", "Structural-rule version"),
    }
    for key, value in sorted(data.get("metadata", {}).items()):
        if key not in trace_keys: continue
        if key == "policy_versions":
            for policy, version in sorted(value.items()): bindings.append([_code(policy, locale, policy_labels), version])
            continue
        if key == "current_review":
            state = value.get("status")
            if state == "current":
                value = _code("current", locale) + " / " + str(value.get("jurisdiction") or "-") + " / " + str(value.get("graph_fingerprint") or "-")
            elif state == "not_available": value = _l("현재 연결된 검토 없음", "No currently linked review", locale)
            elif state == "not_in_filtered_scope": value = _l("검색·기관 범위 내 연결된 검토 없음", "Linked review is outside the filtered scope", locale)
            else: value = _l("연결 검토 표시 보류", "Linked review display withheld", locale)
        elif key == "current_package_fingerprint" and value is None:
            value = _l("연결된 프로젝트 없음", "No linked project", locale)
        elif key == "truncated": value = _l("예", "Yes", locale) if value is True else _l("아니오", "No", locale)
        if isinstance(value, (Mapping, list, tuple)): value = json.dumps(value, ensure_ascii=False, sort_keys=True)
        bindings.append([_l(*trace_labels[key], locale), str(value)])
    trace_table = _table([[_l("추적 항목", "Traceability", locale), _l("현재 값", "Current value", locale)], *bindings], [_WIDTH * .28, _WIDTH * .72], text)
    trace_table.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [trace_table, Spacer(1, 10),
        text.p(_l("공표된 평생 허용섭취량(AI)은 기관별 참고값입니다. 제품에 채택한 AI와 최종 ICH M7 분류는 미결정입니다. 구조 경고 수는 독성·발암 강도·확률이 아닙니다. 근거 미검토와 패턴 비일치는 음성 판정이 아닙니다.",
            "Published lifetime acceptable-intake (AI) values are authority-specific references. Adopted project AI and final ICH M7 class are unassigned. Rule counts are not toxicity, potency or probabilities. Unreviewed evidence and unmatched patterns are not negative findings.", locale))]
    story += [PageBreak(), text.p(_l("선택한 NDSRI 비교 차트", "Selected NDSRI comparison chart", locale), "heading"),
        text.p(_l("현재 선택 구조·검색·기관·언어에 결합된 동일한 PNG입니다. AI 축은 ng/day 단위의 로그 눈금입니다.",
            "This is the same PNG bound to the selected graphs, query, authority and language. The AI axis is logarithmic, in ng/day.", locale)),
        _fit_image(chart, _WIDTH, 408), Spacer(1, 4), text.p(_l(
            "FDA와 EMA 값은 대체하거나 평균하지 않습니다. CPCA 범주와 ICH M7 분류는 서로 다른 체계입니다.",
            "FDA and EMA values are not substituted or averaged. CPCA categories and ICH M7 classes are different systems.", locale), "small")]
    for number, fp in enumerate(selected, 1):
        compound = compounds[fp]
        group = [r for r in refs if r["graph_fingerprint"] == fp]
        row, alerts = group[0], group[0]["alerts"]
        story += [PageBreak(), text.p(f"{number:02d} / {compound['name']}", "heading")]
        identity = "\n".join([_l("관련 약물: ", "Drug parent: ", locale) + str(compound.get("api_parent", "")),
            "CAS: " + str(row.get("cas", "")), _l("분자식: ", "Molecular formula: ", locale) + str(row.get("molecular_formula", "")),
            _l("분자량: ", "Molecular weight: ", locale) + str(row.get("molecular_weight_g_mol", "")) + " g/mol",
            "Graph SHA-256: " + fp, "Canonical SMILES: " + compound["canonical_smiles"]])
        diagram = _fit_image(_structure_png(compound, row), 325, 164)
        story += [_table([[diagram, text.p(identity, "small")]], [340, _WIDTH - 340], text, headers=False),
            text.p(_l("주황색은 현재 규칙 일치 원자의 합집합입니다. 숫자는 표준 구조의 0 기반 원자 인덱스입니다. 분자량은 공식 구조의 RDKit 계산값이며 측정값이 아닙니다.",
                "Orange highlights are the union of current matched-rule atoms. Labels are zero-based canonical-graph atom indices. Molecular weight is calculated by RDKit from the official graph, not measured sample data.", locale), "small"),
            text.p(_l("구조 경고 근거", "Structural-alert evidence", locale), "subheading"),
            text.p(_l("실행 규칙 / 일치 규칙 / 패턴 발생 수: ", "Executed rules / matched rules / pattern occurrences: ", locale)
                + f"{alerts.get('executed_rule_count')} / {alerts.get('matched_rule_count')} / {alerts.get('matched_site_count')}"
                + _l(". 겹치는 패턴을 포함하며 독립적인 화학 부위 수가 아닙니다.", ". Overlaps are retained; these are not independent chemical-site counts.", locale), "small")]
        rules = [[_l("규칙", "Rule", locale), _l("발생 수", "Occurrences", locale), _l("원자 인덱스", "Atom indices", locale), _l("근거 URL", "Evidence URLs", locale)]]
        for rule in alerts.get("rules", []):
            if rule.get("match_count", 0) <= 0: continue
            label = rule.get("label", {}); label = label.get(locale) if isinstance(label, Mapping) else None
            rules.append([f"{label or rule['name']}\n{rule['id']}", rule["match_count"],
                "; ".join(", ".join(str(i) for i in m) for m in rule.get("matched_atoms", [])),
                "\n".join(u for raw in rule.get("source_urls", []) if (u := _safe_url(raw)))])
        story.append(_table(rules, [_WIDTH * x for x in (.29, .09, .18, .44)], text) if len(rules) > 1 else text.p(_l(
            "경고 표시가 보류되었거나 표시 규칙 일치가 없습니다. 음성 판정이 아닙니다.",
            "Alert display is withheld or no displayed rule matched. This is not a negative finding.", locale)))
        for ref in sorted(group, key=lambda r: (r["jurisdiction"], r["id"])):
            review = ref["ich_m7"]
            story += [PageBreak(), text.p(f"{number:02d} / {compound['name']} / {ref['jurisdiction']}", "heading"),
                text.p(_l("공표된 평생 허용섭취량 참고값", "Published lifetime acceptable-intake reference", locale), "subheading")]
            ai = f"{ref['ai_ng_day']:g} ng/day" if ref.get("ai_reference_status") == "published_reference" and ref.get("ai_ng_day") is not None else _l("보류", "Withheld", locale)
            ai_rows = [[_l("항목", "Item", locale), _l("기관별 원자료", "Authority-specific source", locale)],
                [_l("기관 / 공표 AI", "Authority / published AI", locale), ref["jurisdiction"] + " / " + ai],
                [_l("공표 근거", "Published basis", locale), _code(ref.get("basis"), locale, _BASIS)],
                [_l("공표 CPCA 범주", "Published CPCA category", locale), str(ref.get("potency_category")) if ref.get("potency_category") is not None else _l("미기록", "Not recorded", locale)],
                [_l("자료 날짜 / 문서 날짜 / 수집일", "Source date / document date / retrieved", locale), f"{ref.get('source_date', '')} / {ref.get('source_document_date', '') or '-'} / {ref.get('retrieved_on', '')}"],
                [_l("자료 위치", "Source location", locale), ref.get("source_section", "")],
                [_l("문서 식별자", "Document reference", locale), ref.get("source_document_reference") or "-"],
                [_l("기관 원문 URL", "Authority source URL", locale), _safe_url(ref.get("source_url"))],
                [_l("원문 레코드 ID", "Source record ID", locale), ref["id"]]]
            story += [_table(ai_rows, [_WIDTH * .28, _WIDTH * .72], text), text.p(_l(
                "CPCA 범주는 ICH M7 분류가 아닙니다. CPCA·유사물질 비교·기간 보정·복수 불순물 배분을 새로 계산하지 않습니다. 공표 AI는 제품별 채택값이나 시료 내 검출 근거가 아닙니다.",
                "A CPCA category is not an ICH M7 class. No new CPCA, read-across, duration adjustment or multi-impurity allocation is calculated. Published AI is not an adopted product limit or evidence of occurrence in a sample.", locale), "small"),
                PageBreak(), text.p(f"{number:02d} / {compound['name']} / {ref['jurisdiction']}", "heading"),
                text.p(_l("ICH M7 조건부 검토", "Conditional ICH M7 review", locale), "subheading")]
            candidate = "Class " + str(review["candidate_class"]) if review.get("candidate_class") else _l("미결정", "Unassigned", locale)
            story += [text.p(_l("연결 상태: ", "Binding state: ", locale) + _code(review.get("review_state"), locale)
                + _l(" | 조건부 후보: ", " | Conditional candidate: ", locale) + candidate
                + _l(" | 최종 분류: 미결정 | 채택 AI: 미결정", " | Final class: Unassigned | Adopted AI: Unassigned", locale)),
                text.p(_l("충족·부족 기준은 현재 입력으로 계산한 값입니다. 기본 미검토 행은 연구자료를 검토했다는 뜻이 아니며 경고 하나만으로 Class 3을 확정하지 않습니다.",
                    "Met/missing criteria reflect current inputs. Default unreviewed rows do not mean studies were reviewed, and one alert does not establish Class 3.", locale), "small"), _matrix(ref, locale, text), Spacer(1, 8),
                text.p(_l("입력 근거와 확인 이력", "Entered evidence and attestation provenance", locale), "subheading")]
            evidence = [[_l("평가 항목", "Endpoint", locale), _l("입력 결과", "Entered result", locale), _l("적절성 확인 입력", "Adequacy attested", locale), _l("사용자 입력 출처", "User-entered source", locale)]]
            for ev in review.get("evidence", []):
                endpoint = _l("세균 변이원성", "Bacterial mutagenicity", locale) if ev.get("endpoint") == "bacterial" else _l("발암성", "Carcinogenicity", locale)
                evidence.append([endpoint, _code(ev.get("result"), locale), _l("예", "Yes", locale) if ev.get("qualified") is True else _l("아니오", "No", locale), _safe_url(ev.get("source_url")) or _l("미입력", "Not entered", locale)])
            if len(evidence) > 1: story.append(_table(evidence, [_WIDTH * x for x in (.2, .2, .18, .42)], text))
            request = _review_request(data, ref)
            if request:
                story += [text.p(_l("검토자: ", "Reviewer: ", locale) + str(request.get("reviewer", ""))),
                    text.p(_l("검토 메모: ", "Review notes: ", locale) + str(request.get("notes", ""))),
                    text.p(_l("사용자 확인값: ", "User attestations: ", locale) + json.dumps({k: v for k, v in request.items() if k.endswith("_confirmed")}, ensure_ascii=False, sort_keys=True), "small"),
                    text.p(_l("입력 결합 정보: ", "Input binding: ", locale) + json.dumps(request.get("input_binding", {}), ensure_ascii=False, sort_keys=True), "small")]
                if request.get("analogue_smiles") or request.get("analogue_source_url"):
                    story += [text.p(_l("사용자 입력 관련 물질 구조: ", "User-entered analogue structure: ", locale) + str(request.get("analogue_smiles", "")), "small"),
                        text.p(_l("관련 물질 입력 출처: ", "User-entered analogue source: ", locale) + _safe_url(request.get("analogue_source_url")), "small")]
                if request.get("concentration_ppm") is not None:
                    story.append(text.p(_l("사용자 입력 농도 시나리오: ", "User-entered concentration scenario: ", locale) + str(request["concentration_ppm"]) + " ppm", "small"))
            story += [text.p(_l("입력 근거와 적절성 확인은 사용자 진술입니다. 원 연구자료·시험 성적·시료 동일성을 독립 검증한 것이 아닙니다. 현재 연결됨은 기술적 상태이며 사람이 근거 검토를 완료했다는 뜻이 아닙니다.",
                "Entered evidence and adequacy confirmations are user attestations. Original studies, test reports and sample identity are not independently verified. Current binding is a technical state, not completion of human evidence review.", locale), "small"),
                text.p(_l("남은 검토 항목: ", "Remaining review gaps: ", locale) + "; ".join(_code(g, locale, _GAPS) for g in review.get("gaps", [])), "small"), text.p("ICH M7(R2): " + _M7_URL, "small")]
    story += [PageBreak(), text.p(_l("보고서 범위와 해석", "Report scope and interpretation", locale), "heading")]
    notices = [
        ("선택한 공식 구조와 기관별 참고자료의 소프트웨어 검토 기록입니다. 실제 검출·농도·시료 동일성·제품 적합성을 입증하지 않습니다.", "This is a software review record of official graphs and authority references. It does not establish detection, concentration, sample identity or product applicability."),
        ("구조 경고 수와 패턴 발생 수는 위험 순위가 아닙니다. 패턴 비일치, 미검토, 자료 없음, 보류 상태는 서로 다릅니다.", "Rule counts and pattern occurrences are not risk ranks. Unmatched patterns, unreviewed evidence, unavailable data and withheld displays are distinct."),
        ("비교와 내보내기는 통계적 QSAR 모델을 새로 실행하지 않습니다. 기존 프로젝트 모델 결과도 실험적 근거나 최종 분류로 전환하지 않습니다.", "Comparison and export do not execute a statistical QSAR model. Existing project model results are not converted into experimental evidence or a final class."),
        ("니트로사민·고효력 우려군에 일반 TTC를 자동 적용하지 않습니다. Class 4·5 경로와 AI 채택은 별도 전문가 검토가 필요합니다.", "Generic TTC is not automatically applied to nitrosamines/cohort-of-concern structures. Class 4/5 paths and adopted AI require separate specialist review."),
        ("생성 시 로컬 원자료와 정책 버전을 다시 확인했습니다. 기관 자료는 이후 변경될 수 있어 실제 의사결정에는 최신 원문 확인이 필요합니다.", "Local source bytes and policy versions were rechecked at export. Publications can later change; decision use requires review of current original sources."),
        ("글꼴 미지원 문자는 [U+코드]로 명시합니다. 원자 인덱스는 원소 번호가 아닌 표준 그래프의 0 기반 번호입니다.", "Characters outside font coverage are explicitly shown as [U+code]. Atom indices are zero-based canonical-graph indices, not atomic numbers."),
    ]
    for ko, en in notices: story += [text.p(_l(ko, en, locale)), Spacer(1, 7)]
    if text.replacements: story.append(text.p("Font replacement codes: " + ", ".join(f"U+{cp:04X}" for cp in sorted(text.replacements)), "small"))
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=_MARGIN, rightMargin=_MARGIN,
        topMargin=38, bottomMargin=34, title=title, author="ToxiGuard / Young Lee",
        subject="Source-bound NDSRI comparison; no final class or adopted AI", pageCompression=1, allowSplitting=1)
    def page_decoration(canv, document):
        canv.saveState(); canv.setStrokeColor(_LINE)
        canv.line(_MARGIN, _PH - 25, _PW - _MARGIN, _PH - 25)
        canv.setFont(font_name, 7); canv.setFillColor(_TEAL)
        canv.drawString(_MARGIN, _PH - 18, "TOXISCOPE / NDSRI")
        canv.drawRightString(_PW - _MARGIN, 18, text.plain(_l("검토 기록", "Review record", locale)) + " | " + str(document.page))
        canv.drawString(_MARGIN, 18, comparison["catalogue_fingerprint"][:16] + " | " + SCHEMA)
        canv.restoreState()
    def invariant_canvas(*args, **kwargs):
        # BaseDocTemplate supplies invariant=None; override it explicitly.
        kwargs["invariant"] = 1
        return canvas.Canvas(*args, **kwargs)
    try:
        doc.build(story, onFirstPage=page_decoration, onLaterPages=page_decoration, canvasmaker=invariant_canvas)
        if validate_ndsri_export_snapshot(snapshot) != data: raise NdsriPdfExportError("The comparison source changed during PDF pagination")
    except NdsriPdfExportError: raise
    except Exception as exc: raise NdsriPdfExportError("The report could not be rendered with the current source and font") from exc
    return output.getvalue()
