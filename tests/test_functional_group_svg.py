"""Layer styling keeps descriptive annotations distinct from rule overlays."""
from xml.etree import ElementTree as ET

import pytest
from rdkit import Chem

from presentation.molecule import render_molecule_svg, SVG_NAMESPACE


def test_descriptive_layer_has_a_distinct_color_and_download_metadata():
    mol = Chem.MolFromSmiles("CC(=O)Nc1ccc(O)cc1")
    ordinary = ET.fromstring(render_molecule_svg(mol, [1, 2]))
    functional = ET.fromstring(render_molecule_svg(mol, [1, 2], highlight_role="descriptive_functional_groups"))
    ns = "{" + SVG_NAMESPACE + "}"
    default_description = ordinary.find(ns + "desc").text
    functional_description = functional.find(ns + "desc").text
    assert "Descriptive functional-group annotations; not toxicology rule alerts" in functional_description
    assert "Descriptive functional-group" not in default_description
    assert "Isomeric SMILES: CC(=O)Nc1ccc(O)cc1" in functional_description
    assert "Highlighted submitted atom indices: 1, 2" in functional_description
    default_fill = ordinary.find(ns + "ellipse").get("style")
    functional_fill = functional.find(ns + "ellipse").get("style")
    assert default_fill != functional_fill


@pytest.mark.parametrize("role", ["risk", "", False, 1, [], {}])
def test_unknown_annotation_role_never_silently_uses_a_rule_color(role):
    assert render_molecule_svg(Chem.MolFromSmiles("CCO"), [2], highlight_role=role) is None
