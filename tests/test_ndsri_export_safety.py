"""Artifact integrity, not biological or regulatory acceptance validation.

Synthetic attestations here do not represent reviewed original toxicology data.
"""
from copy import deepcopy
from dataclasses import replace
import importlib
from io import BytesIO
import hashlib
import json

from PIL import Image
from pypdf import PdfReader
import pytest


def _chart():
    # AppTest runtime_bootstrap can replace a module after test collection.
    return importlib.import_module("core.ndsri_chart_export")


def _pdf():
    return importlib.import_module("core.ndsri_pdf_export")


def _rows():
    return importlib.import_module("core.intake_review").load_intake_catalogue()["records"]


def _diclofenac(authority="EMA"):
    return next(r for r in _rows() if r["name"] == "N-nitroso-diclofenac"
                and r["jurisdiction"] == authority)


def _package(**overrides):
    assessment = importlib.import_module("core.qsar").assess_mutagenicity(
        _diclofenac()["smiles"], daily_dose_mg=10)
    request = {
        "jurisdiction": "EMA", "reviewer": "Synthetic export software fixture",
        "human_review_confirmed": True, "bacterial_result": "positive",
        "carcinogenicity_result": "positive",
        "bacterial_study_adequacy_confirmed": True,
        "carcinogenicity_study_adequacy_confirmed": True,
        "bacterial_source_url": "https://example.org/synthetic-bacterial-fixture",
        "carcinogenicity_source_url": "https://example.org/synthetic-carcinogenicity-fixture",
        "notes": "Synthetic logic attestation only; no original study was reviewed.",
    }
    request.update(overrides)
    review = importlib.import_module("core.intake_review").build_intake_classification_review(
        assessment, request)
    return {"assessment": assessment, "intake_classification_review": review}


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Export must not perform HTTP lookup or run/download a QSAR model")
    monkeypatch.setattr("requests.sessions.Session.request", forbidden)
    monkeypatch.setattr("core.qsar_vega.ensure_runtime", forbidden)
    monkeypatch.setattr("core.qsar_vega.run_vega", forbidden)


def _snapshot(**kwargs):
    return _chart().build_ndsri_export_snapshot("diclofenac", **kwargs)


def _data(snapshot):
    return _chart().validate_ndsri_export_snapshot(snapshot)


def _pdf_text(data):
    reader = PdfReader(BytesIO(data))
    return reader, "\n".join(page.extract_text() or "" for page in reader.pages)


def test_selected_graph_keeps_authority_values_and_unassigned_review():
    data = _data(_snapshot(locale="en"))
    rows = data["comparison"]["records"]
    assert len(data["graph_ids"]) == 1 and len(rows) == 2
    assert {r["id"] for r in rows} == {_diclofenac(a)["id"] for a in ("EMA", "FDA")}
    assert {r["jurisdiction"]: r["ai_ng_day"] for r in rows} == {"EMA": 78000.0, "FDA": 1500.0}
    assert all(r["ich_m7"]["review_state"] == "not_reviewed" for r in rows)
    assert all(r["ich_m7"]["candidate_class"] is r["ich_m7"]["final_class"] is None for r in rows)
    assert all(r["ich_m7"]["adopted_ai_ng_day"] is None for r in rows)
    assert all(r["statistical_model_status"] == "not_performed" for r in rows)
    assert all(r["generic_ttc_withheld"] is True for r in rows)


def test_export_replays_only_one_graph_one_authority_and_preserves_package():
    package = _package(); original = deepcopy(package)
    rows = {r["jurisdiction"]: r for r in _data(_snapshot(current_package=package))["comparison"]["records"]}
    assert rows["EMA"]["ich_m7"]["review_state"] == "current"
    assert rows["EMA"]["ich_m7"]["candidate_class"] == 1
    assert rows["EMA"]["ich_m7"]["has_user_attestation"] is True
    assert all(e["provenance"] == "user_attested_not_independently_verified"
               for e in rows["EMA"]["ich_m7"]["evidence"])
    assert rows["FDA"]["ich_m7"]["review_state"] == "not_reviewed"
    assert rows["FDA"]["ich_m7"]["candidate_class"] is None
    assert all(r["ich_m7"]["final_class"] is None for r in rows.values())
    assert package == original


def test_forged_derived_review_values_do_not_replace_fresh_reference_or_class():
    package = _package(); saved = package["intake_classification_review"]
    saved["classification"].update(candidate_class=5, final_class=5, matrix=[], gaps=[])
    saved["intake"]["reference"]["ai_ng_day"] = 999999
    saved["intake"].update(adopted_ai_ng_day=999999, ratio=0, exposure_ng_day=0)
    rows = _data(_snapshot(current_package=package))["comparison"]["records"]
    ema = next(r for r in rows if r["jurisdiction"] == "EMA")
    assert ema["ai_ng_day"] == 78000.0 and ema["ich_m7"]["candidate_class"] == 1
    assert ema["ich_m7"]["final_class"] is ema["ich_m7"]["adopted_ai_ng_day"] is None
    assert ema["ich_m7"]["matrix"]


def test_validation_returns_detached_rows_and_selection():
    snapshot = _snapshot(); first = _data(snapshot)
    first["comparison"]["records"][0]["ai_ng_day"] = 0
    first["comparison"]["records"][0]["ich_m7"]["final_class"] = 5
    first["graph_ids"].clear()
    fresh = _data(snapshot)
    assert len(fresh["graph_ids"]) == 1
    assert {r["ai_ng_day"] for r in fresh["comparison"]["records"]} == {78000.0, 1500.0}
    assert all(r["ich_m7"]["final_class"] is None for r in fresh["comparison"]["records"])


@pytest.mark.parametrize("damage", ["ai", "candidate", "final", "atoms", "fingerprint", "counts"])
def test_copied_screen_values_must_equal_fresh_source_view(damage):
    view = importlib.import_module("presentation.ndsri_comparison").build_ndsri_comparison_visuals(
        "diclofenac", locale="en")
    if damage == "ai": view["ai_points"][0]["ai_ng_day"] = 999999
    elif damage == "candidate": view["ich_cells"][0]["candidate"] = "Class 5"
    elif damage == "final": view["ich_cells"][0]["final"] = "Class 5"
    elif damage == "atoms": view["compounds"][0]["highlight_atoms"] = [999999]
    elif damage == "fingerprint": view["catalogue_fingerprint"] = "0" * 64
    else: view["displayed_count"] = 0
    with pytest.raises(ValueError):
        _snapshot(locale="en", expected_view=view)


@pytest.mark.parametrize("field", ["comparison_json", "visual_json", "metadata_json", "package_json"])
def test_frozen_snapshot_tampering_is_rejected_by_png_and_pdf(field):
    snapshot = _snapshot()
    forged = replace(snapshot, **{field: json.dumps({"synthetic": "forged", "ai_ng_day": 999999})})
    for renderer in (_chart().render_ndsri_comparison_png, _pdf().render_ndsri_pdf):
        with pytest.raises(ValueError):
            renderer(forged)


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_actual_png_decodes_and_pdf_embeds_same_selected_chart_pixels(locale):
    snapshot = _snapshot(locale=locale)
    png = _chart().render_ndsri_comparison_png(snapshot)
    assert png["mime_type"] == "image/png" and png["data"].startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(BytesIO(png["data"])) as image:
        image.load()
        assert image.format == "PNG" and image.width == png["width"] and image.height == png["height"]
        assert image.width > 500 and image.height > 100
        expected_pixels = image.convert("RGB")
        assert len(expected_pixels.getcolors(maxcolors=1000000) or []) > 10
    report = _pdf().render_ndsri_pdf(snapshot, png_bytes=png["data"])
    reader, text = _pdf_text(report)
    assert report.startswith(b"%PDF-") and len(reader.pages) >= 2
    images = [im.image.convert("RGB") for page in reader.pages for im in page.images]
    assert any(im.size == expected_pixels.size and im.tobytes() == expected_pixels.tobytes()
               for im in images), "PDF must embed the validated selected comparison chart"
    assert _diclofenac("EMA")["id"] in text and _diclofenac("FDA")["id"] in text


def test_korean_pdf_extracts_unicode_evidence_source_and_unreviewed_status():
    reader, text = _pdf_text(_pdf().render_ndsri_pdf(_snapshot(locale="ko")))
    assert len(reader.pages) >= 2
    for phrase in ("구조", "허용섭취량", "근거", "ICH M7", "EMA", "FDA", "78000", "1500"):
        assert phrase in text, phrase
    for authority in ("EMA", "FDA"):
        row = _diclofenac(authority)
        assert row["id"] in text and row["source_date"] in text
    assert "미검토" in text or "검토되지" in text
    assert "\ufffd" not in text


def test_pdf_refuses_unrelated_png_instead_of_embedding_it():
    snapshot = _snapshot()
    stream = BytesIO(); Image.new("RGB", (400, 300), "red").save(stream, format="PNG")
    with pytest.raises(ValueError):
        _pdf().render_ndsri_pdf(snapshot, png_bytes=stream.getvalue())


def test_user_markup_is_literal_pdf_text_without_external_fetch():
    reviewer = '<b>Synthetic reviewer & fixture</b>'
    notes = '<img src="https://example.org/do-not-fetch.png"/> <a href="file:///tmp/nope">note</a>'
    package = _package(reviewer=reviewer, notes=notes)
    reader, text = _pdf_text(_pdf().render_ndsri_pdf(_snapshot(current_package=package, locale="en")))
    assert reader.pages and reviewer in text
    assert '<img src="https://example.org/do-not-fetch.png"/>' in text
    assert "file:///tmp/nope" in text


@pytest.mark.parametrize("change", ["source_changed", "source_unavailable"])
def test_snapshot_stale_after_source_change_is_refused_at_every_export_entry(monkeypatch, change):
    snapshot = _snapshot()
    catalogue_module = importlib.import_module("core.ndsri_catalogue")
    source = deepcopy(catalogue_module.load_intake_catalogue())
    if change == "source_changed":
        source["fingerprint"] = "f" * 64
        for row in source["records"]:
            if row["id"] == _diclofenac()["id"]:
                row["ai_ng_day"] = 999999.0
    else:
        source.update(status="unavailable", records=[])
    monkeypatch.setattr(catalogue_module, "load_intake_catalogue", lambda: deepcopy(source))
    for exporter in (_chart().validate_ndsri_export_snapshot,
                     _chart().render_ndsri_comparison_png, _pdf().render_ndsri_pdf):
        with pytest.raises(ValueError):
            exporter(snapshot)


def test_snapshot_stale_after_rule_policy_change_cannot_be_relabelled_current(monkeypatch):
    snapshot = _snapshot()
    comparison = importlib.import_module("core.ndsri_comparison")
    monkeypatch.setattr(comparison, "SCREENING_RULESET_VERSION", "synthetic-new-policy")
    with pytest.raises(ValueError):
        _chart().validate_ndsri_export_snapshot(snapshot)


@pytest.mark.parametrize("selection", [[], ["unknown-synthetic-graph"], ["duplicate", "duplicate"]])
def test_invalid_focus_cannot_export_a_fallback_or_broader_chart(selection):
    if selection == ["duplicate", "duplicate"]:
        graph = _diclofenac()["graph_fingerprint"]
        selection = [graph, graph]
    with pytest.raises(ValueError):
        _snapshot(graph_ids=selection)


@pytest.mark.parametrize("damage", ["ai", "class", "rule_atoms"])
def test_recomputed_unsigned_checksum_does_not_authorize_forged_scientific_values(damage):
    snapshot = _snapshot()
    comparison = json.loads(snapshot.comparison_json)
    row = comparison["records"][0]
    if damage == "ai": row["ai_ng_day"] = 999999.0
    elif damage == "class": row["ich_m7"].update(candidate_class=5, final_class=5)
    else: row["alerts"]["rules"][0]["matched_atoms"] = [[999999]]
    encode = lambda value: json.dumps(value, ensure_ascii=False, allow_nan=False,
                                      sort_keys=True, separators=(",", ":"))
    comparison_json = encode(comparison)
    metadata = json.loads(snapshot.metadata_json)
    digest = hashlib.sha256(encode([snapshot.schema, snapshot.version, snapshot.request_json,
        comparison_json, snapshot.visual_json,
        hashlib.sha256(snapshot.package_json.encode()).hexdigest(), metadata["policy_versions"]]).encode()).hexdigest()
    metadata["snapshot_fingerprint"] = digest
    forged = replace(snapshot, comparison_json=comparison_json,
                     metadata_json=encode(metadata), fingerprint=digest)
    with pytest.raises(ValueError):
        _chart().validate_ndsri_export_snapshot(forged)


def test_selected_focus_metadata_and_pdf_exclude_unselected_reference_rows():
    view = importlib.import_module("presentation.ndsri_comparison").build_ndsri_comparison_visuals(locale="en")
    chosen = view["graph_order"][:2]
    snapshot = _chart().build_ndsri_export_snapshot(locale="en", graph_ids=list(reversed(chosen)), expected_view=view)
    data = _data(snapshot)
    assert data["graph_ids"] == chosen
    selected = [r for r in data["comparison"]["records"] if r["graph_fingerprint"] in chosen]
    metadata = data["metadata"]
    assert metadata["focus_graph_count"] == 2
    assert metadata["focus_reference_count"] == len(selected)
    assert set(metadata["selected_reference_ids"]) == {r["id"] for r in selected}
    assert metadata["total_compound_count"] == 37 and metadata["total_reference_count"] == 48
    _, text = _pdf_text(_pdf().render_ndsri_pdf(snapshot))
    compact = "".join(text.split())
    for row in data["comparison"]["records"]:
        assert (row["id"] in compact) is (row["graph_fingerprint"] in chosen), row["id"]
