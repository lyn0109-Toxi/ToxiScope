"""Actual PNG decoding and source/focus replay; not biological validation."""
from copy import deepcopy
from dataclasses import replace
import hashlib
from io import BytesIO
import importlib
import json

from PIL import Image
import pytest

from core import ndsri_chart_export as export


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    from core import qsar_vega
    def forbidden(*args, **kwargs):
        pytest.fail("Exports must not use network, Java or external QSAR engines")
    monkeypatch.setattr(qsar_vega.requests.sessions.Session, "request", forbidden)
    monkeypatch.setattr(qsar_vega, "run_vega", forbidden)
    monkeypatch.setattr(qsar_vega, "ensure_runtime", forbidden)


def _view(query="diclofenac", locale="ko", **kwargs):
    from presentation.ndsri_comparison import build_ndsri_comparison_visuals
    return build_ndsri_comparison_visuals(query, locale=locale, **kwargs)


def _package():
    from core.intake_review import load_intake_catalogue, build_intake_classification_review
    from core.qsar import assess_mutagenicity
    row = next(r for r in load_intake_catalogue()["records"] if r["name"] == "N-nitroso-diclofenac" and r["jurisdiction"] == "FDA")
    assessment = assess_mutagenicity(row["smiles"], daily_dose_mg=10)
    request = {"jurisdiction": "FDA", "reviewer": "Synthetic software fixture", "notes": "Not an experimental conclusion",
        "human_review_confirmed": True, "bacterial_result": "positive", "bacterial_source_url": "https://example.org/synthetic-fixture",
        "bacterial_study_adequacy_confirmed": True, "carcinogenicity_result": "not_available",
        "carcinogenicity_source_url": "https://example.org/synthetic-carcinogenicity-fixture",
        "carcinogenicity_study_adequacy_confirmed": True}
    return {"assessment": assessment, "intake_classification_review": build_intake_classification_review(assessment, request)}


def test_real_37_graph_48_reference_snapshot_is_detached_deterministic_and_source_bound():
    snapshot = export.build_ndsri_export_snapshot()
    data = export.validate_ndsri_export_snapshot(snapshot)
    meta = data["metadata"]
    assert meta["total_reference_count"] == meta["displayed_count"] == 48
    assert meta["total_compound_count"] == meta["displayed_compound_count"] == 37
    assert len(data["comparison"]["records"]) == 48 and len(data["view"]["graph_order"]) == 37
    assert meta["focus_graph_count"] == len(data["graph_ids"]) == 8
    assert meta["truncated"] is False and meta["snapshot_fingerprint"] == snapshot.fingerprint
    assert set(meta["policy_versions"]) == {"comparison", "genotox_review", "screening_ruleset", "parser_policy", "intake_review", "export"}
    assert all(r["ich_m7"]["final_class"] is None and r["ich_m7"]["adopted_ai_ng_day"] is None for r in data["comparison"]["records"])
    meta["policy_versions"]["parser_policy"] = "forged"
    data["comparison"]["records"][0]["ai_ng_day"] = 999999
    assert snapshot == export.build_ndsri_export_snapshot()
    assert snapshot.metadata["policy_versions"]["parser_policy"] != "forged"


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_actual_png_signature_dimensions_metadata_and_same_three_panels(locale):
    view = _view(locale=locale)
    snapshot = export.build_ndsri_export_snapshot("diclofenac", locale=locale, graph_ids=view["graph_order"], expected_view=view)
    result = export.render_ndsri_comparison_png(snapshot)
    assert result["mime_type"] == "image/png" and result["filename"].endswith(".png")
    assert result["data"].startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(BytesIO(result["data"])) as image:
        image.load()
        assert image.size == (result["width"], result["height"])
        assert result["width"] >= 1500 and result["height"] >= 500
        metadata = json.loads(image.info["ToxiScope.NDSRI.Export"])
        assert metadata["locale"] == locale and metadata["snapshot_fingerprint"] == snapshot.fingerprint
        assert metadata["focus_graph_ids"] == view["graph_order"]
        assert metadata["font_family"] == "Noto Sans KR" and metadata["vegalite_version"].startswith("6.")
    assert result["metadata"]["png_fingerprint"] == hashlib.sha256(result["data"]).hexdigest()
    data = export.validate_ndsri_export_snapshot(snapshot)
    spec = export._chart_spec(data)
    assert len(spec["hconcat"]) == 3 and spec["config"]["font"] == "Noto Sans KR"
    assert "ng/day" in " ".join(spec["title"]["subtitle"])
    assert {r["jurisdiction"]: r["ai_ng_day"] for r in data["comparison"]["records"]} == {"EMA": 78000, "FDA": 1500}
    ich = spec["hconcat"][2]
    assert ich["encoding"]["x"]["sort"][-2:] == (["후보", "최종"] if locale == "ko" else ["Candidate", "Final"])
    assert export.render_ndsri_comparison_png(snapshot)["data"] == result["data"]


def test_focus_exactly_preserved_in_chart_order_not_expanded_to_all_results():
    view = _view(query="", locale="en")
    selected = list(reversed(view["graph_order"][4:8]))
    snapshot = export.build_ndsri_export_snapshot(locale="en", graph_ids=selected, expected_view=view)
    data = export.validate_ndsri_export_snapshot(snapshot)
    assert data["graph_ids"] == view["graph_order"][4:8]
    assert data["metadata"]["focus_reference_count"] == sum(r["graph_fingerprint"] in selected for r in data["comparison"]["records"])
    spec = export._chart_spec(data)
    assert {r["graph_id"] for rows in spec["datasets"].values() for r in rows} == set(selected)


@pytest.mark.parametrize("damage", ["ai", "candidate", "final", "alert", "truncated", "count", "source"])
def test_display_edits_cannot_supply_export_scientific_values(damage):
    view = _view()
    if damage == "ai": view["ai_points"][0]["ai_ng_day"] = 999999
    elif damage == "candidate": view["ich_cells"][0]["candidate"] = "Class 5"
    elif damage == "final": view["ich_cells"][0]["final"] = "Class 5"
    elif damage == "alert": view["compounds"][0]["matched_rule_count"] = 0
    elif damage == "truncated": view["truncated"] = True
    elif damage == "count": view["displayed_count"] += 1
    else: view["catalogue_fingerprint"] = "0" * 64
    with pytest.raises(export.NdsriExportError, match="displayed comparison changed"):
        export.build_ndsri_export_snapshot("diclofenac", expected_view=view)


@pytest.mark.parametrize("kind", ["empty", "unknown", "duplicate", "too_many", "wrong_type"])
def test_invalid_focus_is_never_silently_dropped_or_defaulted(kind):
    view = _view(query="")
    focus = {"empty": [], "unknown": ["0" * 64], "duplicate": [view["graph_order"][0]] * 2,
             "too_many": view["graph_order"][:13], "wrong_type": view["graph_order"][0]}[kind]
    with pytest.raises(export.NdsriExportError, match="Select one to twelve"):
        export.build_ndsri_export_snapshot(graph_ids=focus)


@pytest.mark.parametrize("field", ["comparison_json", "visual_json", "metadata_json", "request_json", "fingerprint", "package_json"])
def test_frozen_snapshot_is_not_a_trust_boundary_for_derived_or_request_values(field):
    snapshot = export.build_ndsri_export_snapshot("diclofenac")
    if field == "fingerprint": value = "0" * 64
    elif field == "package_json": value = '{"forged":"package"}'
    else:
        value = json.loads(getattr(snapshot, field))
        value["forged"] = True
        value = json.dumps(value)
    with pytest.raises(export.NdsriExportError):
        export.validate_ndsri_export_snapshot(replace(snapshot, **{field: value}))


def test_current_review_and_normalized_user_request_only_link_exact_graph_and_authority():
    package = _package()
    original = deepcopy(package)
    snapshot = export.build_ndsri_export_snapshot("diclofenac", current_package=package)
    data = export.validate_ndsri_export_snapshot(snapshot)
    rows = {r["jurisdiction"]: r for r in data["comparison"]["records"]}
    assert rows["FDA"]["ich_m7"]["candidate_class"] == 2 and rows["FDA"]["ich_m7"]["review_state"] == "current"
    assert rows["EMA"]["ich_m7"]["candidate_class"] is None and rows["EMA"]["ich_m7"]["review_state"] == "not_reviewed"
    assert data["review_request"]["reviewer"] == "Synthetic software fixture"
    assert data["review_request"]["input_binding"]["graph_fingerprint"] == rows["FDA"]["graph_fingerprint"]
    assert package == original
    package["intake_classification_review"]["catalogue_fingerprint"] = "0" * 64
    held = export.validate_ndsri_export_snapshot(export.build_ndsri_export_snapshot("diclofenac", current_package=package))
    assert held["review_request"] is None
    assert {r["jurisdiction"]: r["ich_m7"]["review_state"] for r in held["comparison"]["records"]} == {"EMA": "not_reviewed", "FDA": "withheld"}


def test_source_change_after_snapshot_or_after_renderer_blocks_bytes(monkeypatch):
    snapshot = export.build_ndsri_export_snapshot("diclofenac")
    intake = importlib.import_module("core.intake_review")
    original_loader = intake.load_intake_catalogue
    def changed():
        result = original_loader()
        result["fingerprint"] = "0" * 64
        return result
    monkeypatch.setattr(intake, "load_intake_catalogue", changed)
    with pytest.raises(export.NdsriExportError):
        export.render_ndsri_comparison_png(snapshot)
    monkeypatch.setattr(intake, "load_intake_catalogue", original_loader)
    original_renderer = export._render_png_cached
    def changes_after_render(*args):
        result = original_renderer(*args)
        monkeypatch.setattr(intake, "load_intake_catalogue", changed)
        return result
    monkeypatch.setattr(export, "_render_png_cached", changes_after_render)
    with pytest.raises(export.NdsriExportError, match="Source snapshot or scientific policy changed"):
        export.render_ndsri_comparison_png(snapshot)


@pytest.mark.parametrize("scale", [0, True, 1.5, 4, float("nan")])
def test_renderer_rejects_unbounded_scale(scale):
    with pytest.raises(export.NdsriExportError, match="PNG scale"):
        export.render_ndsri_comparison_png(None, scale=scale)


def test_missing_font_and_invalid_png_fail_explicitly(monkeypatch, tmp_path):
    snapshot = export.build_ndsri_export_snapshot("diclofenac")
    with pytest.raises(export.NdsriExportError, match="font is unavailable"):
        export.render_ndsri_comparison_png(snapshot, font_path=tmp_path / "missing.ttf")
    import vl_convert
    export._render_png_cached.cache_clear()
    monkeypatch.setattr(vl_convert, "vegalite_to_png", lambda *a, **kw: b"not png")
    with pytest.raises(export.NdsriExportError, match="bounded PNG"):
        export.render_ndsri_comparison_png(snapshot)
