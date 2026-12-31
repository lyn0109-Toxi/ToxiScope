"""Real general-compound report controls in the existing analysis workbench."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Compound PDF workflow must not use network or execute a model")
    for target in ("requests.sessions.Session.request", "core.qsar_vega.run_vega", "core.qsar_vega.ensure_runtime"):
        monkeypatch.setattr(target, forbidden)


def _assessed(name="General public compound"):
    at = AppTest.from_file(APP).run(timeout=60)
    assert not at.exception
    at.text_input(key="compound_name_input").set_value(name)
    at.text_area(key="smiles").set_value("CCO")
    at.button(key="sar_run_assessment").click().run(timeout=60)
    assert not at.exception
    return at


def test_general_compound_can_export_a_real_current_graphic_pdf_without_a_model_run():
    at = _assessed()
    original = deepcopy(at.session_state["evidence_package"])
    assert "sar-compound-pdf_prepared" not in at.session_state
    at.button(key="sar-compound-pdf_prepare").click().run(timeout=60)
    assert not at.exception and not at.error
    prepared = at.session_state["sar-compound-pdf_prepared"]
    reader = PdfReader(BytesIO(prepared["data"]))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "General public compound" in text and "ICH M7" in text
    assert "CCO" in text and "QSAR" in text and len(reader.pages) >= 4
    assert at.session_state["evidence_package"] == original
    assert at.session_state["results"]["statistical_model"]["run_status"] == "not_performed"
    assert any(x.proto.label == "화합물 검토 PDF 저장" for x in at.get("download_button"))


@pytest.mark.parametrize("kind,key,value", [
    ("text_input", "compound_name_input", "Changed public compound"),
    ("text_input", "main_project_id", "OTHER-PDF-PROJECT"),
    ("text_area", "smiles", "CCN"),
    ("number_input", "main_daily_dose", 20.0),
    ("selectbox", "main_dosage_form", "Injectable"),
])
def test_real_workbench_input_changes_remove_pdf_and_require_reassessment(kind, key, value):
    at = _assessed()
    from presentation.compound_pdf_export import _prepare_pdf
    with patch("presentation.compound_pdf_export._prepare_pdf", wraps=_prepare_pdf) as prepare:
        at.button(key="sar-compound-pdf_prepare").click().run(timeout=60)
        assert not at.exception and prepare.call_count == 1
        assert "sar-compound-pdf_prepared" in at.session_state
        original = deepcopy(at.session_state["evidence_package"])
        getattr(at, kind)(key=key).set_value(value).run(timeout=60)
        assert not at.exception
        assert "sar-compound-pdf_prepared" not in at.session_state
        assert not any(b.key == "sar-compound-pdf_prepare" for b in at.button)
        assert not any(x.proto.label == "화합물 검토 PDF 저장" for x in at.get("download_button"))
        assert prepare.call_count == 1 and at.session_state["evidence_package"] == original


def test_blank_compound_name_preserves_input_binding_and_still_exports():
    at = _assessed("")
    at.button(key="sar-compound-pdf_prepare").click().run(timeout=60)
    assert not at.exception and not at.error
    assert at.session_state["sar-compound-pdf_prepared"]["data"].startswith(b"%PDF-")


def test_stored_model_packet_reaches_the_graphic_pdf_without_new_execution():
    at = _assessed()
    from core import qsar_vega as vega
    from core.regulatory import attach_package_model_result

    model = vega.default_result("CCO")
    canonical = model["input_binding"]["canonical_smiles"]
    # Typed software fixture, not an actual engine run or toxicology observation.
    model = vega._interpret({"model_key": vega.MODEL_ID, "model_version": vega.MODEL_VERSION,
        "status_code": 1, "submitted_smiles": canonical, "engine_smiles": canonical,
        "result_names": ["Predicted Mutagen activity", "Molecules used for prediction"],
        "results": ["Mutagenic", "4"], "experimental": "-", "error": "",
        "molecule_errors": [], "warnings": [], "adi": "0.95",
        "ad_names": ["Similarity index"], "ad_indices": ["0.9"],
        "assessment": "Synthetic UI packet; no biological study or engine run"}, model)
    package = attach_package_model_result(at.session_state["evidence_package"], model,
        compound_name="General public compound")
    at.session_state["evidence_package"] = package
    at.session_state["results"] = deepcopy(package["assessment"])
    at.run(timeout=60)
    assert not at.exception
    at.button(key="sar-compound-pdf_prepare").click().run(timeout=60)
    assert not at.exception and not at.error
    data = at.session_state["sar-compound-pdf_prepared"]["data"]
    text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(data)).pages)
    assert "Mutagenic" in text and "0.95" in text and "VEGA" in text
    assert at.session_state["evidence_package"]["intake_classification_review"]["classification"]["final_class"] is None
