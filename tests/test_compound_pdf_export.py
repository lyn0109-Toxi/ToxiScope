"""Graphic report checks; synthetic packets are not model validation."""
from copy import deepcopy
from io import BytesIO
import pytest
from pypdf import PdfReader
from core.compound_pdf_export import CompoundPdfExportError, render_compound_pdf
from core.compound_report_snapshot import build_compound_report_snapshot
from core.intake_review import build_intake_classification_review
from core.qsar import assess_mutagenicity
from core import qsar_vega as vega


def model_fixture(smiles="CCO", adi="0.95", prediction="NON-Mutagenic", experimental="-"):
    result = vega.default_result(smiles)
    canonical = result["input_binding"]["canonical_smiles"]
    return vega._interpret({"model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION, "status_code": 1,
        "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": [prediction, "4"], "experimental": experimental, "error": "", "molecule_errors": [],
        "warnings": [], "adi": adi, "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Synthetic software fixture; no original study reviewed"}, result)


@pytest.fixture(autouse=True)
def no_network_or_model_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("PDF export must not execute/download a model or transmit a compound")
    monkeypatch.setattr(vega, "run_vega", forbidden)
    monkeypatch.setattr(vega, "ensure_runtime", forbidden)
    monkeypatch.setattr(vega.requests.sessions.Session, "request", forbidden)


def package(smiles="Nc1ccccc1", model=None, request=None):
    assessment = assess_mutagenicity(smiles, daily_dose_mg=10)
    if model is not None: assessment["statistical_model"] = model
    result = {"assessment": assessment}
    if request is not None: result["intake_classification_review"] = build_intake_classification_review(assessment, request)
    return result


def exported(p, locale="en", name="Synthetic software example"):
    snapshot = build_compound_report_snapshot(p, compound_name=name, locale=locale)
    payload = render_compound_pdf(snapshot)
    reader = PdfReader(BytesIO(payload))
    return payload, reader, "\n".join(page.extract_text() for page in reader.pages)


@pytest.mark.parametrize("locale", ["ko", "en"])
@pytest.mark.parametrize("smiles,formula", [("CCO", "C2H6O"), ("Nc1ccccc1", "C6H7N"), ("CN(C)N=O", "C2H6N2O")])
def test_pdf_has_structure_graphics_all_rule_ids_and_separate_final_state(locale, smiles, formula):
    p = package(smiles); original = deepcopy(p)
    payload, reader, text = exported(p, locale)
    assert payload.startswith(b"%PDF-") and len(payload) > 30000
    assert 6 <= len(reader.pages) <= 13
    assert formula in text and p == original
    assert all(row["rule_id"] in text for row in p["assessment"]["screening_inventory"]["rules"])
    assert any(page.images for page in reader.pages)
    assert sum(len(page.get_contents().get_data()) for page in reader.pages) > 12000
    assert ("모델 미실행" if locale == "ko" else "Model not performed") in text
    assert ("최종 분류 / 채택 AI" if locale == "ko" else "Final class / adopted AI") in text
    assert ("미결정 / 미결정" if locale == "ko" else "Unassigned / unassigned") in text
    assert ("미검토 / 기본 입력" if locale == "ko" else "Unreviewed / default inputs") in text


@pytest.mark.parametrize("adi,domain,signal", [("0.95", "Inside model domain", "negative"),
    ("0.89", "Potentially outside domain", "undetermined"), ("0.64", "Outside model domain", "undetermined"),
    (None, "Domain not available", "undetermined")])
def test_raw_class_does_not_become_usable_negative_outside_domain(adi, domain, signal):
    _, _, text = exported(package("CCO", model_fixture(adi=adi)))
    assert "Raw model-reported class" in text and "NON-Mutagenic" in text
    assert "Applicability-qualified usable signal" in text and "Model signal: " + signal in text
    if signal == "undetermined": assert "Model signal: negative" not in text
    assert domain in text and "not a toxicity or safety probability" in text
    for value in (vega.ENGINE_JAR_SHA256, vega.MODEL_VERSION, vega.ADAPTER_VERSION, vega.QMRF_URL):
        assert value in text


@pytest.mark.parametrize("state", ["failed", "unavailable", "unsupported_input", "not_performed"])
def test_failed_execution_does_not_reuse_phantom_prediction(state):
    p = package("CCO"); p["assessment"]["statistical_model"].update(run_status=state,
        prediction="negative", reported_prediction="PHANTOM-NEGATIVE", completed_at_utc=None)
    _, _, text = exported(p)
    assert "PHANTOM-NEGATIVE" not in text
    assert "Model signal: undetermined" in text and "Model signal: negative" not in text
    assert "Unavailable / not zero" in text


def test_user_candidate_notes_and_sources_are_preserved_without_a_final_class():
    request = {"reviewer": "Synthetic reviewer", "human_review_confirmed": True,
        "bacterial_result": "negative", "bacterial_source_url": "https://example.org/synthetic-only",
        "bacterial_study_adequacy_confirmed": True, "notes": "Software fixture only, not actual study evidence"}
    _, _, text = exported(package("CCO", request=request))
    assert "Conditional review candidate" in text and "Class 5" in text
    assert "Unassigned / unassigned" in text
    assert "Synthetic reviewer" in text and request["notes"] in text and request["bacterial_source_url"] in text
    assert "not independently verified" in text


def test_html_and_unsupported_unicode_are_literal_and_disclosed():
    request = {"notes": '<b>literal</b><img src="https://example.org/not-requested">'}
    _, _, text = exported(package(request=request), name='Report <b>name</b> 🧬')
    assert '<b>name</b>' in text and '<img src="https://example.org/not-requested">' in text
    assert '[U+1F9EC]' in text and 'Font replacement codes: U+1F9EC' in text


def test_report_bytes_are_reproducible_for_the_same_snapshot():
    snapshot = build_compound_report_snapshot(package(), compound_name="Same input", locale="en")
    assert render_compound_pdf(snapshot) == render_compound_pdf(snapshot)


@pytest.mark.parametrize("bad_font", ["missing", "invalid"])
def test_font_errors_withhold_report_instead_of_using_missing_korean_glyphs(tmp_path, bad_font):
    path = tmp_path / "font.ttf"
    if bad_font == "invalid": path.write_bytes(b"not a real TrueType font")
    with pytest.raises(CompoundPdfExportError):
        render_compound_pdf(build_compound_report_snapshot(package()), font_path=path)


def test_invalid_snapshot_never_becomes_a_report():
    with pytest.raises(CompoundPdfExportError): render_compound_pdf({"assessment": package()["assessment"]})


def test_late_source_change_during_pagination_withholds_all_bytes(monkeypatch):
    from core import compound_report_snapshot as current
    snapshot = build_compound_report_snapshot(package())
    original = current.validate_compound_report_snapshot
    calls = []
    def validate(value):
        calls.append(value)
        if len(calls) >= 3: raise ValueError("source changed while paginating")
        return original(value)
    monkeypatch.setattr(current, "validate_compound_report_snapshot", validate)
    with pytest.raises(CompoundPdfExportError): render_compound_pdf(snapshot)


def test_bundled_reference_observation_stays_separate_from_customer_assay():
    _, _, text = exported(package("CCO", model_fixture(experimental="Reference observation only")))
    assert "Reference observation only" in text and "not a customer-sample assay" in text
    assert "independent complementarity" in text
    assert "does not independently certify execution history" in text
