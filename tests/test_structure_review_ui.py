"""Technical structure UI checks; no identity or toxicity validation claims."""
import copy
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from rdkit import Chem
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.structure import AUDIT_VERSION, PARSER_POLICY_VERSION, STRUCTURE_AUDIT_SCHEMA


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PROJECT = "SYNTHETIC-STRUCTURE-REVIEW"
NAME = "Synthetic structure audit fixture"


def _start():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    return app


def _assess(smiles, app=None):
    app = _start() if app is None else app
    app.text_input(key='main_project_id').set_value(PROJECT)
    app.text_input(key="compound_name_input").set_value(NAME)
    app.text_area(key="smiles").set_value(smiles)
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    return app


def _ordered_graph(mol):
    return (
        tuple((atom.GetSymbol(), atom.GetIsotope(), atom.GetFormalCharge(), atom.GetAtomMapNum(),
               int(atom.GetChiralTag())) for atom in mol.GetAtoms()),
        tuple((bond.GetBeginAtomIdx(), bond.GetEndAtomIdx(), str(bond.GetBondType()),
               int(bond.GetStereo())) for bond in mol.GetBonds()),
    )


def _strict_rdkit_molecule(source):
    params = Chem.SmilesParserParams()
    params.parseName, params.allowCXSMILES, params.removeHs = False, False, False
    mol = Chem.MolFromSmiles(source.strip(), params)
    canonical = Chem.MolToSmiles(mol, isomericSmiles=True)
    return Chem.MolFromSmiles(canonical, params), canonical


def _draws_for_graph(drawing, canonical):
    # Independent catalogue/comparison close-ups also use the real renderer.
    calls = [call for call in drawing.call_args_list
             if Chem.MolToSmiles(call.args[0], isomericSmiles=True) == canonical]
    assert calls, "The inspected assessment graph was not drawn"
    return calls


def _json_download(download, *, key=None, key_prefix=None):
    calls = [call for call in download.call_args_list
             if (key is not None and call.kwargs.get("key") == key)
             or (key_prefix is not None and str(call.kwargs.get("key", "")).startswith(key_prefix))]
    assert calls
    return json.loads(calls[-1].args[1]), calls[-1]


@pytest.mark.parametrize("source,fragments,isotopes,defined,unspecified", [
    (" \nClCC\t ", 1, 0, 0, 0),
    ("c1ccccc1", 1, 0, 0, 0),
    ("[13CH3]CO", 1, 1, 0, 0),
    ("C[C@H](F)Cl", 1, 0, 1, 0),
    ("F/C=C/F", 1, 0, 1, 0),
    ("[Na+].[Cl-]", 2, 0, 0, 0),
    ("[H:3][C@](F)(Cl)Br", 1, 0, 1, 0),
    ("CC(F)Cl", 1, 0, 0, 1),
])
def test_standard_graph_details_survive_assessment_and_actual_svg_rendering(source, fragments, isotopes, defined, unspecified):
    from presentation import molecule

    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        app = _assess(source)
    result = app.session_state["results"]
    assert result["status"] != "error"
    audit = result["structure_audit"]
    expected, canonical = _strict_rdkit_molecule(source)
    assert audit["status"] == "passed" and result["canonical_smiles"] == canonical
    assert audit["input_smiles"] == source
    assert audit["input_sha256"] == hashlib.sha256(source.encode()).hexdigest()
    assert audit["graph_fingerprint"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert audit["summary"]["atom_count"] == expected.GetNumAtoms()
    assert audit["summary"]["bond_count"] == expected.GetNumBonds()
    assert audit["summary"]["fragment_count"] == fragments
    assert audit["summary"]["isotope_atom_count"] == isotopes
    assert audit["summary"]["defined_stereo_count"] == defined
    assert audit["summary"]["unspecified_stereo_count"] == unspecified
    assert audit["identity_verified"] is False and audit["biological_validity_established"] is False
    parent_draws = _draws_for_graph(drawing, canonical)
    assert all(_ordered_graph(call.args[0]) == _ordered_graph(expected) for call in parent_draws)
    if ":3" in source:
        assert any(atom.GetAtomicNum() == 1 and atom.GetAtomMapNum() == 3 for atom in parent_draws[-1].args[0].GetAtoms())
    if fragments == 2:
        assert sorted(fragment["formal_charge"] for fragment in audit["fragments"]) == [-1, 1]
    if unspecified:
        assert any("미지정 입체 요소" in item.value for item in app.warning)
    review = app.session_state["structure_review_export"]
    assert review["structure_audit"] == audit
    assert review["rule_atom_audit"]["status"] == "passed"
    assert review["display_canonical_smiles"] == review["assessment_canonical_smiles"] == canonical
    assert review["context"] == {"project_id": PROJECT, "compound_name": NAME, "daily_dose_mg": 10.0}
    assert review["raw_assessment_preserved"] is True
    assert not app.success


@pytest.mark.parametrize("source", ["CCO ethanol", "CCO |$C;C;O$|", "C[*:1]", "N->[Cu+2]"])
def test_unsupported_structure_is_an_error_without_completed_zero_match_or_negative_finding(source):
    app = _assess(source)
    result = app.session_state["results"]
    assert result["status"] == "error"
    assert result["structure_audit"]["status"] == "failed"
    assert result["structure_audit"]["input_smiles"] == source
    assert result["structure_audit"]["canonical_smiles"] is None
    assert result["structure_audit"]["summary"] == {}
    assert result["screening_inventory"]["executed_rule_count"] == 0
    assert all(row["match_count"] is None for row in result["screening_inventory"]["rules"])
    assert result["rule_atom_audit"]["trusted_highlight_atoms"] is None
    assert result["alerts"] == [] and result["class"] == "Not assigned (expert review required)"
    assert any(result["message"] in item.value for item in app.error)
    assert app.session_state["structure_review_export"]["highlighting_status"] == "withheld"
    assert not any(item.key == "parent_structure_svg" for item in app.get("download_button"))
    assert not app.success


def test_structure_downloads_contain_actual_versions_hashes_and_unmodified_audit_records():
    with patch("presentation.structure_visuals.st.download_button", wraps=st.download_button) as download:
        app = _assess("ClCC")
    result = copy.deepcopy(app.session_state["results"])
    review = copy.deepcopy(app.session_state["structure_review_export"])
    audit, call = _json_download(download, key_prefix="structure_audit_download:parent:structure:")
    assert audit == result["structure_audit"] == review["structure_audit"]
    assert audit["schema"] == STRUCTURE_AUDIT_SCHEMA
    assert audit["audit_version"] == AUDIT_VERSION
    assert audit["parser_policy_version"] == PARSER_POLICY_VERSION
    assert audit["rdkit_version"]
    assert audit["input_sha256"] == hashlib.sha256(b"ClCC").hexdigest()
    assert audit["graph_fingerprint"] == hashlib.sha256(b"CCCl").hexdigest()
    assert hashlib.sha256(call.args[1].encode()).hexdigest()[:16] in call.kwargs["key"]
    rules, _ = _json_download(download, key_prefix="structure_audit_download:parent:rules:")
    assert rules == review["rule_atom_audit"]
    bundle, _ = _json_download(download, key="structure_review_download")
    assert bundle == review
    assert app.session_state["evidence_export"]["structure_review"] == review
    assert app.session_state["evidence_export"]["assessment"] == result
    assert "structure_review" not in app.session_state["evidence_package"]
    app.toggle(key="structure_atom_indices").set_value(True).run(timeout=30)
    assert not app.exception
    assert app.session_state["structure_review_export"] == review
    assert app.session_state["results"] == result
    app.button(key="structure_expand").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["structure_review_export"] == review
    assert app.session_state["results"] == result


@pytest.mark.parametrize("mutation", ["out_of_range", "wrong_in_range", "count_mismatch"])
def test_corrupt_stored_rule_maps_withhold_highlights_warn_and_export_fresh_failure(mutation):
    from presentation import molecule

    app = _assess("ClCC")
    corrupt = copy.deepcopy(app.session_state["results"])
    row = next(item for item in corrupt["screening_inventory"]["rules"] if item["rule_name"] == "Alkyl Halide / Acyl Halide")
    if mutation == "count_mismatch":
        row["match_count"] = 7
    else:
        indices = [99, 100] if mutation == "out_of_range" else [0, 1]
        row["matched_atoms"] = [indices]
        corrupt["expert_alerts"][0]["matched_atoms"] = [indices]
    # Retain the old cached 'passed' audit: the UI must recheck actual records.
    assert corrupt["rule_atom_audit"]["status"] == "passed"
    package = copy.deepcopy(app.session_state["evidence_package"])
    package["assessment"] = copy.deepcopy(corrupt)
    stored_narrative = package["narrative"]
    assert "Fresh stored-rule atom consistency: passed" in stored_narrative
    original_package = copy.deepcopy(package)
    app.session_state["results"] = corrupt
    app.session_state["evidence_package"] = package
    before = copy.deepcopy(corrupt)
    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        app.run(timeout=30)
    assert not app.exception
    assert all(not call.kwargs["highlight_atoms"] for call in _draws_for_graph(drawing, corrupt["canonical_smiles"]))
    review = app.session_state["structure_review_export"]
    assert review["highlighting_status"] == "withheld"
    assert review["trusted_highlight_atoms"] is None
    assert review["rule_atom_audit"]["status"] == "failed"
    assert any("강조를 보류" in item.value for item in app.warning)
    assert app.session_state["results"] == before
    assert app.session_state["evidence_package"] == original_package
    exported = app.session_state["evidence_export"]
    assert exported["assessment"] == before
    assert exported["structure_review"] == review
    assert exported["stored_narrative"] == stored_narrative
    assert exported["narrative"] != stored_narrative
    assert "Fresh stored-rule atom consistency: failed" in exported["narrative"]
    assert "Stored findings are not a fresh verified rule claim; reassessment is required." in exported["narrative"]
    assert next(item for item in app.text_area if str(item.key).startswith('narrative_preview:')).value == exported["narrative"]
    assert review["raw_assessment_preserved"] is True
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"]["structural_context"]["package"] == {}


def test_conflicting_raw_audit_graph_is_not_overlaid_with_another_assessed_graphs_indices():
    from presentation import molecule

    app = _assess("ClCC")
    corrupt = copy.deepcopy(app.session_state["results"])
    corrupt["structure_audit"]["input_smiles"] = "N#CC"
    package = copy.deepcopy(app.session_state["evidence_package"])
    package["assessment"] = copy.deepcopy(corrupt)
    app.session_state["results"] = corrupt
    app.session_state["evidence_package"] = package
    with patch.object(molecule, "render_molecule_svg", wraps=molecule.render_molecule_svg) as drawing:
        app.run(timeout=30)
    assert not app.exception
    review = app.session_state["structure_review_export"]
    assert all(not call.kwargs["highlight_atoms"] for call in _draws_for_graph(drawing, review["display_canonical_smiles"]))
    assert review["display_canonical_smiles"] == "CC#N"
    assert review["assessment_canonical_smiles"] == "CCCl"
    assert review["highlighting_status"] == "withheld" and review["trusted_highlight_atoms"] is None
    assert review["rule_atom_audit"]["status"] == "failed"
    assert app.session_state["results"] == corrupt
    assert app.session_state["evidence_export"]["structure_review"] == review


@pytest.mark.parametrize("edited", ["ClCC changed-name", "ClCC |$Cl;C;C$|"])
def test_unsupported_same_prefix_edit_keeps_old_snapshot_and_is_excluded_from_ntr(edited):
    app = _assess("ClCC")
    before = copy.deepcopy(app.session_state["results"])
    old_audit = copy.deepcopy(app.session_state["structure_review_export"]["structure_audit"])
    app.text_area(key="smiles").set_value(edited).run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] == before
    assert app.session_state["structure_review_export"]["structure_audit"] == old_audit
    assert any("마지막 분석 스냅샷" in item.value for item in app.warning)
    app.button(key="sar_open_evidence_review").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["ntr_review_export"]["structural_context"]["package"] == {}
    assert app.session_state["results"] == before


def test_explicit_rejected_assessment_replaces_old_audit_without_exposing_old_package_export():
    app = _assess("ClCC")
    old_hash = app.session_state["structure_review_export"]["structure_audit"]["graph_fingerprint"]
    app.text_area(key="smiles").set_value("ClCC trailing-name")
    app.button(key='sar_run_assessment').click().run(timeout=30)
    assert not app.exception
    review = app.session_state["structure_review_export"]
    assert app.session_state["results"]["status"] == "error"
    assert review["structure_audit"]["status"] == "failed"
    assert review["structure_audit"]["graph_fingerprint"] is None
    assert review["structure_audit"]["graph_fingerprint"] != old_hash
    assert app.session_state["evidence_export"] is None
    assert not any(item.proto.label == "근거 패키지 JSON" for item in app.get("download_button"))
