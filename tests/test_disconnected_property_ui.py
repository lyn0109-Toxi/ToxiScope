"""Disconnected structures retain their graph while cLogP is withheld."""
import ast
from copy import deepcopy
import json
from pathlib import Path

import pytest
from rdkit.Chem import Descriptors, Lipinski
from streamlit.testing.v1 import AppTest

from core.impurities import build_impurity_inventory
from core.nora_digest import build_nora_digest
from core.pharmacopoeia import build_pharmacopoeial_review
from core.qsar import assess_mutagenicity
from core.structure import canonical_molecule_from_smiles


ROOT = Path(__file__).resolve().parents[1]


def _profile(smiles):
    # Execute the production helper without executing Streamlit's app entrypoint.
    tree = ast.parse((ROOT / "toxiscope_app.py").read_text())
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and node.name == "build_structure_profile")
    namespace = {"RDKIT_AVAILABLE": True, "Descriptors": Descriptors, "Lipinski": Lipinski,
                 "canonical_molecule_from_smiles": canonical_molecule_from_smiles}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "toxiscope_app.py", "exec"), namespace)
    return namespace["build_structure_profile"](smiles)


@pytest.mark.parametrize("smiles", ["[Na+].[Cl-]", "CCO.CN", "CC(=O)[O-].[Na+]"])
def test_profile_and_nora_json_keep_withheld_clogp_null_without_selecting_a_parent(smiles):
    profile = _profile(smiles)
    mol, audit = canonical_molecule_from_smiles(smiles)
    assert profile["logp"] is None
    assert profile["molecular_weight"] == round(Descriptors.MolWt(mol), 2)
    assert profile["tpsa"] == round(Descriptors.TPSA(mol), 2)
    assert profile["heavy_atoms"] == mol.GetNumHeavyAtoms()
    assert profile["canonical_smiles"] == audit["canonical_smiles"]
    assert profile["property_scope"] == {
        "basis": "whole_preserved_input_graph", "fragment_count": 2,
        "individual_component_or_active_parent_selected": False,
        "composition_established": False,
        "logp_status": "withheld_disconnected_graph",
        "logp_reason": "No mixture/salt partition model is established for the disconnected input graph.",
    }
    result = assess_mutagenicity(smiles)
    inventory = build_impurity_inventory(build_pharmacopoeial_review("Synthetic disconnected graph", smiles))
    scientific_before = deepcopy((result, inventory))
    report = build_nora_digest("Synthetic disconnected graph", result, inventory, structure_profile=profile)
    assert report["compression"]["originals_preserved"] is True
    assert report["originals"]["structure_profile"]["logp"] is None
    assert report["originals"]["structure_profile"]["property_scope"] == profile["property_scope"]
    assert "mol" not in report["originals"]["structure_profile"]
    exported = json.loads(json.dumps(report, allow_nan=False))
    assert exported["originals"]["structure_profile"]["logp"] is None
    assert (result, inventory) == scientific_before


def test_single_connected_profile_keeps_existing_descriptor_values():
    source = "CC(=O)Nc1ccc(O)cc1"
    profile = _profile(source)
    mol, _ = canonical_molecule_from_smiles(source)
    assert profile["logp"] == round(Descriptors.MolLogP(mol), 2)
    assert profile["tpsa"] == round(Descriptors.TPSA(mol), 2)
    assert profile["molecular_weight"] == round(Descriptors.MolWt(mol), 2)
    assert profile["property_scope"]["logp_status"] == "available"


@pytest.mark.parametrize("locale,source", [("ko", "[Na+].[Cl-]"), ("en", "CCO.CN")])
def test_app_property_panel_withholds_clogp_and_preserves_the_scientific_snapshot(locale, source):
    app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=45)
    assert not app.exception
    app.radio(key="ui_language").set_value(locale).run(timeout=45)
    app.text_input(key="main_project_id").set_value("SYNTHETIC-DISCONNECTED-PROPERTIES")
    app.text_input(key="compound_name_input").set_value("Synthetic disconnected graph")
    app.text_area(key="smiles").set_value(source)
    app.button(key="sar_run_assessment").click().run(timeout=45)
    assert not app.exception
    metric = next(item for item in app.metric if item.label == "cLogP")
    assert metric.value == "—"
    assert any(("다단편 입력의 cLogP는 보류" if locale == "ko" else "cLogP is withheld for this disconnected input") in item.value
               for item in app.warning)
    result = deepcopy(app.session_state["results"])
    package = deepcopy(app.session_state["evidence_package"])
    assert result["structure_audit"]["summary"]["fragment_count"] == 2
    assert result["canonical_smiles"] == canonical_molecule_from_smiles(source)[1]["canonical_smiles"]
    app.selectbox(key="sar-properties:metric").set_value("logp").run(timeout=45)
    assert not app.exception
    assert not any("logp" in item.proto.alt for item in [*app.get("vega_lite_chart"), *app.get("arrow_vega_lite_chart")])
    assert app.session_state["results"] == result
    assert app.session_state["evidence_package"] == package
    json.dumps(app.session_state["structure_review_export"], allow_nan=False)
    app.selectbox(key="sar-properties:metric").set_value("tpsa").run(timeout=45)
    assert not app.exception
    assert any("tpsa" in item.proto.alt for item in [*app.get("vega_lite_chart"), *app.get("arrow_vega_lite_chart")])
    assert app.session_state["results"] == result
    assert app.session_state["evidence_package"] == package
