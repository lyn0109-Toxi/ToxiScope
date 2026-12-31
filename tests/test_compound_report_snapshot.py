"""Report integrity tests; synthetic packets/attestations are not study data."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import json
import pytest
from core import compound_report_snapshot as report
from core import qsar_vega as vega
from core.intake_review import build_intake_classification_review
from core.qsar import assess_mutagenicity


@pytest.fixture(autouse=True)
def no_network_model_or_java(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Report preparation must not contact a service or execute/download a model")
    monkeypatch.setattr(vega.requests.sessions.Session, "request", forbidden)
    for name in ("run_vega", "ensure_runtime", "_execute_model"):
        monkeypatch.setattr(vega, name, forbidden)


def package(smiles="Nc1ccccc1", dose=10):
    return {"assessment": assess_mutagenicity(smiles, daily_dose_mg=dose)}


def bound(p, **changes):
    a = p["assessment"]
    value = {"project_id": "QA-project", "compound_name": "QA compound",
             "daily_dose_mg": a["ttc_info"]["daily_dose_mg"],
             **{key: a["structure_audit"][key] for key in ("input_sha256", "graph_fingerprint")}}
    value.update(changes)
    return value


def build(p, **changes):
    args = {"compound_name": "QA compound", "project_id": "QA-project", "expected_binding": bound(p)}
    args.update(changes)
    return report.build_compound_report_snapshot(p, **args)


def simulated_packet(smiles="Nc1ccccc1", *, reported="NON-Mutagenic", adi="0.95"):
    model = vega.default_result(smiles)
    canonical = model["input_binding"]["canonical_smiles"]
    return vega._interpret({"model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION,
        "status_code": 1, "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": [reported, "4"], "experimental": "Synthetic bundled label; not a study",
        "error": "", "molecule_errors": [], "warnings": [], "adi": adi,
        "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Synthetic report-integrity fixture; no model executed"}, model)


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_default_report_is_detached_rule_screen_not_automatic_model_or_class(locale):
    p = package(); before = deepcopy(p)
    snapshot = build(p, locale=locale); data = report.validate_compound_report_snapshot(snapshot)
    assert p == before and data["metadata"]["locale"] == locale
    assert data["metadata"]["limited_rule_count"] == data["metadata"]["executed_rule_count"] == 20
    assert data["atom_audit"]["status"] == "passed" and data["atom_audit"]["trusted_highlight_atoms"]
    assert data["model"]["run_status"] == "not_performed" and data["model"]["prediction"] == "undetermined"
    assert not data["dashboard"]["statistical_model"]["prediction_displayed"]
    assert data["context"]["review_state"] == "default_unreviewed"
    review = data["intake_review"]
    assert review["classification"]["candidate_class"] is review["classification"]["final_class"] is None
    assert review["intake"]["reference"] is review["intake"]["adopted_ai_ng_day"] is None
    data["assessment"]["expert_alerts"].clear(); data["metadata"]["input_binding"].clear()
    assert p == before and report.validate_compound_report_snapshot(snapshot)["assessment"]["expert_alerts"]
    with pytest.raises(FrozenInstanceError): snapshot.fingerprint = "forged"


@pytest.mark.parametrize("smiles", ["CCO", "[Na+].[Cl-]", "[13CH4]", "CN(C)N=O"])
def test_supported_graph_features_preserved_without_parent_selection(smiles):
    p = package(smiles); data = report.validate_compound_report_snapshot(build(p))
    assert data["assessment"]["canonical_smiles"] == p["assessment"]["canonical_smiles"]
    assert data["atom_audit"]["graph_fingerprint"] == p["assessment"]["structure_audit"]["graph_fingerprint"]
    assert data["intake_review"]["classification"]["final_class"] is None
    if "." in smiles or "13" in smiles:
        assert all(row["status"] == "blocked_scope" for row in data["intake_review"]["classification"]["matrix"])


def test_true_no_rule_match_is_zero_but_not_model_negative():
    data = report.validate_compound_report_snapshot(build(package("CCO")))
    assert data["dashboard"]["matched_rules"] == 0 and data["atom_audit"]["trusted_highlight_atoms"] == []
    assert data["model"]["prediction"] == "undetermined"
    assert data["intake_review"]["classification"]["final_class"] is None


@pytest.mark.parametrize("field,value", [("compound_name", "different"), ("project_id", "other"),
    ("daily_dose_mg", 11), ("input_sha256", "0" * 64), ("graph_fingerprint", "0" * 64)])
def test_live_input_binding_rejects_any_drift(field, value):
    p = package()
    with pytest.raises(report.CompoundReportError): build(p, expected_binding=bound(p, **{field: value}))


@pytest.mark.parametrize("binding", [{}, {"extra": True}, None])
def test_expected_binding_contract_and_optional_cli_scope(binding):
    p = package()
    if binding is None:
        assert report.validate_compound_report_snapshot(build(p, expected_binding=None))["metadata"]["compound_name"] == "QA compound"
    else:
        with pytest.raises(report.CompoundReportError): build(p, expected_binding=binding)


@pytest.mark.parametrize("damage", ["raw_sha", "canonical", "parser", "rule_version", "rule_count", "rule_label", "rule_smarts", "rule_atoms", "alert_atoms"])
def test_saved_structure_must_match_current_sources_not_just_checksum(damage):
    p = package(); a = p["assessment"]; inventory = a["screening_inventory"]
    if damage == "raw_sha": a["structure_audit"]["input_sha256"] = "0" * 64
    elif damage == "canonical": a["canonical_smiles"] = "CCO"
    elif damage == "parser": a["structure_audit"]["parser_policy_version"] = "legacy"
    elif damage == "rule_version": inventory["ruleset_version"] = "legacy"
    elif damage == "rule_count": inventory["rule_count"] -= 1
    elif damage == "rule_label": inventory["rules"][0]["label"] = {"ko": "변조", "en": "Forged"}
    elif damage == "rule_smarts": inventory["rules"][0]["smarts"] = "[#6]"
    elif damage == "rule_atoms": next(r for r in inventory["rules"] if r["match_count"])["matched_atoms"] = [[999]]
    elif damage == "alert_atoms": a["expert_alerts"][0]["matched_atoms"] = [[999]]
    with pytest.raises(report.CompoundReportError): build(p)


def test_copied_class_summary_and_ttc_limit_do_not_supply_report_findings():
    p = package(); p["assessment"]["class"] = "Class 1"
    p["assessment"]["qsar_summary"] = {"expert_call": "safe", "statistical_call": "negative"}
    p["assessment"]["ttc_info"]["limit_ug_day"] = 999999
    d = report.validate_compound_report_snapshot(build(p))
    assert d["assessment"]["class"] != "Class 1"
    assert d["assessment"]["qsar_summary"]["expert_call"] != "safe"
    assert d["assessment"]["ttc_info"]["limit_ug_day"] != 999999


def test_model_wrapper_is_rebuilt_from_saved_raw_packet():
    p = package(); packet = simulated_packet(); packet.update(prediction="positive", reported_prediction="Mutagenic")
    p["assessment"]["statistical_model"] = packet
    d = report.validate_compound_report_snapshot(build(p))
    assert d["model"]["prediction"] == "negative" and d["model"]["reported_prediction"] == "NON-Mutagenic"
    assert d["model"]["graph_processing_verification"] is True
    assert d["model"]["reported_training_observation"]["is_customer_sample_observation"] is False
    assert d["model"]["independent_complementarity_established"] is False
    assert d["intake_review"]["classification"]["candidate_class"] is None


@pytest.mark.parametrize("adi", ["0.95", "0.8", "0.5", None])
def test_raw_negative_needs_supported_domain_before_interpretation(adi):
    p = package(); p["assessment"]["statistical_model"] = simulated_packet(adi=adi)
    d = report.validate_compound_report_snapshot(build(p))
    assert d["model"]["run_status"] == "completed"
    if adi == "0.95":
        assert d["model"]["prediction"] == "negative" and d["dashboard"]["statistical_model"]["prediction_displayed"]
    else:
        assert d["model"]["prediction"] == "undetermined"
        assert not d["dashboard"]["statistical_model"]["prediction_displayed"]
    assert d["intake_review"]["classification"]["final_class"] is None


@pytest.mark.parametrize("damage", ["graph", "jar", "version", "raw_missing"])
def test_unusable_model_record_withheld_without_erasing_rules(damage):
    p = package(); model = simulated_packet()
    if damage == "graph": model["input_binding"]["graph_fingerprint"] = "0" * 64
    elif damage == "jar": model["provenance"]["jar_sha256"] = "0" * 64
    elif damage == "version": model["adapter_version"] = "legacy"
    else: model.pop("reported_engine_output")
    p["assessment"]["statistical_model"] = model
    d = report.validate_compound_report_snapshot(build(p))
    assert d["model"]["run_status"] == "failed" and d["model"]["prediction"] == "undetermined"
    assert not d["dashboard"]["statistical_model"]["prediction_displayed"]
    assert d["atom_audit"]["trusted_highlight_atoms"]


def test_attested_candidate_uses_replayed_inputs_not_a_final_class():
    p = package("CCO")
    request = {"reviewer": "Synthetic software fixture", "human_review_confirmed": True,
        "bacterial_result": "negative", "bacterial_source_url": "https://example.org/synthetic-only",
        "bacterial_study_adequacy_confirmed": True}
    review = build_intake_classification_review(p["assessment"], request)
    review["classification"]["candidate_class"] = 1; review["classification"]["final_class"] = 1
    p["intake_classification_review"] = review
    d = report.validate_compound_report_snapshot(build(p))
    assert d["intake_review"]["classification"]["candidate_class"] == 5
    assert d["intake_review"]["classification"]["final_class"] is None
    assert d["intake_review"]["request"]["reviewer"] == request["reviewer"]


def test_stale_human_review_withheld_not_reset_to_asserted_negative():
    p = package(); p["intake_classification_review"] = build_intake_classification_review(p["assessment"])
    p["intake_classification_review"]["input_binding"]["daily_dose_mg"] = 11
    d = report.validate_compound_report_snapshot(build(p))
    assert d["context"]["review_state"] == "withheld"
    assert d["intake_review"]["status"] == "withheld" and not d["intake_review"]["classification"]["matrix"]


def test_data_tampering_and_later_source_changes_are_rejected(monkeypatch):
    snapshot = build(package()); changed = json.loads(snapshot.data_json)
    changed["intake_review"]["classification"]["final_class"] = 1
    with pytest.raises(report.CompoundReportError):
        report.validate_compound_report_snapshot(replace(snapshot, data_json=report._json(changed)))
    original = report._sources
    def changed_sources():
        value = original(); value["files"]["changed-source"] = "0" * 64
        return value
    monkeypatch.setattr(report, "_sources", changed_sources)
    with pytest.raises(report.CompoundReportError): report.validate_compound_report_snapshot(snapshot)


@pytest.mark.parametrize("invalid", [None, {}, {"assessment": {}}, {"assessment": {"status": "error"}}])
def test_missing_assessments_not_exported_as_negative(invalid):
    with pytest.raises(report.CompoundReportError): report.build_compound_report_snapshot(invalid)


@pytest.mark.parametrize("scope", ["package_harness", "worker_harness", "reference_name", "structure_review"])
def test_saved_package_scope_cannot_be_relabelled(scope):
    p = package()
    if scope == "package_harness": p["harness_manifest"] = {"project_id": "other"}
    elif scope == "worker_harness": p["worker_report"] = {"harness": {"project_id": "other"}}
    elif scope == "reference_name": p["pharmacopoeial_review"] = {"input": {"compound_name": "other"}}
    else: p["structure_review"] = {"context": {"project_id": "other"}}
    with pytest.raises(report.CompoundReportError): build(p)


def test_missing_required_policy_file_is_rejected(monkeypatch):
    p = package(); original = report._sources
    def missing_policy():
        data = original(); data["files"]["core/qsar.py"] = None; return data
    monkeypatch.setattr(report, "_sources", missing_policy)
    with pytest.raises(report.CompoundReportError): build(p)


def test_unavailable_intake_source_is_explicitly_withheld(monkeypatch):
    import core.intake_review as intake
    monkeypatch.setattr(intake, "load_intake_catalogue", lambda: {
        "status": "unavailable", "version": None, "snapshot_date": None,
        "fingerprint": None, "records": []})
    data = report.validate_compound_report_snapshot(build(package()))
    assert data["context"]["review_state"] == "withheld"
    assert data["intake_review"]["status"] == "withheld"
    assert data["intake_review"]["classification"]["matrix"] == []
    assert any(n["code"] == "intake_source_unavailable" for n in data["source_notices"])


def test_real_harnessed_package_retains_its_correct_project_and_name():
    from core.regulatory import build_harnessed_evidence_package
    p = build_harnessed_evidence_package("QA compound", "CCO", project_id="QA-project")
    data = report.validate_compound_report_snapshot(build(p))
    assert data["context"]["project_id"] == "QA-project"
    assert data["context"]["compound_name"] == "QA compound"


def test_blank_name_kept_in_binding_and_not_replaced_by_display_fallback():
    p = package(); snapshot = build(p, compound_name="", expected_binding=bound(p, compound_name=""))
    data = report.validate_compound_report_snapshot(snapshot)
    assert data["context"]["compound_name"] == data["metadata"]["compound_name"] == ""
