"""Fail-closed local-model binding; not a predictive-performance benchmark."""
from copy import deepcopy
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from core import qsar_vega as vega


def packet(smiles="CCO", prediction="NON-Mutagenic", adi="0.95"):
    audit = vega.default_result(smiles)["structure_audit"]
    canonical = audit["canonical_smiles"]
    return {"model_key": "MUTA_KNN", "model_version": "1.0.1", "status_code": 1,
            "submitted_smiles": canonical, "engine_smiles": canonical,
            "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
            "results": [prediction, "4"], "experimental": "-", "error": "",
            "molecule_errors": [], "warnings": [], "adi": adi,
            "ad_names": ["Similarity index"], "ad_indices": ["0.9"], "assessment": "Recorded model output"}


def install_fake(monkeypatch, tmp_path, raw, *, returncode=0, stdout=None, exception=None):
    runtime = {"available": True, "java": "/fake/java17", "java_version": "17.0.21.1",
               "jar": "/fake/reviewed.jar", "classes": "/fake/classes", "working_directory": str(tmp_path)}
    monkeypatch.setattr(vega, "ensure_runtime", lambda **kwargs: deepcopy(runtime))
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        if exception:
            raise exception
        return SimpleNamespace(returncode=returncode,
            stdout=stdout if stdout is not None else "TOXISCOPE_QSAR_JSON:" + json.dumps(raw), stderr="")

    monkeypatch.setattr(vega, "_execute_model", run)
    monkeypatch.setattr(vega.requests, "get", lambda *args, **kwargs: pytest.fail("No chemical-network request is allowed"))
    return calls


def test_default_snapshot_is_detached_and_never_claims_a_model_or_assay_result():
    result = vega.default_result("CCO")
    assert result["run_status"] == "not_performed" and result["prediction"] == "undetermined"
    assert result["reported_training_observation"] is None
    assert result["independent_complementarity_established"] is False
    assert result["scientific_validation_status"] == "not_established_for_this_app"
    assert result["final_ich_m7_class"] is result["acceptable_intake"] is None
    result["limitations"].clear()
    result["provenance"]["source_urls"].clear()
    assert vega.default_result("CCO")["limitations"] and vega.default_result("CCO")["provenance"]["source_urls"]


@pytest.mark.parametrize("source", ["not-a-smiles", "[Na+].[Cl-]", "[13CH4]", "[Cu]", "C[N+](C)(C)C", "O", "C" * 201])
def test_unsupported_inputs_never_prepare_download_or_run_a_model(monkeypatch, source):
    monkeypatch.setattr(vega, "ensure_runtime", lambda **kwargs: pytest.fail("Unsupported input must stop before setup"))
    result = vega.run_vega(source, allow_download=True)
    assert result["run_status"] == "unsupported_input" and result["prediction"] == "undetermined"


@pytest.mark.parametrize("source", ["O=[N+]([O-])c1ccccc1", "C[C@H](F)Cl", "CN(C)N=O"])
def test_net_neutral_resonance_and_stereo_require_exact_processed_graph_binding(monkeypatch, tmp_path, source):
    install_fake(monkeypatch, tmp_path, packet(source, "Mutagenic"))
    result = vega.run_vega(source)
    assert result["run_status"] == "completed" and result["graph_processing_verification"] is True
    assert result["prediction"] == "positive"


def test_smiles_is_sent_on_local_stdin_and_never_in_a_shell_command_or_artifact_url(monkeypatch, tmp_path):
    calls = install_fake(monkeypatch, tmp_path, packet())
    result = vega.run_vega("OCC")
    assert result["run_status"] == "completed" and result["prediction"] == "negative"
    command, kwargs = calls[0]
    assert isinstance(command, list) and "CCO" not in command and "OCC" not in command
    assert kwargs["input"] == "CCO\n" and kwargs.get("shell", False) is False
    assert "-Xmx384m" in command and kwargs["timeout"] <= 60
    assert result["runtime"]["structure_transport"] == "local_stdin"
    assert result["provenance"]["user_smiles_sent_to_external_service"] is False


@pytest.mark.parametrize("adi,expected,status", [
    ("0.9", "negative", "in_domain"), ("1", "negative", "in_domain"),
    ("0.899", "undetermined", "potentially_outside"), ("0.65", "undetermined", "potentially_outside"),
    ("0.649", "undetermined", "outside"), ("0", "undetermined", "outside"),
    (None, "undetermined", "not_available"), ("NaN", "undetermined", "not_available"),
    ("2", "undetermined", "not_available"), (True, "undetermined", "not_available"),
])
def test_applicability_is_not_a_probability_and_unsupported_negative_signals_are_withheld(monkeypatch, tmp_path, adi, expected, status):
    install_fake(monkeypatch, tmp_path, packet(adi=adi))
    result = vega.run_vega("CCO")
    assert result["prediction"] == expected and result["applicability"]["status"] == status
    assert result["reported_prediction"] == "NON-Mutagenic"
    assert result["overall_genotoxicity_conclusion"] == "undetermined"
    assert "Not a probability" in result["applicability"]["definition"]


@pytest.mark.parametrize("field,value", [
    ("model_key", "FOREIGN"), ("model_version", "0.9"), ("submitted_smiles", "CCN"),
    ("engine_smiles", "CCN"), ("status_code", 0), ("status_code", True),
    ("error", "Model failure"), ("molecule_errors", ["Not processed"]),
    ("result_names", ["An unrelated endpoint"]), ("results", []),
])
def test_foreign_changed_or_failed_model_outputs_never_become_predictions(monkeypatch, tmp_path, field, value):
    raw = packet()
    raw[field] = value
    install_fake(monkeypatch, tmp_path, raw)
    result = vega.run_vega("CCO")
    assert result["run_status"] in {"failed", "unsupported_input"}
    assert result["prediction"] == "undetermined" and result["final_ich_m7_class"] is None


def test_training_observation_is_separate_from_a_model_prediction(monkeypatch, tmp_path):
    raw = packet(prediction="Mutagenic")
    raw["experimental"] = "Non-Mutagenic"
    install_fake(monkeypatch, tmp_path, raw)
    result = vega.run_vega("CCO")
    assert result["prediction"] == "positive" and result["reported_prediction"] == "Mutagenic"
    assert result["reported_training_observation"]["reported_value"] == "Non-Mutagenic"
    assert result["reported_training_observation"]["original_study_reviewed"] is False


def test_engine_timeout_is_failed_not_negative(monkeypatch, tmp_path):
    install_fake(monkeypatch, tmp_path, packet(), exception=subprocess.TimeoutExpired("java", 30))
    result = vega.run_vega("CCO")
    assert result["run_status"] == "failed" and result["error_code"] == "engine_timeout"
    assert result["prediction"] == "undetermined"


@pytest.mark.parametrize("stdout", ["not-json", "TOXISCOPE_QSAR_JSON:{}\nTOXISCOPE_QSAR_JSON:{}", "x" * 1_000_001])
def test_unbounded_ambiguous_or_missing_packets_are_rejected(monkeypatch, tmp_path, stdout):
    install_fake(monkeypatch, tmp_path, packet(), stdout=stdout)
    result = vega.run_vega("CCO")
    assert result["run_status"] == "failed" and result["prediction"] == "undetermined"


def test_missing_artifact_requires_explicit_preparation(monkeypatch, tmp_path):
    monkeypatch.setattr(vega, "_java", lambda java: ("java", "17"))
    monkeypatch.delenv("TOXISCOPE_VEGA_JAR", raising=False)
    monkeypatch.setattr(vega.requests, "get", lambda *args, **kwargs: pytest.fail("Explicit permission to prepare required"))
    result = vega.ensure_runtime(cache_dir=tmp_path, allow_download=False)
    assert result["available"] is False and result["error_code"] == "model_not_installed"


def test_corrupt_cached_engine_is_not_executed(monkeypatch, tmp_path):
    monkeypatch.setattr(vega, "_java", lambda java: ("java", "17"))
    monkeypatch.delenv("TOXISCOPE_VEGA_JAR", raising=False)
    (tmp_path / "Vega-GUI-1.2.6.jar").write_bytes(b"not the reviewed engine")
    monkeypatch.setattr(vega, "_bridge_classes", lambda *args: pytest.fail("Integrity must be checked before Java compilation"))
    result = vega.ensure_runtime(cache_dir=tmp_path, allow_download=False)
    assert result["available"] is False and result["run_status"] == "failed"


@pytest.mark.parametrize("limit", [0, -1, 61, float("nan"), True])
def test_invalid_execution_limits_stop_before_setup(monkeypatch, limit):
    monkeypatch.setattr(vega, "ensure_runtime", lambda **kwargs: pytest.fail("Invalid execution limit"))
    assert vega.run_vega("CCO", timeout_seconds=limit)["error_code"] == "invalid_execution_limit"


def test_child_output_is_spooled_and_only_a_bounded_prefix_is_returned(tmp_path):
    result = vega._execute_model([sys.executable, "-c", "import sys;sys.stdout.write('x'*2000000)"],
                                 input="", timeout=5, cwd=tmp_path)
    assert len(result.stdout) <= 1_000_001


def test_child_deadline_terminates_a_process_instead_of_leaving_a_worker(tmp_path):
    with pytest.raises(subprocess.TimeoutExpired):
        vega._execute_model([sys.executable, "-c", "import time;time.sleep(2)"],
                            input="", timeout=0.05, cwd=tmp_path)
