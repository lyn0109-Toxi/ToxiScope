"""Raw PDF artefacts and bindings, not biological model validation."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import importlib
from io import BytesIO
import json
from pathlib import Path

import pytest
from pypdf import PdfReader
from PIL import Image


@pytest.fixture
def modules():
    # App bootstrap can replace module aliases during aggregate execution.
    return (importlib.import_module("core.ndsri_chart_export"),
            importlib.import_module("core.ndsri_pdf_export"))


def pdf_text(payload):
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(payload)).pages)


def attested_package():
    from core.intake_review import load_intake_catalogue, build_intake_classification_review
    from core.qsar import assess_mutagenicity
    row = next(r for r in load_intake_catalogue()["records"] if r["name"] == "N-nitroso-diclofenac" and r["jurisdiction"] == "FDA")
    assessment = assess_mutagenicity(row["canonical_smiles"], daily_dose_mg=10)
    request = {"jurisdiction": "FDA", "reviewer": '한글 검토자 <b>literal</b>',
        "notes": '<img src="https://example.org/must-not-fetch.png"> & text',
        "human_review_confirmed": True, "bacterial_result": "positive",
        "bacterial_source_url": "https://example.org/software-fixture-bacterial",
        "bacterial_study_adequacy_confirmed": True, "carcinogenicity_result": "not_available",
        "carcinogenicity_source_url": "https://example.org/software-fixture-carcinogenicity",
        "carcinogenicity_study_adequacy_confirmed": True}
    return {"assessment": assessment, "intake_classification_review": build_intake_classification_review(assessment, request)}


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_pdf_preserves_authority_ai_dates_rules_and_unassigned_decisions(modules, locale):
    chart, pdf = modules
    snapshot = chart.build_ndsri_export_snapshot("diclofenac", locale=locale)
    payload = pdf.render_ndsri_pdf(snapshot)
    reader = PdfReader(BytesIO(payload)); text = pdf_text(payload)
    assert payload.startswith(b"%PDF-") and len(reader.pages) >= 6
    assert "EMA / 78000 ng/day" in text and "FDA / 1500 ng/day" in text
    assert "2026-10-13" in text and "2026-09-24" in text
    assert "66505-80-4" in text and "C14H10Cl2N2O3" in text and "325.151 g/mol" in text
    assert "2, 1, 0" in text and "rule-cbe3f50fd04b9498" in text
    assert "https://www.fda.gov/media/170461/download" in text
    assert snapshot.metadata["catalogue_fingerprint"] in text
    for version in snapshot.metadata["policy_versions"].values(): assert version in text
    if locale == "ko":
        assert "NDSRI 비교 검토 보고서" in text and "근거 미검토" in text
        assert "최종 분류: 미결정" in text and "채택 AI: 미결정" in text
    else:
        assert "Final class: Unassigned" in text and "Adopted AI: Unassigned" in text
        assert "Evidence not reviewed" in text and "CPCA category is not an ICH M7 class" in text
    for i, page in enumerate(reader.pages, 1):
        assert float(page.mediabox.width) > float(page.mediabox.height)
        assert f"| {i}" in page.extract_text()


def test_pdf_embeds_exact_canonical_chart_pixels_and_hash(modules):
    chart, pdf = modules
    snapshot = chart.build_ndsri_export_snapshot("diclofenac")
    png = chart.render_ndsri_comparison_png(snapshot)["data"]
    payload = pdf.render_ndsri_pdf(snapshot, png)
    original = Image.open(BytesIO(png)).convert("RGB")
    images = [im.image.convert("RGB") for p in PdfReader(BytesIO(payload)).pages for im in p.images]
    assert sum(im.size == original.size and im.tobytes() == original.tobytes() for im in images) == 1
    assert sha256(png).hexdigest() in pdf_text(payload)


def test_user_attestations_literal_text_and_candidate_not_final(modules, monkeypatch):
    chart, pdf = modules
    saved = attested_package(); original = deepcopy(saved)
    import requests
    monkeypatch.setattr(requests.sessions.Session, "request", lambda *a, **k: pytest.fail("PDF must not fetch URLs"))
    snapshot = chart.build_ndsri_export_snapshot("diclofenac", current_package=saved, locale="en")
    text = pdf_text(pdf.render_ndsri_pdf(snapshot))
    assert '<b>literal</b>' in text and '<img src="https://example.org/must-not-fetch.png"> & text' in text
    assert "한글 검토자" in text and "Conditional candidate: Class 2" in text
    assert "Final class: Unassigned" in text and "Adopted AI: Unassigned" in text
    assert "user attestations" in text and "not independently verified" in text
    assert "https://example.org/software-fixture-bacterial" in text
    assert saved == original


def test_snapshot_immutable_and_pdf_reproducible(modules):
    chart, pdf = modules
    snapshot = chart.build_ndsri_export_snapshot("diclofenac", "FDA", locale="en")
    original = deepcopy(snapshot)
    assert pdf.render_ndsri_pdf(snapshot) == pdf.render_ndsri_pdf(snapshot)
    assert snapshot == original


@pytest.mark.parametrize("damage", ["visual", "comparison", "metadata", "fingerprint"])
def test_forged_snapshot_rejected(modules, damage):
    chart, pdf = modules
    snapshot = chart.build_ndsri_export_snapshot("diclofenac")
    if damage == "fingerprint": damaged = replace(snapshot, fingerprint="0" * 64)
    elif damage == "visual":
        value = json.loads(snapshot.visual_json); value["ai_points"][0]["ai_ng_day"] = 999999
        damaged = replace(snapshot, visual_json=json.dumps(value))
    elif damage == "comparison":
        value = json.loads(snapshot.comparison_json); value["records"][0]["ich_m7"]["final_class"] = 5
        damaged = replace(snapshot, comparison_json=json.dumps(value))
    else:
        value = json.loads(snapshot.metadata_json); value["focus_graph_count"] = 99
        damaged = replace(snapshot, metadata_json=json.dumps(value))
    with pytest.raises(pdf.NdsriPdfExportError, match="stale, invalid or unavailable"):
        pdf.render_ndsri_pdf(damaged)


@pytest.mark.parametrize("image", [b"not an image", b"\x89PNG\r\n\x1a\n", bytearray(b"wrong")])
def test_arbitrary_png_cannot_substitute_for_selected_chart(modules, image):
    chart, pdf = modules
    with pytest.raises(pdf.NdsriPdfExportError, match="supplied chart"):
        pdf.render_ndsri_pdf(chart.build_ndsri_export_snapshot("diclofenac"), image)


def test_other_valid_focus_chart_cannot_be_embedded(modules):
    chart, pdf = modules
    first = chart.build_ndsri_export_snapshot("diclofenac", "FDA")
    other = chart.build_ndsri_export_snapshot("diclofenac", "EMA")
    with pytest.raises(pdf.NdsriPdfExportError, match="supplied chart"):
        pdf.render_ndsri_pdf(first, chart.render_ndsri_comparison_png(other)["data"])


def test_only_selected_graph_and_authority_are_reported(modules):
    chart, pdf = modules
    snapshot = chart.build_ndsri_export_snapshot("diclofenac", "FDA", locale="en")
    text = pdf_text(pdf.render_ndsri_pdf(snapshot))
    assert "FDA / 1500 ng/day" in text and "EMA / 78000 ng/day" not in text
    assert "Source record ID" in text and "N-nitroso-nortriptyline" not in text
    assert "Selected graphs" in text and "All catalogue NDSRI graphs" in text


@pytest.mark.parametrize("value", [None, {}, {"status": "current"}])
def test_unsupported_snapshot_rejected(modules, value):
    _, pdf = modules
    with pytest.raises(pdf.NdsriPdfExportError): pdf.render_ndsri_pdf(value)


def test_missing_or_latin_only_font_explicitly_held(modules, tmp_path):
    _, pdf = modules
    with pytest.raises(pdf.NdsriPdfExportError, match="TrueType"):
        pdf._font(tmp_path / "missing.ttf")
    import reportlab
    latin_font = Path(reportlab.__file__).parent / "fonts/Vera.ttf"
    with pytest.raises(pdf.NdsriPdfExportError, match="Korean and Latin"):
        pdf._font(latin_font)


def test_missing_font_character_is_explicit_and_markup_escaped(modules):
    _, pdf = modules
    name, coverage = pdf._font(None); text = pdf._Text(name, coverage)
    assert text.plain("한글") == "한글"
    assert text.plain("\U0010ffff") == "[U+10FFFF]"
    assert "&lt;img" in text.p('<img src="https://example.org/no.png">').text
    assert text.plain("N\u2013N") == "N-N"


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///private/tmp/a", "http://example.org", "https://user:pass@example.org", "https://example.org\n/a", "https://[invalid"])
def test_unsafe_source_url_not_published_or_fetched(modules, url):
    _, pdf = modules
    assert pdf._safe_url(url) == ""


def test_structure_highlights_exactly_match_rule_atom_union(modules):
    chart, pdf = modules
    data = chart.validate_ndsri_export_snapshot(chart.build_ndsri_export_snapshot("diclofenac"))
    compound = deepcopy(data["view"]["compounds"][0]); row = data["comparison"]["records"][0]
    assert pdf._structure_png(compound, row).startswith(b"\x89PNG")
    compound["highlight_atoms"].append(20)
    with pytest.raises(pdf.NdsriPdfExportError, match="highlight atoms"):
        pdf._structure_png(compound, row)


def test_late_source_change_during_pagination_withholds_pdf(modules, monkeypatch):
    chart, pdf = modules
    snapshot = chart.build_ndsri_export_snapshot("diclofenac")
    original = pdf.SimpleDocTemplate.build
    def build_then_invalidate(*args, **kwargs):
        result = original(*args, **kwargs)
        monkeypatch.setattr(chart, "_source_is_current", lambda *_: (_ for _ in ()).throw(chart.NdsriExportError("source changed")))
        return result
    monkeypatch.setattr(pdf.SimpleDocTemplate, "build", build_then_invalidate)
    with pytest.raises(pdf.NdsriPdfExportError): pdf.render_ndsri_pdf(snapshot)
