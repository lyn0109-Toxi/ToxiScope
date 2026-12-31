"""Explicit structure selection and descriptive overlays preserve scientific state."""
import copy
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pytest
from rdkit import Chem
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.identity import LOOKUP_REVIEW_VERSION, search_compounds
from core.structure import canonical_molecule_from_smiles
from nora.evidence import EvidenceAssertion, extract_document


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PROJECT = "SYNTHETIC-STRUCTURE-EXPLORER"
NAME = "Synthetic structure explorer fixture"
ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"


def _start():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    app.text_input(key='main_project_id').set_value(PROJECT).run(timeout=30)
    assert not app.exception
    return app


def _assess(source=ACETAMINOPHEN, *, name=NAME):
    app = _start()
    app.text_input(key="compound_name_input").set_value(name)
    app.text_area(key="smiles").set_value(source)
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    return app


def _query_digest(query, query_type="name"):
    return hashlib.sha256((query_type + "\0" + query).encode()).hexdigest()


def _consent(app, query, query_type="name"):
    return app.checkbox(key="structure_external_consent:" + _query_digest(query, query_type))


def _search(app, query, *, query_type="name"):
    app.selectbox(key="structure_search_type").set_value(query_type)
    app.text_input(key="structure_search_query").set_value(query)
    app.button(key="sar_name_lookup").click().run(timeout=30)
    assert not app.exception
    return app.session_state["structure_search_report"]


def _apply_direct_structure(app, source):
    report = _search(app, source, query_type="smiles")
    assert len(report["candidates"]) == 1
    app.button(key="structure_candidate_apply").click().run(timeout=30)
    assert not app.exception
    return copy.deepcopy(report["candidates"][0])


def _indexed_graph(molecule):
    return (
        tuple((atom.GetSymbol(), atom.GetIsotope(), atom.GetFormalCharge(), atom.GetAtomMapNum(),
               int(atom.GetChiralTag()), atom.GetIsAromatic()) for atom in molecule.GetAtoms()),
        tuple((bond.GetBeginAtomIdx(), bond.GetEndAtomIdx(), str(bond.GetBondType()),
               int(bond.GetStereo()), tuple(bond.GetStereoAtoms())) for bond in molecule.GetBonds()),
    )


def _download(download, key):
    return next(call.args[1] for call in reversed(download.call_args_list) if call.kwargs.get("key") == key)


def test_local_search_leaves_inputs_and_assessment_unchanged_until_explicit_application():
    app = _assess("ClCC")
    previous = copy.deepcopy(app.session_state["results"])
    package = copy.deepcopy(app.session_state["evidence_package"])
    with patch("requests.get", side_effect=AssertionError("Local search must not transmit the query")) as network:
        report = _search(app, "aspirin")
    assert network.call_count == 0
    assert report["candidates"]
    assert app.text_area(key="smiles").value == "ClCC"
    assert app.text_input(key="compound_name_input").value == NAME
    assert app.session_state["results"] == previous
    assert app.session_state["evidence_package"] == package
    assert app.session_state["structure_input_origin"]["kind"] == "manual_smiles"
    candidate = copy.deepcopy(report["candidates"][0])
    with patch("streamlit.download_button", wraps=st.download_button) as download:
        app.button(key="structure_candidate_apply").click().run(timeout=30)
    assert not app.exception
    assert app.text_area(key="smiles").value == candidate["smiles"]
    assert app.text_input(key="compound_name_input").value == candidate["name"]
    result = app.session_state["results"]
    origin = app.session_state["assessment_structure_origin"]
    assert result["canonical_smiles"] == candidate["canonical_smiles"] != previous["canonical_smiles"]
    assert origin["kind"] == "search_candidate" and origin["candidate"] == candidate
    assert origin["project_id"] == PROJECT and origin["compound_name"] == candidate["name"]
    assert origin["input_sha256"] == hashlib.sha256(candidate["smiles"].encode()).hexdigest()
    assert origin["graph_fingerprint"] == result["structure_audit"]["graph_fingerprint"]
    assert origin["identity_verified"] is False and candidate["identity_verified"] is False
    assert candidate["source_verified"] is False
    assert app.session_state["evidence_package"]["structure_origin"] == origin
    assert app.session_state["structure_review_export"]["structure_origin"] == origin
    assert json.loads(_download(download, "structure_origin_download")) == origin
    bundle = json.loads(_download(download, "structure_review_download"))
    assert bundle["structure_origin"] == origin


def test_multiple_search_candidates_do_not_apply_the_first_record_or_relabel_a_selected_graph():
    app = _assess("ClCC")
    previous = copy.deepcopy(app.session_state["results"])
    query = "Synthetic ambiguous compound"
    records = [search_compounds(source, query_type="smiles")["candidates"][0]
               for source in ("CCO", "CCN")]
    for number, candidate in enumerate(records, 1):
        candidate.update(name=f"Synthetic candidate {number}", label=f"Synthetic candidate {number}", query=query,
                         query_type="name", source="Synthetic provider fixture (unverified)")
    report = {"schema": "compound-structure-search.v1", "lookup_review_version": LOOKUP_REVIEW_VERSION, "status": "completed", "query": query,
              "query_type": "name", "candidates": records, "lookup_attempts": [], "uncertainty": [],
              "requires_selection": True}
    with patch("core.identity.search_compounds", return_value=report) as search:
        _search(app, query)
    search.assert_called_once_with(query, query_type="name", allow_external=False)
    assert app.session_state["results"] == previous
    app.selectbox(key="structure_search_candidate:" + _query_digest(query)).set_value(1).run(timeout=30)
    assert not app.exception and app.session_state["results"] == previous
    app.button(key="structure_candidate_apply").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["results"]["canonical_smiles"] == "CCN"
    origin = app.session_state["assessment_structure_origin"]
    assert origin["candidate"] == records[1] and origin["candidate"] != records[0]
    assert app.session_state["assessment_compound_name"] == "Synthetic candidate 2"
    assert origin["identity_verified"] is False


def test_external_consent_and_cached_candidates_are_bound_to_exact_query_type_and_project():
    app = _start()
    query = "Synthetic private query"
    app.text_input(key="structure_search_query").set_value(query).run(timeout=30)
    assert not _consent(app, query).value
    _consent(app, query).check().run(timeout=30)
    report = {"schema": "compound-structure-search.v1", "lookup_review_version": LOOKUP_REVIEW_VERSION, "status": "no_results", "candidates": [],
              "lookup_attempts": [], "uncertainty": []}
    with patch("core.identity.search_compounds", return_value=report) as search:
        app.button(key="sar_name_lookup").click().run(timeout=30)
    search.assert_called_once_with(query, query_type="name", allow_external=True)
    app.text_input(key="structure_search_query").set_value(query + " changed").run(timeout=30)
    assert not _consent(app, query + " changed").value
    app.selectbox(key="structure_search_type").set_value("cid").run(timeout=30)
    assert not _consent(app, query + " changed", "cid").value
    assert app.session_state["results"] is None
    _search(app, "aspirin", query_type="name")
    assert any(button.key == "structure_candidate_apply" for button in app.button)
    app.text_input(key='main_project_id').set_value(PROJECT + "-OTHER").run(timeout=30)
    assert not app.exception
    assert not any(button.key == "structure_candidate_apply" for button in app.button)
    assert app.session_state["results"] is None


def test_smiles_search_is_local_and_cannot_be_applied_with_a_conflicting_candidate_graph_record():
    app = _start()
    with patch("requests.get", side_effect=AssertionError("SMILES search must remain local")) as network:
        report = _search(app, "ClCC", query_type="smiles")
    assert network.call_count == 0
    assert _consent(app, "ClCC", "smiles").disabled
    corrupt = copy.deepcopy(report)
    corrupt["candidates"][0]["canonical_smiles"] = "CCO"
    app.session_state["structure_search_report"] = corrupt
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] is None
    assert not any(button.key == "structure_candidate_apply" for button in app.button)
    assert any("선택을 보류" in item.value for item in app.warning)


def test_same_event_query_edit_cannot_apply_the_stale_candidate_button():
    app = _start()
    _search(app, "aspirin")
    assert any(button.key == "structure_candidate_apply" for button in app.button)
    app.text_input(key="structure_search_query").set_value("caffeine")
    app.button(key="structure_candidate_apply").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] is None
    assert app.text_area(key="smiles").value == ""
    assert not any(button.key == "structure_candidate_apply" for button in app.button)


@pytest.mark.parametrize("source,edited", [
    ("C[C@H](O)F", "C[C@@H](O)F"),
    ("CCO", "[13CH3]CO"),
    ("[Na+].[Cl-]", "[K+].[Cl-]"),
])
def test_manual_graph_edits_clear_current_source_without_rewriting_selected_snapshot_origin(source, edited):
    app = _start()
    candidate = _apply_direct_structure(app, source)
    result = copy.deepcopy(app.session_state["results"])
    package = copy.deepcopy(app.session_state["evidence_package"])
    origin = copy.deepcopy(app.session_state["assessment_structure_origin"])
    app.text_area(key="smiles").set_value(edited).run(timeout=30)
    assert not app.exception
    assert app.session_state["identity"] == {} and app.session_state["structure_input_origin"] is None
    assert app.session_state["results"] == result
    assert app.session_state["evidence_package"] == package
    assert app.session_state["assessment_structure_origin"] == origin
    assert app.session_state["structure_review_export"]["structure_origin"] == origin
    assert origin["candidate"] == candidate
    assert any("마지막 분석 스냅샷" in item.value for item in app.warning)
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"]["structural_context"]["package"] == {}


def test_reanalysis_after_a_manual_equivalent_smiles_edit_records_manual_origin_instead_of_reusing_search_source():
    app = _start()
    _apply_direct_structure(app, "ClCC")
    previous = copy.deepcopy(app.session_state["assessment_structure_origin"])
    assert app.text_area(key="smiles").value == "CCCl"
    app.text_area(key="smiles").set_value("ClCC").run(timeout=30)
    assert not app.exception
    assert app.session_state["identity"] == {} and app.session_state["structure_input_origin"] is None
    assert app.session_state["assessment_structure_origin"] == previous
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    origin = app.session_state["assessment_structure_origin"]
    assert origin["kind"] == "manual_smiles" and origin["candidate"] is None
    assert origin["canonical_smiles"] == previous["canonical_smiles"] == "CCCl"
    assert origin["input_sha256"] == hashlib.sha256(b"ClCC").hexdigest() != previous["input_sha256"]
    assert app.session_state["evidence_export"]["structure_origin"] == origin


def test_a_curated_drug_name_with_unrelated_manual_structure_is_only_manual_input_origin():
    app = _assess("ClCC", name="Atorvastatin")
    origin = app.session_state["assessment_structure_origin"]
    assert origin["kind"] == "manual_smiles" and origin["candidate"] is None
    assert origin["identity_verified"] is False and app.session_state["identity"] == {}
    assert origin["canonical_smiles"] == "CCCl"
    assert app.session_state["evidence_export"]["structure_origin"] == origin


def test_descriptive_amine_selection_does_not_replace_or_merge_the_trusted_sar_atoms():
    from presentation import molecule

    app = _assess("ClCCN")
    before = copy.deepcopy(app.session_state["results"])
    package = copy.deepcopy(app.session_state["evidence_package"])
    trusted = copy.deepcopy(app.session_state["structure_review_export"]["trusted_highlight_atoms"])
    assert before["screening_inventory"]["rule_count"] == 20
    assert {row["alert"]: row["matched_atoms"] for row in before["expert_alerts"]} == {
        "Alkyl Halide / Acyl Halide": [[2, 3]],
        "Beta-Haloethyl Amine": [[0, 1, 2, 3]],
    }
    assert trusted == [0, 1, 2, 3]
    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=30)
        app.selectbox(key="functional_group_selection").set_value("amine").run(timeout=30)
    assert not app.exception
    review = app.session_state["structure_review_export"]
    assert review["display_layer"]["selected_ids"] == ["amine"]
    assert review["display_layer"]["displayed_atoms"] == [0]
    assert review["trusted_highlight_atoms"] == trusted and review["highlighting_status"] == "displayed"
    assert app.session_state["results"] == before and app.session_state["evidence_package"] == package
    calls = [call for call in drawing.call_args_list if call.kwargs.get("highlight_role") == "descriptive_functional_groups"]
    expected, _ = canonical_molecule_from_smiles("NCCCl")
    assert calls and _indexed_graph(calls[-1].args[0]) == _indexed_graph(expected)
    assert calls[-1].kwargs["highlight_atoms"] == [0]
    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        app.segmented_control(key="structure_overlay_mode").set_value("규칙 신호").run(timeout=30)
    assert not app.exception
    assert app.session_state["structure_review_export"]["display_layer"]["displayed_atoms"] == trusted
    parent_draws = [call for call in drawing.call_args_list
                    if Chem.MolToSmiles(call.args[0], isomericSmiles=True) == before["canonical_smiles"]]
    assert parent_draws and parent_draws[-1].kwargs["highlight_atoms"] == trusted
    assert app.session_state["results"] == before and app.session_state["evidence_package"] == package


def test_a_new_assessment_cannot_reuse_selected_group_atoms_from_the_previous_graph():
    app = _assess()
    app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=30)
    app.selectbox(key="functional_group_selection").set_value("phenol").run(timeout=30)
    old = copy.deepcopy(app.session_state["structure_review_export"])
    assert old["display_layer"]["selected_ids"] == ["phenol"]
    app.text_area(key="smiles").set_value("N#CC")
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    review = app.session_state["structure_review_export"]
    assert review["assessment_canonical_smiles"] == "CC#N"
    assert review["functional_groups"]["graph_fingerprint"] != old["functional_groups"]["graph_fingerprint"]
    assert review["display_layer"]["selected_ids"] == ["nitrile"]
    assert review["display_layer"]["displayed_atoms"] == [1, 2]
    assert app.selectbox(key="functional_group_selection").value != "phenol"
    assert all(index < 3 for index in review["display_layer"]["displayed_atoms"])


def _evaluated_review(app):
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    document = extract_document(b"Synthetic source-linked model for annotation state regression.", "synthetic-model-context.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-EXPLORER", category="AI model", field_path="ai_model.model_name",
        label_ko="Synthetic model context", proposed_value="Synthetic source-linked model", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5, review_status="승인",
        evidence_kind="context", extracted_value="Synthetic source-linked model",
    )
    app.session_state["ntr_docs"] = [document]
    app.session_state["ntr_assertions"] = [assertion]
    app.run(timeout=30)
    next(button for button in app.button if str(button.key).startswith('ntr_evaluate:')).click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"]["result"] is not None
    saved = {
        "documents": [item.to_dict() for item in app.session_state["ntr_docs"]],
        "assertions": [item.to_dict() for item in app.session_state["ntr_assertions"]],
        "evaluation": copy.deepcopy(app.session_state["ntr_evaluation_state"]),
        "review": copy.deepcopy(app.session_state["ntr_review_export"]),
    }
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=30)
    assert not app.exception
    return saved


def test_descriptive_group_selection_changes_only_real_svg_annotations_and_preserves_review_and_be_state():
    from presentation import molecule

    app = _assess()
    review_state = _evaluated_review(app)
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=30)
    app.button(key='be_calculate').click().run(timeout=30)
    assert not app.exception
    be_result = copy.deepcopy(app.session_state["be_result"].to_dict())
    be_export = copy.deepcopy(app.session_state["be_export"])
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=30)
    before = copy.deepcopy(app.session_state["results"])
    package = copy.deepcopy(app.session_state["evidence_package"])
    assert app.segmented_control(key="structure_overlay_mode").value == "규칙 신호"
    assert before["expert_alerts"] == []
    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        with patch("streamlit.download_button", wraps=st.download_button) as download:
            app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=30)
            app.selectbox(key="functional_group_selection").set_value("phenol").run(timeout=30)
    assert not app.exception
    review = app.session_state["structure_review_export"]
    report = review["functional_groups"]
    groups = {group["id"]: group for group in report["groups"]}
    assert groups["phenol"]["match_count"] == groups["amide"]["match_count"] == 1
    assert groups["alcohol"]["match_count"] == groups["amine"]["match_count"] == 0
    selected = sorted({index for match in groups["phenol"]["matched_atoms"] for index in match})
    assert selected and review["display_layer"]["selected_ids"] == ["phenol"]
    assert review["display_layer"]["displayed_atoms"] == review["display_layer"]["highlight_atoms"] == selected
    assert review["trusted_highlight_atoms"] == [] and review["highlighting_status"] == "no_matches"
    assert report["canonical_smiles"] == before["canonical_smiles"]
    assert report["graph_fingerprint"] == before["structure_audit"]["graph_fingerprint"]
    expected, _ = canonical_molecule_from_smiles(before["canonical_smiles"])
    parent_draws = [call for call in drawing.call_args_list
                    if call.kwargs.get("highlight_role") == "descriptive_functional_groups"]
    assert parent_draws
    assert _indexed_graph(parent_draws[-1].args[0]) == _indexed_graph(expected)
    assert parent_draws[-1].kwargs["highlight_atoms"] == selected
    svg = ET.fromstring(_download(download, "parent_structure_svg"))
    description = svg.find("{http://www.w3.org/2000/svg}desc").text
    assert "Descriptive functional-group annotations; not toxicology rule alerts." in description
    assert {item.get("class") for item in svg.iter() if item.tag.endswith("ellipse")} == {f"atom-{index}" for index in selected}
    assert any("독성 신호·위험도 아님" in item.value for item in app.caption)
    assert app.session_state["results"] == before and app.session_state["evidence_package"] == package
    assert app.session_state["evidence_export"]["assessment"] == before
    exported_review = json.loads(_download(download, "structure_review_download"))
    assert exported_review["display_layer"] == review["display_layer"]
    assert exported_review["functional_groups"] == report
    app.segmented_control(key="structure_overlay_mode").set_value("규칙 신호").run(timeout=30)
    assert not app.exception
    assert app.session_state["structure_review_export"]["display_layer"]["displayed_atoms"] == []
    assert app.session_state["results"] == before and app.session_state["evidence_package"] == package
    assert app.session_state["be_result"].to_dict() == be_result and app.session_state["be_export"] == be_export
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == review_state["documents"]
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == review_state["assertions"]
    assert app.session_state["ntr_evaluation_state"] == review_state["evaluation"]
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"] == review_state["review"]
