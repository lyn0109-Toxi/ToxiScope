"""Version-bound, local VEGA Ames kNN integration; no user structure leaves the server.

The engine is obtained from the official distributor only on explicit request.
Its model result is kept separate from an experimental observation and from
ToxiScope's expert-rule screen. Neither implies final ICH M7 acceptance.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

import requests

from .structure import canonical_molecule_from_smiles

SCHEMA = "vega-ames-qsar.v1"
ADAPTER_VERSION = "vega-knn-adapter.2026-12-31.v1"
MODEL_ID = "MUTA_KNN"
MODEL_VERSION = "1.0.1"
ENGINE_VERSION = "1.2.6"
METHOD_KIND = "knn_read_across_statistical"
QMRF_URL = "https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_KNN_MUTA.pdf"
ENGINE_URL = "https://www.vegahub.eu/vegahub-dwn/vega-gui-1.2.6.zip"
ENGINE_ZIP_SHA256 = "4de584c739754b5dbf10a66e2dbb29ec6b28eb14b5f89d18dc65ec0d630b7b48"
ENGINE_JAR_SHA256 = "67766ce739ed9ec280c563e4873071028a5d642b8d79fb130096523e70fca6b1"
ENGINE_JAR_BYTES = 246_447_550
ENGINE_ZIP_MEMBER = "VEGA GUI 1.2.6/Vega-GUI-1.2.6.jar"
COMPILER_URL = "https://repo1.maven.org/maven2/org/eclipse/jdt/ecj/3.40.0/ecj-3.40.0.jar"
COMPILER_SHA256 = "05cc22a24e7982970f63a405fc6c820bc80b806f27f3c5a6236fc475f8f7152b"
_BRIDGE = Path(__file__).resolve().parents[1] / "scripts" / "vega" / "VegaAmesRunner.java"
_LOG_CONFIG = _BRIDGE.with_name("log4j2.xml")
_SETUP_LOCK = threading.Lock()
_MODEL_LOCK = threading.Lock()
_MARKER = "TOXISCOPE_QSAR_JSON:"
_ALLOWED_ELEMENTS = {1, 6, 7, 8, 9, 15, 16, 17, 35, 53}
_SOURCE_URLS = ["https://www.vegahub.eu/download/vega-qsar-download/", QMRF_URL]
_LIMITATIONS = [
    "Local statistical kNN/read-across Ames model output, not an experimental assay or an overall genotoxicity conclusion.",
    "Applicability indices describe the developer's model support; they are not calibrated mutagenicity or safety probabilities.",
    "Independent complementarity to the local expert rules and ICH M7 regulatory acceptance are not established.",
    "The app has not reproduced the model's external predictive-performance validation or verified the underlying original studies.",
    "Ames coverage does not establish chromosome-damage, aneugenicity or all genotoxic mechanisms; nitrosamine-specific applicability and acceptable intake require separate expert review.",
    "The official QMRF section3.5 contains inconsistent rat-carcinogenicity wording; the model title, algorithm and executed endpoint identify Ames mutagenicity.",
    "A returned graph match checks technical input binding only; stereochemical predictive specificity is not established for this application.",
]


def _sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _provenance():
    return {"source_urls": list(_SOURCE_URLS), "qmrf_url": QMRF_URL,
            "model_license": "GPL-3.0 (official VEGA distributor)",
            "vendor_source_contact_url": "https://www.vegahub.eu/contacts/",
            "jar_sha256": ENGINE_JAR_SHA256, "download_sha256": ENGINE_ZIP_SHA256,
            "download_url": ENGINE_URL, "engine_rehosted": False,
            "user_smiles_sent_to_external_service": False}


def _result(smiles):
    mol, audit = canonical_molecule_from_smiles(smiles)
    return mol, {"schema": SCHEMA, "adapter_version": ADAPTER_VERSION,
        "run_status": "not_performed", "model_id": MODEL_ID, "model_version": MODEL_VERSION,
        "engine_version": ENGINE_VERSION, "method_kind": METHOD_KIND,
        "endpoint": "Bacterial reverse mutation (Ames), model-reported classification",
        "input_binding": {"canonical_smiles": audit.get("canonical_smiles"),
                          "graph_fingerprint": audit.get("graph_fingerprint"),
                          "input_sha256": audit.get("input_sha256"),
                          "parser_policy_version": audit.get("parser_policy_version")},
        "structure_audit": audit, "prediction": "undetermined", "reported_prediction": None,
        "reported_prediction_category": "undetermined", "reported_training_observation": None,
        "applicability": {"adi": None, "reliability": "unknown", "status": "not_available",
            "definition": "VEGA KNN1.0.1: ADI >=0.9 in domain; 0.65<=ADI<0.9 potentially outside; ADI<0.65 outside. Not a probability."},
        "neighbors": None, "graph_processing_verification": False, "provenance": _provenance(),
        "limitations": list(_LIMITATIONS), "independent_complementarity_established": False,
        "scientific_validation_status": "not_established_for_this_app", "final_ich_m7_class": None,
        "overall_genotoxicity_conclusion": "undetermined", "acceptable_intake": None,
        "completed_at_utc": None, "error_code": None, "message": None}


def _stop(result, status, code, message):
    result.update(run_status=status, error_code=code, message=message, prediction="undetermined")
    return result


def default_result(smiles):
    """Return a fresh, structure-bound not-performed snapshot without Java/network."""
    return _result(smiles)[1]


def _download(url, destination, expected_sha, maximum_bytes):
    """Obtain a fixed public software artifact; never a user-dependent URL."""
    started = time.monotonic()
    with requests.get(url, stream=True, timeout=(10, 30)) as response:
        response.raise_for_status()
        if response.url.split(":", 1)[0] != "https":
            raise ValueError("Artifact redirect was not HTTPS.")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > maximum_bytes:
            raise ValueError("Artifact exceeds the installation size limit.")
        count = 0
        digest = hashlib.sha256()
        with Path(destination).open("wb") as target:
            for chunk in response.iter_content(1024 * 1024):
                if time.monotonic() - started > 120:
                    raise TimeoutError("Artifact download deadline exceeded.")
                count += len(chunk)
                if count > maximum_bytes:
                    raise ValueError("Artifact exceeds the installation size limit.")
                digest.update(chunk)
                target.write(chunk)
    if digest.hexdigest() != expected_sha:
        raise ValueError("Artifact integrity check failed.")


def _java(java_executable):
    executable = java_executable or os.environ.get("TOXISCOPE_VEGA_JAVA") or shutil.which("java")
    if not executable:
        return None, None
    version = subprocess.run([str(executable), "-version"], capture_output=True, text=True,
                             timeout=5, check=False)
    match = re.search(r'version\s+"([^\"]+)"', version.stdout + version.stderr)
    value = match.group(1) if match else None
    major = int(value.split(".")[0]) if value and value.split(".")[0].isdigit() else 0
    if major < 17 or version.returncode:
        return None, value
    return str(executable), value


def _bridge_classes(cache, java, jar, allow_download):
    source_hash = _sha(_BRIDGE)
    classes = cache / ("bridge-" + source_hash[:16])
    target = classes / "VegaAmesRunner.class"
    manifest = classes / "build.json"
    if target.is_file() and manifest.is_file():
        saved = json.loads(manifest.read_text())
        if (saved.get("source_sha256") == source_hash and saved.get("jar_sha256") == ENGINE_JAR_SHA256
                and saved.get("class_sha256") == _sha(target)):
            return classes
    classes.mkdir(parents=True, exist_ok=True)
    javac = shutil.which("javac")
    use_javac = False
    if javac:
        compiler_version = subprocess.run([javac, "-version"], capture_output=True, text=True, timeout=5)
        found = re.search(r"javac\s+(\d+)", compiler_version.stdout + compiler_version.stderr)
        use_javac = compiler_version.returncode == 0 and found is not None and int(found.group(1)) >= 17
    if use_javac:
        command = [javac, "--release", "17", "-proc:none"]
    else:
        compiler = Path(os.environ.get("TOXISCOPE_VEGA_ECJ", str(cache / "ecj-3.40.0.jar")))
        if not compiler.is_file():
            if not allow_download:
                raise FileNotFoundError("Java17 compiler is unavailable; explicit installation is required.")
            temporary = cache / ("ecj-" + str(os.getpid()) + ".part")
            try:
                _download(COMPILER_URL, temporary, COMPILER_SHA256, 10_000_000)
                os.replace(temporary, compiler)
            finally:
                temporary.unlink(missing_ok=True)
        if _sha(compiler) != COMPILER_SHA256:
            raise ValueError("Compiler integrity check failed.")
        command = [java, "-Xmx256m", "-jar", str(compiler), "-17", "-proc:none"]
    compiled = subprocess.run(command + ["-cp", str(jar), "-d", str(classes), str(_BRIDGE)],
                              capture_output=True, text=True, timeout=30, check=False)
    if compiled.returncode or not target.is_file():
        raise RuntimeError("The reviewed Java bridge could not be compiled.")
    manifest.write_text(json.dumps({"source_sha256": source_hash, "jar_sha256": ENGINE_JAR_SHA256,
                                    "class_sha256": _sha(target)}, sort_keys=True))
    return classes


def ensure_runtime(*, allow_download=False, cache_dir=None, java_executable=None):
    """Check/prepare reviewed software; downloads require an explicit True flag.

    Paths in this internal setup result should not be rendered in product flows.
    No chemical structure is passed to this function or to an artifact URL.
    """
    info = {"available": False, "run_status": "unavailable", "message": None,
            "adapter_version": ADAPTER_VERSION, "provenance": _provenance()}
    if not _SETUP_LOCK.acquire(timeout=5):
        return {**info, "message": "Model preparation is already in progress.", "error_code": "setup_busy"}
    try:
        java, java_version = _java(java_executable)
        if java is None:
            return {**info, "message": "Java17 or newer is required for the local QSAR engine.",
                    "java_version": java_version, "error_code": "java_unavailable"}
        cache = Path(cache_dir or os.environ.get("TOXISCOPE_VEGA_CACHE") or
                     Path(tempfile.gettempdir()) / "toxiscope-vega-1.2.6")
        jar = Path(os.environ.get("TOXISCOPE_VEGA_JAR", str(cache / "Vega-GUI-1.2.6.jar")))
        if not jar.is_file():
            if allow_download is not True:
                return {**info, "message": "The reviewed model is not installed. Explicit model preparation is required.",
                        "error_code": "model_not_installed"}
            cache.mkdir(parents=True, exist_ok=True)
            descriptor, archive_name = tempfile.mkstemp(prefix="vega-", suffix=".zip", dir=cache)
            os.close(descriptor)
            archive = Path(archive_name)
            descriptor, jar_name = tempfile.mkstemp(prefix="vega-", suffix=".jar", dir=cache)
            os.close(descriptor)
            candidate = Path(jar_name)
            try:
                _download(ENGINE_URL, archive, ENGINE_ZIP_SHA256, 250_000_000)
                with zipfile.ZipFile(archive) as compressed:
                    member = compressed.getinfo(ENGINE_ZIP_MEMBER)
                    if member.file_size != ENGINE_JAR_BYTES:
                        raise ValueError("Unexpected engine member size.")
                    with compressed.open(member) as source, candidate.open("wb") as target:
                        shutil.copyfileobj(source, target, length=1024 * 1024)
                if _sha(candidate) != ENGINE_JAR_SHA256:
                    raise ValueError("Extracted engine integrity check failed.")
                jar.parent.mkdir(parents=True, exist_ok=True)
                os.replace(candidate, jar)
            finally:
                archive.unlink(missing_ok=True)
                candidate.unlink(missing_ok=True)
        if jar.stat().st_size != ENGINE_JAR_BYTES or _sha(jar) != ENGINE_JAR_SHA256:
            raise ValueError("Installed engine integrity check failed; no prediction was run.")
        cache.mkdir(parents=True, exist_ok=True)
        classes = _bridge_classes(cache, java, jar, allow_download is True)
        return {**info, "available": True, "run_status": "completed", "message": "Reviewed local engine is available.",
                "java": java, "java_version": java_version, "jar": str(jar), "classes": str(classes),
                "working_directory": str(cache), "error_code": None}
    except FileNotFoundError:
        return {**info, "message": "A reviewed model/compiler dependency is unavailable.", "error_code": "dependency_unavailable"}
    except (OSError, ValueError, RuntimeError, requests.RequestException, subprocess.SubprocessError, zipfile.BadZipFile):
        return {**info, "run_status": "failed", "message": "Local model preparation failed. No prediction was established.",
                "error_code": "runtime_preparation_failed"}
    finally:
        _SETUP_LOCK.release()


def _prediction(value):
    normalized = str(value or "").strip().casefold().replace("_", "-")
    if normalized == "mutagenic":
        return "positive"
    if normalized in {"non-mutagenic", "non mutagenic", "nonmutagenic"}:
        return "negative"
    if normalized in {"suspicious", "equivocal"}:
        return "equivocal"
    return "undetermined"


def _interpret(raw, result):
    binding = result["input_binding"]
    if (not isinstance(raw, dict) or raw.get("model_key") != MODEL_ID or raw.get("model_version") != MODEL_VERSION
            or raw.get("submitted_smiles") != binding["canonical_smiles"]):
        return _stop(result, "failed", "model_or_input_binding_mismatch", "The engine response is not bound to the reviewed model and submitted structure.")
    _, processed = canonical_molecule_from_smiles(raw.get("engine_smiles"))
    result["engine_processed_structure"] = processed
    if (processed.get("status") != "passed" or processed.get("canonical_smiles") != binding["canonical_smiles"]
            or processed.get("graph_fingerprint") != binding["graph_fingerprint"]):
        return _stop(result, "unsupported_input", "engine_changed_input_graph", "The engine's returned graph does not preserve the submitted graph. Its prediction is withheld.")
    result["graph_processing_verification"] = True
    if type(raw.get("status_code")) is not int or raw["status_code"] not in (1, 2) or raw.get("error") or raw.get("molecule_errors"):
        return _stop(result, "failed", "engine_processing_error", "The local model reported a processing error; no conclusion is established.")
    names, values = raw.get("result_names"), raw.get("results")
    if (not isinstance(names, list) or not isinstance(values, list) or not names or not values
            or names[0] != "Predicted Mutagen activity" or not isinstance(values[0], str)):
        return _stop(result, "failed", "unexpected_endpoint_output", "The expected Ames prediction field is missing.")
    result["reported_prediction"] = values[0]
    result["reported_prediction_category"] = _prediction(values[0])
    observation = raw.get("experimental")
    if observation not in (None, "", "-"):
        result["reported_training_observation"] = {"reported_value": str(observation),
            "original_study_reviewed": False, "source": "VEGA bundled model reference data", "is_customer_sample_observation": False}
    try:
        if isinstance(raw.get("adi"), bool):
            raise ValueError("Boolean is not ADI")
        adi = float(raw.get("adi"))
        if not math.isfinite(adi) or not 0 <= adi <= 1:
            raise ValueError("Invalid ADI")
    except (ValueError, TypeError, OverflowError):
        adi = None
    if adi is not None:
        reliability, status = ("good", "in_domain") if adi >= 0.9 else ("moderate", "potentially_outside") if adi >= 0.65 else ("low", "outside")
        result["applicability"].update(adi=adi, reliability=reliability, status=status)
        if status == "in_domain":
            result["prediction"] = result["reported_prediction_category"]
    components = raw.get("ad_indices")
    ad_names = raw.get("ad_names")
    if isinstance(components, list) and isinstance(ad_names, list) and len(components) == len(ad_names):
        result["applicability"]["reported_components"] = [
            {"name": str(name), "reported_value": str(value)} for name, value in zip(ad_names, components)]
    if len(values) > 1 and len(names) > 1 and names[1] == "Molecules used for prediction":
        try:
            count = int(values[1])
            if 0 <= count <= 4:
                result["neighbors"] = {"count": count, "details_loaded": False, "observations_independently_reviewed": False}
        except (ValueError, TypeError):
            pass
    result.update(run_status="completed", completed_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  message="Local model execution completed. Overall genotoxicity and final ICH M7 class remain undetermined.",
                  reported_assessment=str(raw.get("assessment") or ""), reported_engine_output=deepcopy(raw))
    if result["applicability"]["status"] != "in_domain":
        result["limitations"].append("The reported prediction is withheld from the usable model signal because high-reliability applicability support is not established.")
    return result


def _execute_model(command, *, input, timeout, cwd, **unused):
    """Spool child output and poll its size; do not buffer arbitrary stdout in RAM."""
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output, stderr=errors, cwd=cwd)
        deadline = time.monotonic() + timeout
        first = True
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    child.communicate(input=input.encode("utf-8") if first else None,
                                      timeout=min(0.2, remaining))
                    break
                except subprocess.TimeoutExpired:
                    first = False
                    if os.fstat(output.fileno()).st_size > 1_000_000 or os.fstat(errors.fileno()).st_size > 1_000_000:
                        child.kill()
                        child.communicate()
                        break
            output.seek(0)
            errors.seek(0)
            return subprocess.CompletedProcess(command, child.returncode,
                output.read(1_000_001).decode("utf-8", errors="replace"),
                errors.read(1_000_001).decode("utf-8", errors="replace"))
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()


def input_policy_error(mol):
    """Return the same eligibility decision for execution and saved-packet replay."""
    if mol is None:
        return "A supported molecular graph is required; no model was run."
    from rdkit import Chem
    if (len(Chem.GetMolFrags(mol)) != 1 or Chem.GetFormalCharge(mol) != 0
            or any(atom.GetIsotope() for atom in mol.GetAtoms())
            or any(atom.GetAtomicNum() not in _ALLOWED_ELEMENTS for atom in mol.GetAtoms())
            or not any(atom.GetAtomicNum() == 6 for atom in mol.GetAtoms()) or mol.GetNumHeavyAtoms() > 200):
        return "This adapter requires a single net-neutral organic graph without isotopic labels or unsupported elements. It does not strip salts, neutralize or select a parent. The 200-heavy-atom bound is an execution safeguard, not a validated domain."
    return None


def run_vega(smiles, *, allow_download=False, cache_dir=None, java_executable=None, timeout_seconds=30):
    """Run one version-bound local model, with structure on stdin only.

    `prediction` is withheld when ADI<0.9/missing; `reported_prediction` preserves
    the raw model text. Neither can establish a clinical or regulatory verdict.
    """
    mol, result = _result(smiles)
    if mol is None:
        return _stop(result, "unsupported_input", "invalid_structure", "A supported molecular graph is required; no model was run.")
    policy_error = input_policy_error(mol)
    if policy_error:
        return _stop(result, "unsupported_input", "outside_input_policy", policy_error)
    if not isinstance(timeout_seconds, (int, float)) or isinstance(timeout_seconds, bool) or not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= 60:
        return _stop(result, "failed", "invalid_execution_limit", "A finite model timeout of at most60seconds is required.")
    runtime = ensure_runtime(allow_download=allow_download, cache_dir=cache_dir, java_executable=java_executable)
    if not runtime.get("available"):
        return _stop(result, runtime.get("run_status", "unavailable"), runtime.get("error_code", "runtime_unavailable"), runtime.get("message", "Local model unavailable."))
    command = [runtime["java"], "-Djava.awt.headless=true", "-Dfile.encoding=UTF-8", "-Duser.language=en",
               "-Duser.country=US", "-Dlog4j.configurationFile=" + str(_LOG_CONFIG),
               "-Xms32m", "-Xmx384m", "-XX:ActiveProcessorCount=1", "-cp",
               os.pathsep.join((runtime["classes"], runtime["jar"])), "VegaAmesRunner", MODEL_ID]
    if not _MODEL_LOCK.acquire(timeout=5):
        return _stop(result, "unavailable", "engine_busy", "The bounded local model worker is busy. No prediction was established.")
    try:
        completed = _execute_model(command, input=result["input_binding"]["canonical_smiles"] + "\n",
            capture_output=True, text=True, encoding="utf-8", timeout=timeout_seconds,
            cwd=runtime["working_directory"], check=False)
        if completed.returncode or len(completed.stdout) > 1_000_000 or len(completed.stderr) > 1_000_000:
            return _stop(result, "failed", "engine_execution_failed", "The local model process did not return a bounded successful result.")
        packets = [line[len(_MARKER):] for line in completed.stdout.splitlines() if line.startswith(_MARKER)]
        if len(packets) != 1:
            return _stop(result, "failed", "invalid_engine_packet", "Exactly one model response is required.")
        raw = json.loads(packets[0], parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Non-finite JSON value")))
        result["runtime"] = {"java_version": runtime.get("java_version"), "heap_limit_mb": 384,
                             "out_of_process": True, "structure_transport": "local_stdin"}
        return _interpret(raw, result)
    except subprocess.TimeoutExpired:
        return _stop(result, "failed", "engine_timeout", "The local model exceeded its execution deadline. A timeout is not a negative result.")
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return _stop(result, "failed", "engine_response_error", "The model response could not be verified; no conclusion is established.")
    finally:
        _MODEL_LOCK.release()
