"""Caffeine application repairs stale imports without replacing saved models."""
import copy
from pathlib import Path
import subprocess
import sys
import textwrap
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import core.bioequivalence as be
import nora.evidence as evidence
import nora.models as models


ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "streamlit_app.py")


def test_runpy_entry_applies_actual_caffeine_with_nondefault_context_after_a_cached_legacy_signature():
    # A separate interpreter ensures this exercises the first bootstrap, even
    # when other AppTests have already initialized the runtime in the test runner.
    program = r'''
        from pathlib import Path
        import inspect
        import sys
        from unittest.mock import patch
        import core.regulatory as regulatory
        from streamlit.testing.v1 import AppTest

        legacy_calls = []
        regulatory.__dict__["_synthetic_legacy_calls"] = legacy_calls
        source = (
            "def build_harnessed_evidence_package(compound_name, smiles, daily_dose_mg=10, project_id='OLD', analyst='OLD'):\n"
            "    _synthetic_legacy_calls.append((compound_name, smiles))\n"
            "    raise AssertionError('A stale builder or a stripped-keyword retry executed')\n"
        )
        exec(compile(source, str(Path(regulatory.__file__)), "exec"), regulatory.__dict__)
        assert "dosage_form" not in inspect.signature(regulatory.build_harnessed_evidence_package).parameters
        assert regulatory.build_harnessed_evidence_package.__module__ == "core.regulatory"
        with patch("requests.sessions.Session.request", side_effect=AssertionError("Local Caffeine lookup must not transmit data")) as network:
            app = AppTest.from_file("streamlit_app.py").run(timeout=30)
            assert not app.exception
            next(item for item in app.selectbox if item.label == "Dosage Form").set_value("Injectable")
            next(item for item in app.number_input if item.label == "Daily Dose (mg/day)").set_value(17.5)
            app.text_input(key="structure_search_query").set_value("caffeine")
            app.button(key="sar_name_lookup").click().run(timeout=30)
            assert not app.exception and app.session_state["results"] is None
            candidate = app.session_state["structure_search_report"]["candidates"][0]
            assert candidate["name"].casefold() == "caffeine"
            app.button(key="structure_candidate_apply").click().run(timeout=30)
            assert not app.exception, [item.message for item in app.exception]
            assert network.call_count == 0
        package = app.session_state["evidence_package"]
        assert app.session_state["assessment_compound_name"].casefold() == "caffeine"
        assert package["assessment"]["canonical_smiles"] == candidate["canonical_smiles"]
        assert package["assessment"]["ttc_info"]["daily_dose_mg"] == 17.5
        assert package["pharmacopoeial_review"]["input"]["dosage_form"] == "Injectable"
        assert app.session_state["assessment_dosage_form"] == "Injectable"
        assert app.session_state["assessment_structure_origin"]["candidate"] == candidate
        assert legacy_calls == []
        assert "dosage_form" in inspect.signature(sys.modules["core.regulatory"].build_harnessed_evidence_package).parameters
    '''
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(program)], cwd=ROOT,
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, (result.stdout + "\n" + result.stderr)[-12000:]


def test_real_caffeine_review_and_dissolution_work_keep_classes_approvals_and_numeric_state_across_reruns():
    saved_modules = (be, evidence, models)
    saved_classes = (be.BioequivalenceResult, evidence.DocumentRecord, evidence.EvidenceAssertion,
                     evidence.SourceSegment, models.AssessmentInput)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("The local workflow must remain offline")) as network:
        app = AppTest.from_file(APP).run(timeout=30)
        assert not app.exception
        next(item for item in app.text_input if item.label == "Project ID").set_value("SYNTHETIC-CAFFEINE-RUNTIME")
        next(item for item in app.selectbox if item.label == "Dosage Form").set_value("Injectable")
        app.text_input(key="structure_search_query").set_value("caffeine")
        app.button(key="sar_name_lookup").click().run(timeout=30)
        app.button(key="structure_candidate_apply").click().run(timeout=30)
        assert not app.exception
        package = copy.deepcopy(app.session_state["evidence_package"])
        assessment = copy.deepcopy(app.session_state["results"])
        assert package["pharmacopoeial_review"]["input"]["dosage_form"] == "Injectable"
        assert package["structure_origin"]["kind"] == "search_candidate"
        assert assessment["status"] == "review" and assessment["class"] == "Not assigned (expert review required)"
        assert assessment["screening_inventory"]["executed_rule_count"] == 5
        assert assessment["expert_alerts"] == []

        app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
        next(button for button in app.button if button.label == "Calculate f2 and simulation").click().run(timeout=30)
        assert not app.exception
        saved_be = app.session_state["be_result"]
        be_payload = copy.deepcopy(saved_be.to_dict())
        be_export = copy.deepcopy(app.session_state["be_export"])
        app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
        app.button(key="sar_open_evidence_review").click().run(timeout=30)
        assert not app.exception
        document = evidence.extract_document(b"Synthetic Caffeine runtime model context.", "synthetic-caffeine-runtime.txt")
        document.source_kind = "customer_evidence"
        assertion = evidence.EvidenceAssertion(
            assertion_id="AST-SYNTHETIC-CAFFEINE-RUNTIME", category="AI model", field_path="ai_model.model_name",
            label_ko="Synthetic runtime model", proposed_value="Synthetic runtime model", value_type="str",
            source_document_id=document.document_id, source_document_name=document.name,
            source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
            source_segment_id=document.segments[0].segment_id, confidence=0.5, evidence_kind="context",
            review_status="승인", extracted_value="Synthetic runtime model",
        )
        doc_payload, assertion_payload = document.to_dict(), assertion.to_dict()
        app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
        app.run(timeout=30)
        next(button for button in app.button if button.label == "Review evidence gaps").click().run(timeout=30)
        assert not app.exception and app.session_state["ntr_review_export"]["result"] is not None
        saved_evaluation = copy.deepcopy(app.session_state["ntr_evaluation_state"])
        saved_review = copy.deepcopy(app.session_state["ntr_review_export"])
        app.run(timeout=30)
        assert not app.exception
        app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=30)
        app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
        app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=30)
        report = app.session_state["structure_review_export"]["functional_groups"]
        matching = next(group["id"] for group in report["groups"] if group["status"] == "completed" and group["match_count"])
        app.selectbox(key="functional_group_selection").set_value(matching).run(timeout=30)
        app.selectbox(key="pharmacopoeia_filter").set_value("KP").run(timeout=30)
        app.button(key="sar_name_lookup").click().run(timeout=30)  # Search does not reapply the candidate.
        app.run(timeout=30)
        assert not app.exception
        assert app.session_state["results"] == assessment and app.session_state["evidence_package"] == package
        assert app.session_state["be_result"] is saved_be
        assert type(saved_be) is saved_classes[0] and saved_be.to_dict() == be_payload
        assert app.session_state["be_export"] == be_export
        assert app.session_state["ntr_docs"][0] is document and document.to_dict() == doc_payload
        current_assertion = app.session_state["ntr_assertions"][0]
        assert current_assertion.to_dict() == assertion_payload
        assert type(document) is saved_classes[1] and type(current_assertion) is saved_classes[2]
        assert type(document.segments[0]) is saved_classes[3]
        assert app.session_state["ntr_evaluation_state"] == saved_evaluation
        app.button(key="sar_open_evidence_review").click().run(timeout=30)
        assert not app.exception and app.session_state["ntr_review_export"] == saved_review
        assert network.call_count == 0
    assert (sys.modules["core.bioequivalence"], sys.modules["nora.evidence"], sys.modules["nora.models"]) == saved_modules
    assert (be.BioequivalenceResult, evidence.DocumentRecord, evidence.EvidenceAssertion,
            evidence.SourceSegment, models.AssessmentInput) == saved_classes
