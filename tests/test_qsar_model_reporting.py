"""Optional-model reports recheck engine packets; fixture checks are not model validation."""
from copy import deepcopy

import pytest

from core import qsar_vega as vega
from core.harness import build_worker_report, validate_assessment
from core.qsar import assess_mutagenicity, calculate_ttc_limit
from core.reporting import generate_regulatory_narrative


def model_fixture(smiles="CCO", *, adi="0.95", prediction="NON-Mutagenic", experimental="-"):
    result = vega.default_result(smiles)
    canonical = result["input_binding"]["canonical_smiles"]
    raw = {
        "model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION, "status_code": 1,
        "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": [prediction, "4"], "experimental": experimental, "error": "",
        "molecule_errors": [], "warnings": [], "adi": adi,
        "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Synthetic software-test packet; not a measured study",
    }
    return vega._interpret(raw, result)


@pytest.fixture(autouse=True)
def no_model_or_network_execution(monkeypatch):
    def prohibited(*args, **kwargs):
        pytest.fail("Report and harness checks must not run or download a model")
    monkeypatch.setattr(vega, "run_vega", prohibited)
    monkeypatch.setattr(vega, "ensure_runtime", prohibited)
    monkeypatch.setattr(vega.requests, "get", prohibited)


def test_default_report_discloses_available_optional_model_without_claiming_execution():
    result = assess_mutagenicity("CCO")
    original = deepcopy(result)
    text = generate_regulatory_narrative(result)
    assert "Statistical model: Not performed (optional local VEGA Ames read-across kNN model has not run)" in text
    assert "Raw model-reported class: Not reported" in text
    assert "Applicability-qualified model signal: undetermined" in text
    assert "no statistical model implemented" not in text
    assert "Classification: Not assigned (expert review required)" in text
    assert "Independent-model concordance: Not assessed" in text
    assert result == original


def test_completed_report_separates_raw_class_usable_signal_and_audit_provenance():
    result = assess_mutagenicity("CCO")
    result["statistical_model"] = model_fixture()
    original = deepcopy(result)
    text = generate_regulatory_narrative(result, "Software fixture")
    assert "Execution state: completed" in text
    assert "Raw model-reported class: NON-Mutagenic" in text
    assert "Applicability-qualified model signal: negative" in text
    assert "ADI: 0.95; this index is not a mutagenicity or safety probability" in text
    assert "Applicability domain: in_domain" in text
    assert "Engine-processed graph verification: Matched submitted graph" in text
    for value in (vega.MODEL_VERSION, vega.ENGINE_VERSION, vega.ADAPTER_VERSION,
                  vega.ENGINE_JAR_SHA256, vega.QMRF_URL,
                  result["structure_audit"]["graph_fingerprint"]):
        assert value in text
    assert "Final ICH M7 class: Not assigned" in text
    assert "App-specific external predictive validation: Not established" in text
    assert result == original


@pytest.mark.parametrize("adi,domain", [("0.89", "potentially_outside"), ("0.64", "outside"), (None, "not_available")])
def test_report_preserves_raw_class_but_withholds_unsupported_negative_model_signal(adi, domain):
    result = assess_mutagenicity("CCO")
    result["statistical_model"] = model_fixture(adi=adi)
    text = generate_regulatory_narrative(result)
    assert "Raw model-reported class: NON-Mutagenic" in text
    assert "Applicability-qualified model signal: undetermined" in text
    assert "Applicability domain: " + domain in text
    assert "Applicability-qualified model signal: negative" not in text


def test_report_replays_packet_instead_of_trusting_forged_summary_prediction_or_adi():
    result = assess_mutagenicity("CCO")
    model = model_fixture(adi="0.2")
    model["prediction"] = "positive"
    model["applicability"].update(adi=1, status="in_domain")
    result["statistical_model"] = model
    result["qsar_summary"]["statistical_call"] = "Concordant negative; validated safety"
    text = generate_regulatory_narrative(result)
    assert "ADI: 0.2;" in text
    assert "Applicability domain: outside" in text
    assert "Applicability-qualified model signal: undetermined" in text
    assert "validated safety" not in text and "Concordant negative" not in text


@pytest.mark.parametrize("mutation", ["foreign_graph", "foreign_version", "no_raw", "wrong_artifact"])
def test_unverified_stored_results_cannot_become_reported_predictions(mutation):
    result = assess_mutagenicity("CCO")
    model = model_fixture("CCN" if mutation == "foreign_graph" else "CCO")
    if mutation == "foreign_version":
        model["model_version"] = "foreign"
    elif mutation == "no_raw":
        model.pop("reported_engine_output")
    elif mutation == "wrong_artifact":
        model["provenance"]["jar_sha256"] = "0" * 64
    result["statistical_model"] = model
    text = generate_regulatory_narrative(result)
    assert "Execution state: failed" in text
    assert "Raw model-reported class: Not reported" in text
    assert "Applicability-qualified model signal: undetermined" in text
    assert "Raw model-reported class: NON-Mutagenic" not in text


@pytest.mark.parametrize("state", ["failed", "unavailable", "unsupported_input"])
def test_disclosed_execution_failures_stay_distinct_from_negative_findings(state):
    result = assess_mutagenicity("CCO")
    result["statistical_model"].update(run_status=state, message="Execution withheld", error_code="fixture_failure")
    text = generate_regulatory_narrative(result)
    assert "Execution state: " + state in text
    assert "Execution/audit code: fixture_failure" in text
    assert "Applicability-qualified model signal: undetermined" in text
    assert "Raw model-reported class: Not reported" in text


def test_model_reference_observation_does_not_become_assay_or_overall_conclusion():
    result = assess_mutagenicity("CCO")
    result["statistical_model"] = model_fixture(prediction="Mutagenic", experimental="Non-Mutagenic")
    text = generate_regulatory_narrative(result)
    assert "Raw model-reported class: Mutagenic" in text
    assert "Applicability-qualified model signal: positive" in text
    assert "Bundled reference-data observation (separate from model prediction): Non-Mutagenic" in text
    assert "original study not independently reviewed; not a customer-sample observation" in text
    assert "Classification: Not assigned" in text


@pytest.mark.parametrize("completed", [False, True])
def test_current_model_metadata_can_pass_software_traceability_but_not_scientific_gates(completed):
    result = assess_mutagenicity("CCO")
    if completed:
        result["statistical_model"] = model_fixture()
    gates = {gate["gate"]: gate for gate in validate_assessment(result)}
    assert gates["Screening Transparency"]["status"] == "pass"
    assert gates["Local QSAR Traceability"]["status"] == "pass"
    for name in ("QSAR Scientific Validation", "Independent Method Complementarity", "ICH M7 Classification", "Human Review"):
        assert gates[name]["status"] == "review"


@pytest.mark.parametrize("mutation", ["missing_time", "source_digest", "foreign_binding", "missing_model"])
def test_incomplete_or_foreign_execution_metadata_requires_workflow_review(mutation):
    result = assess_mutagenicity("CCO")
    result["statistical_model"] = model_fixture()
    if mutation == "missing_time":
        result["statistical_model"].pop("completed_at_utc")
    elif mutation == "source_digest":
        result["statistical_model"]["provenance"]["download_sha256"] = "foreign"
    elif mutation == "foreign_binding":
        result["statistical_model"] = model_fixture("CCN")
    else:
        result.pop("statistical_model")
    gates = {gate["gate"]: gate for gate in validate_assessment(result)}
    assert gates["Screening Transparency"]["status"] == "review"
    assert gates["Local QSAR Traceability"]["status"] == "review"


def test_worker_report_rechecks_model_and_never_promotes_a_forged_final_class_or_concordance():
    result = assess_mutagenicity("CCO")
    result["statistical_model"] = model_fixture(adi="0.6")
    result["statistical_model"]["prediction"] = "negative"
    result["class"] = "ICH M7 Class 5"
    result["qsar_summary"]["concordance"] = "Concordant negative"
    report = build_worker_report({"assessment": result})
    assert report["summary"]["classification"] == "Not assigned (expert review required)"
    assert report["summary"]["statistical_model"]["prediction"] == "undetermined"
    assert "Not established" in report["summary"]["qsar_concordance"]
    assert "Concordant negative" not in str(report)
    assert "not scientific validation" in report["validation"]["scope"]


def test_nitrosamine_guard_and_source_quarantines_survive_optional_model_reporting():
    ndma = assess_mutagenicity("CN(C)N=O")
    ndma["statistical_model"] = model_fixture("CN(C)N=O", prediction="NON-Mutagenic")
    text = generate_regulatory_narrative(ndma)
    assert "Applicability-qualified model signal: negative" in text
    assert "Generic TTC intake/concentration is withheld" in text
    assert "Generic TTC calculation: Withheld for high-potency cohort review" in text
    assert "No automated CPCA category, acceptable intake or enhanced Ames result is assigned" in text
    aniline = assess_mutagenicity("Nc1ccccc1")
    aniline["statistical_model"] = model_fixture("Nc1ccccc1")
    assert "Quarantined reference: Aniline" in generate_regulatory_narrative(aniline)


def test_current_bound_graph_reapplies_nitrosamine_guard_before_exporting_stale_ttc_context():
    result = assess_mutagenicity("CN(C)N=O")
    result["statistical_model"] = model_fixture("CN(C)N=O")
    result["ttc_info"] = calculate_ttc_limit(500)
    result["nitrosamine_review"]["generic_ttc_withheld"] = False
    result["nitrosamine_review"]["n_nitroso_sites"] = []
    original = deepcopy(result)
    text = generate_regulatory_narrative(result)
    assert "Recorded N-nitroso sites: 1" in text
    assert "Generic TTC calculation: Withheld for high-potency cohort review" in text
    assert "Calculated concentration at entered dose: Withheld for high-potency cohort review" in text
    assert result == original


def test_text_report_does_not_accept_a_stored_final_ich_class():
    result = assess_mutagenicity("CCO")
    result["statistical_model"] = model_fixture()
    result["class"] = "ICH M7 Class 5"
    text = generate_regulatory_narrative(result)
    assert "Classification: Not assigned (expert review required)" in text
    assert "Classification: ICH M7 Class 5" not in text
