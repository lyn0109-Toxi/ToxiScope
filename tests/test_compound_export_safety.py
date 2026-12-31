"""Independent general-compound PDF integrity checks, not toxicological validation.

Every model packet and reviewer assertion below is a synthetic software fixture.
No model is executed and no original study or predictive performance is validated.
"""
from copy import deepcopy
from dataclasses import replace
import importlib
from io import BytesIO
import hashlib
import json
import shutil

from pypdf import PdfReader
import pytest


NAME = "Synthetic general-compound PDF fixture"
PROJECT = "GENERAL-PDF-QA"


def _snapshot_module():
    # AppTest bootstrap may refresh namespaces after test collection.
    return importlib.import_module("core.compound_report_snapshot")


def _pdf_module():
    return importlib.import_module("core.compound_pdf_export")


def _package(smiles="CCO", *, dose=10):
    regulatory = importlib.import_module("core.regulatory")
    return regulatory.build_harnessed_evidence_package(NAME, smiles,
        daily_dose_mg=dose, project_id=PROJECT, analyst="Synthetic software reviewer")


def _model(smiles="CCO", *, reported="NON-Mutagenic", adi="0.95", observation="-"):
    vega = importlib.import_module("core.qsar_vega")
    model = vega.default_result(smiles)
    canonical = model["input_binding"]["canonical_smiles"]
    raw = {"model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION,
        "status_code": 1, "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": [reported, "4"], "experimental": observation, "error": "",
        "molecule_errors": [], "warnings": [], "adi": adi,
        "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Synthetic stored packet for software QA only; not a real execution or study"}
    return vega._interpret(raw, model)


def _with_model(package, **kwargs):
    return importlib.import_module("core.regulatory").attach_package_model_result(
        package, _model(package["assessment"]["canonical_smiles"], **kwargs))


def _request(**changes):
    result = {"jurisdiction": "FDA", "human_review_confirmed": True,
        "reviewer": "Synthetic software attestation", "bacterial_result": "positive",
        "bacterial_study_adequacy_confirmed": True,
        "bacterial_source_url": "https://example.org/synthetic-bacterial-fixture",
        "carcinogenicity_result": "not_available", "carcinogenicity_study_adequacy_confirmed": True,
        "carcinogenicity_source_url": "https://example.org/synthetic-absence-fixture",
        "notes": "Synthetic logic fixture only; no original toxicology study was reviewed"}
    result.update(changes)
    return result


def _bound(package):
    audit = package["assessment"]["structure_audit"]
    return {"project_id": PROJECT, "compound_name": NAME,
        "daily_dose_mg": package["assessment"]["ttc_info"]["daily_dose_mg"],
        "input_sha256": audit["input_sha256"], "graph_fingerprint": audit["graph_fingerprint"]}


def _snapshot(package=None, **kwargs):
    package = _package() if package is None else package
    values = {"compound_name": NAME, "project_id": PROJECT,
              "locale": "en", "expected_binding": _bound(package)}
    values.update(kwargs)
    return _snapshot_module().build_compound_report_snapshot(package, **values)


def _data(snapshot):
    return _snapshot_module().validate_compound_report_snapshot(snapshot)


def _pdf(snapshot):
    return _pdf_module().render_compound_pdf(snapshot)


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("General-compound export must not contact HTTP or prepare/execute a model")
    monkeypatch.setattr("requests.sessions.Session.request", forbidden)
    for key in ("ensure_runtime", "run_vega", "_execute_model"):
        monkeypatch.setattr("core.qsar_vega." + key, forbidden)


def test_benign_default_preserves_not_run_and_unassigned_evidence_without_mutation():
    package = _package(); original = deepcopy(package)
    snapshot = _snapshot(package); data = _data(snapshot)
    assert data["assessment"]["screening_inventory"]["executed_rule_count"] == 20
    assert not any(r["match_count"] for r in data["assessment"]["screening_inventory"]["rules"])
    assert data["model"]["run_status"] == "not_performed"
    assert data["model"]["prediction"] == "undetermined"
    assert data["model"]["reported_prediction"] is None
    classification = data["intake_review"]["classification"]
    assert classification["candidate_class"] is classification["final_class"] is None
    assert data["intake_review"]["intake"]["adopted_ai_ng_day"] is None
    assert data["model"]["independent_complementarity_established"] is False
    assert data["model"]["scientific_validation_status"] == "not_established_for_this_app"
    assert package == original
    json.dumps(data, allow_nan=False)


@pytest.mark.parametrize("smiles", ["Nc1ccccc1", "CN(C)N=O", "CCO"])
def test_highlight_atoms_come_from_actual_rule_matches_not_risk_categories(smiles):
    data = _data(_snapshot(_package(smiles)))
    rules = data["assessment"]["screening_inventory"]["rules"]
    actual = sorted({a for r in rules if r["match_count"] > 0 for match in r["matched_atoms"] for a in match})
    assert data["atom_audit"]["trusted_highlight_atoms"] == actual
    assert data["atom_audit"]["status"] == "passed"
    if smiles == "CN(C)N=O":
        assert data["assessment"]["nitrosamine_review"]["generic_ttc_withheld"] is True
        assert data["assessment"]["ttc_info"]["limit_ug_day"] is None


@pytest.mark.parametrize("reported,signal", [("Mutagenic", "positive"), ("NON-Mutagenic", "negative")])
def test_saved_model_raw_and_domain_qualified_signal_stay_distinct_from_assays(reported, signal):
    data = _data(_snapshot(_with_model(_package(), reported=reported, observation="Non-Mutagenic")))
    model = data["model"]
    assert model["run_status"] == "completed" and model["reported_prediction"] == reported
    assert model["prediction"] == signal and model["applicability"]["adi"] == 0.95
    assert model["reported_training_observation"]["original_study_reviewed"] is False
    assert model["reported_training_observation"]["is_customer_sample_observation"] is False
    assert model["overall_genotoxicity_conclusion"] == "undetermined"
    assert data["intake_review"]["classification"]["candidate_class"] is None
    assert data["intake_review"]["classification"]["final_class"] is None


@pytest.mark.parametrize("adi,status", [("0.89", "potentially_outside"), ("0.64", "outside"), (None, "not_available")])
def test_low_or_missing_domain_support_is_not_a_usable_negative(adi, status):
    data = _data(_snapshot(_with_model(_package(), adi=adi)))
    assert data["model"]["reported_prediction"] == "NON-Mutagenic"
    assert data["model"]["prediction"] == "undetermined"
    assert data["model"]["applicability"]["status"] == status
    assert "probability" in data["model"]["applicability"]["definition"].lower()


@pytest.mark.parametrize("state", ["not_performed", "unavailable", "failed", "unsupported_input"])
def test_execution_states_are_not_changed_to_negative_findings(state):
    package = _package(); model = package["assessment"]["statistical_model"]
    model.update(run_status=state, error_code="synthetic-state", message="Synthetic state fixture")
    data = _data(_snapshot(package))
    assert data["model"]["run_status"] == state
    assert data["model"]["prediction"] == "undetermined" and data["model"]["reported_prediction"] is None


def test_forged_wrapper_summary_is_replayed_from_raw_packet_instead_of_exported():
    package = _with_model(_package(), reported="Mutagenic")
    package["assessment"]["statistical_model"]["prediction"] = "negative"
    package["assessment"]["statistical_model"]["applicability"].update(adi=0, status="outside")
    package["assessment"]["class"] = "ICH M7 Class 5"
    package["assessment"]["qsar_summary"]["concordance"] = "Concordant negative; independently safe"
    data = _data(_snapshot(package))
    assert data["model"]["prediction"] == "positive" and data["model"]["applicability"]["adi"] == 0.95
    assert data["model"]["final_ich_m7_class"] is None
    assert "independently safe" not in json.dumps(data)


@pytest.mark.parametrize("key,value", [("compound_name", "Changed name"), ("project_id", "Changed project"),
    ("daily_dose_mg", 11), ("graph_fingerprint", "0" * 64), ("input_sha256", "f" * 64)])
def test_current_ui_binding_must_match_all_five_context_fields(key, value):
    package = _package(); expected = _bound(package); expected[key] = value
    with pytest.raises(ValueError):
        _snapshot(package, expected_binding=expected)


def test_user_attested_candidate_does_not_become_final_or_verified_study():
    package = importlib.import_module("core.regulatory").attach_package_intake_review(
        _package("Nc1ccccc1"), _request())
    data = _data(_snapshot(package))
    classification = data["intake_review"]["classification"]
    assert classification["candidate_class"] == 2 and classification["final_class"] is None
    assert all(e["provenance"] == "user_attested_not_independently_verified" for e in classification["evidence"])
    assert data["intake_review"]["request"]["notes"].startswith("Synthetic logic")


def test_saved_ich_derived_class_and_ai_cannot_override_replayed_request():
    package = importlib.import_module("core.regulatory").attach_package_intake_review(_package(),
        _request(bacterial_result="negative"))
    package["intake_classification_review"]["classification"].update(candidate_class=1, final_class=1)
    package["intake_classification_review"]["intake"]["adopted_ai_ng_day"] = 999999
    data = _data(_snapshot(package))
    assert data["intake_review"]["classification"]["candidate_class"] == 5
    assert data["intake_review"]["classification"]["final_class"] is None
    assert data["intake_review"]["intake"]["adopted_ai_ng_day"] is None


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_real_pdf_contains_structure_model_and_ich_evidence_in_selected_language(locale):
    package = _with_model(_package("Nc1ccccc1"), reported="NON-Mutagenic", adi="0.64")
    package = importlib.import_module("core.regulatory").attach_package_intake_review(package,
        _request(notes="한글 검토 메모 · Synthetic software fixture; no original study reviewed"))
    payload = _pdf(_snapshot(package, locale=locale))
    assert isinstance(payload, bytes) and payload.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(payload)); text = "\n".join(p.extract_text() or "" for p in reader.pages)
    assert len(reader.pages) >= 3
    for value in (NAME, PROJECT, "NON-Mutagenic", "0.64", "ICH M7", "한글 검토 메모",
                  "https://example.org/synthetic-bacterial-fixture"):
        assert value in text, value
    assert "999999" not in text
    assert any(page.images for page in reader.pages), "A real canonical-structure graphic is required"


def test_markup_in_reviewer_text_is_literal_and_does_not_load_remote_content():
    note = '<b>Synthetic & literal</b> <img src="https://example.org/no-fetch"> file:/synthetic-only'
    package = importlib.import_module("core.regulatory").attach_package_intake_review(_package(), _request(notes=note))
    text = "\n".join(p.extract_text() or "" for p in PdfReader(BytesIO(_pdf(_snapshot(package)))).pages)
    assert note in text


@pytest.mark.parametrize("field", ["request_json", "package_json", "data_json", "metadata_json"])
def test_frozen_snapshot_corruption_is_rejected_before_releasing_a_report(field):
    snapshot = _snapshot()
    forged = replace(snapshot, **{field: json.dumps({"synthetic": "forged", "final_class": 5})})
    for operation in (_data, _pdf):
        with pytest.raises(ValueError):
            operation(forged)


@pytest.mark.parametrize("damage", ["model_signal", "final_class", "atom_locations"])
def test_self_consistent_checksum_does_not_replace_fresh_semantic_replay(damage):
    snapshot = _snapshot(_with_model(_package("Nc1ccccc1"), reported="Mutagenic"))
    data, metadata = json.loads(snapshot.data_json), json.loads(snapshot.metadata_json)
    if damage == "model_signal":
        data["model"]["prediction"] = "negative"
        data["assessment"]["statistical_model"]["prediction"] = "negative"
    elif damage == "final_class":
        data["intake_review"]["classification"]["final_class"] = 5
    else:
        data["atom_audit"]["trusted_highlight_atoms"] = [999999]
    canonical = lambda value: json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    data_json = canonical(data); metadata.pop("snapshot_fingerprint")
    package_hash = hashlib.sha256(snapshot.package_json.encode()).hexdigest()
    fingerprint = hashlib.sha256(canonical([snapshot.schema, snapshot.version,
        snapshot.request_json, package_hash, data_json, metadata]).encode()).hexdigest()
    metadata["snapshot_fingerprint"] = fingerprint
    forged = replace(snapshot, data_json=data_json, metadata_json=canonical(metadata), fingerprint=fingerprint)
    for operation in (_data, _pdf):
        with pytest.raises(ValueError):
            operation(forged)


@pytest.mark.parametrize("damage", ["policy", "atom_indices", "executed_count", "raw_input", "expert_rules"])
def test_legacy_or_modified_structural_snapshot_requires_reassessment(damage):
    package = _package("Nc1ccccc1"); assessment = package["assessment"]
    if damage == "policy":
        assessment["screening_inventory"]["ruleset_version"] = "legacy"
    elif damage == "atom_indices":
        rule = next(r for r in assessment["screening_inventory"]["rules"] if r["match_count"])
        rule["matched_atoms"] = [[999999]]
    elif damage == "executed_count":
        assessment["screening_inventory"]["executed_rule_count"] = 0
    elif damage == "raw_input":
        assessment["structure_audit"]["input_smiles"] = "CCN"
    else:
        assessment["expert_alerts"] = []
    with pytest.raises(ValueError):
        _snapshot(package)


def test_authority_source_byte_change_invalidates_existing_snapshot(monkeypatch, tmp_path):
    snapshot = _snapshot()
    intake = importlib.import_module("core.intake_review")
    changed = tmp_path / "changed-intake-source.json"
    changed.write_bytes(intake.CATALOGUE_PATH.read_bytes() + b"\n")
    monkeypatch.setattr(intake, "CATALOGUE_PATH", changed)
    for operation in (_data, _pdf):
        with pytest.raises(ValueError):
            operation(snapshot)


def test_policy_change_invalidates_existing_snapshot(monkeypatch):
    snapshot = _snapshot()
    monkeypatch.setattr("core.qsar_vega.ENGINE_JAR_SHA256", "0" * 64)
    for operation in (_data, _pdf):
        with pytest.raises(ValueError):
            operation(snapshot)


def test_scientific_source_code_bytes_are_bound_even_when_display_values_are_unchanged(monkeypatch, tmp_path):
    module = _snapshot_module(); snapshot = _snapshot(); shifted = tmp_path / "source-copy"
    for relative in module._SOURCE_PATHS:
        destination = shifted / relative; destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(module._ROOT / relative, destination)
    changed = shifted / "core/structural_alerts.py"
    changed.write_bytes(changed.read_bytes() + b"\n# Synthetic byte-only source change for software QA\n")
    monkeypatch.setattr(module, "_ROOT", shifted)
    for operation in (_data, _pdf):
        with pytest.raises(ValueError):
            operation(snapshot)


def test_verified_values_are_detached_between_calls():
    snapshot = _snapshot(_package("Nc1ccccc1")); first = _data(snapshot)
    first["assessment"]["screening_inventory"]["rules"].clear()
    first["intake_review"]["classification"]["final_class"] = 5
    first["model"]["prediction"] = "negative"
    fresh = _data(snapshot)
    assert len(fresh["assessment"]["screening_inventory"]["rules"]) == 20
    assert fresh["intake_review"]["classification"]["final_class"] is None
    assert fresh["model"]["prediction"] == "undetermined"


@pytest.mark.parametrize("field", ["compound_name", "project_id"])
def test_coherently_renamed_context_cannot_relabel_a_full_saved_project(field):
    package = _package(); expected = _bound(package); expected[field] = "Changed saved context"
    options = {"expected_binding": expected, field: "Changed saved context"}
    with pytest.raises(ValueError):
        _snapshot(package, **options)


def test_missing_scientific_source_file_is_not_presented_as_a_verified_report(monkeypatch, tmp_path):
    module = _snapshot_module(); shifted = tmp_path / "incomplete-source-copy"
    for relative in module._SOURCE_PATHS:
        destination = shifted / relative; destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(module._ROOT / relative, destination)
    (shifted / "core/structural_alerts.py").unlink()
    monkeypatch.setattr(module, "_ROOT", shifted)
    with pytest.raises(ValueError):
        _snapshot()


def test_unavailable_intake_catalogue_preserves_structure_but_withholds_ich_review(monkeypatch, tmp_path):
    package = _package()
    monkeypatch.setattr("core.intake_review.CATALOGUE_PATH", tmp_path / "missing-intake-source.json")
    data = _data(_snapshot(package))
    assert data["assessment"]["screening_inventory"]["execution_status"] == "completed"
    assert data["intake_review"]["status"] == "withheld"
    assert data["intake_review"]["classification"]["candidate_class"] is None
    assert data["intake_review"]["classification"]["final_class"] is None
    assert data["metadata"]["source_binding"]["catalogue_status"] != "current"
    assert any("source" in notice["code"] and "unavailable" in notice["code"] for notice in data["source_notices"])


@pytest.mark.parametrize("damage", ["foreign_graph", "foreign_artifact", "missing_raw"])
def test_unbound_model_record_cannot_become_a_reported_prediction(damage):
    package = _with_model(_package(), reported="NON-Mutagenic")
    model = package["assessment"]["statistical_model"]
    if damage == "foreign_graph": model["input_binding"]["graph_fingerprint"] = "0" * 64
    elif damage == "foreign_artifact": model["provenance"]["jar_sha256"] = "f" * 64
    else: model.pop("reported_engine_output")
    data = _data(_snapshot(package))
    assert data["model"]["run_status"] == "failed"
    assert data["model"]["reported_prediction"] is None
    assert data["model"]["prediction"] == "undetermined"


def test_negative_model_does_not_cancel_structural_alert_or_restore_nitrosamine_ttc():
    data = _data(_snapshot(_with_model(_package("CN(C)N=O"), reported="NON-Mutagenic")))
    assert data["model"]["prediction"] == "negative"
    assert any(r["match_count"] for r in data["assessment"]["screening_inventory"]["rules"])
    assert data["assessment"]["nitrosamine_review"]["generic_ttc_withheld"] is True
    assert data["assessment"]["ttc_info"]["limit_ug_day"] is None
    assert data["dashboard"]["method_relation"] == "rule_match_with_model_negative"
    assert data["intake_review"]["classification"]["candidate_class"] is None
    assert data["intake_review"]["classification"]["final_class"] is None


def test_missing_statistical_record_is_disclosed_as_not_performed_not_negative():
    package = _package(); package["assessment"].pop("statistical_model")
    data = _data(_snapshot(package))
    assert data["model"]["run_status"] == "not_performed"
    assert data["model"]["prediction"] == "undetermined"
    assert any(n["code"] == "model_not_recorded" for n in data["source_notices"])


def test_original_input_hash_and_canonical_graph_identity_remain_separate():
    package = _package("OCC"); data = _data(_snapshot(package))
    audit = data["assessment"]["structure_audit"]
    assert audit["input_smiles"] == "OCC" and audit["canonical_smiles"] == "CCO"
    assert audit["input_sha256"] != audit["graph_fingerprint"]
    assert data["metadata"]["input_binding"]["input_sha256"] == audit["input_sha256"]
    assert data["metadata"]["input_binding"]["graph_fingerprint"] == audit["graph_fingerprint"]
