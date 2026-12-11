"""Form-specific material facts retain source scope and honest polymer models."""
from copy import deepcopy
from xml.etree import ElementTree as ET

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors

from core.excipient_materials import FACTORS, load_material_profiles, profile_fingerprint, structure_view, validate_material_profile
from core.excipients import build_review_export, load_catalogue, search_excipients
from presentation.excipient_materials import mass_text, structure_svg

BASE_IDS = (
    "lactose", "microcrystalline-cellulose", "dibasic-calcium-phosphate-dihydrate", "starch",
    "magnesium-stearate", "sodium-stearyl-fumarate", "polyethylene-glycol-4000-6000",
    "sodium-lauryl-sulfate", "sodium-starch-glycolate", "croscarmellose-sodium", "crospovidone",
    "polyvinylpyrrolidone", "hydroxypropyl-methylcellulose", "methylcellulose", "pregelatinized-starch",
)
IDS = tuple(load_material_profiles())


@pytest.mark.parametrize("identifier", IDS)
def test_every_material_has_sourced_properties_and_six_condition_specific_factors(identifier):
    profile = load_material_profiles()[identifier]
    assert validate_material_profile(profile) == []
    assert len(profile["physicochemical"]) >= 4
    assert {item["factor"] for item in profile["vulnerabilities"]} == set(FACTORS)
    for item in profile["vulnerabilities"]:
        assert item["status"] in {"sensitive", "conditional", "not_established"}
        if item["status"] != "not_established":
            assert item["source_ids"]
    for index, variant in enumerate(profile["identity_variants"]):
        view = structure_view(profile, index)
        assert view["caption"]["ko"] and view["caption"]["en"]
        assert view["source_ids"]
        if not view.get("smiles"):
            assert profile["structure"]["kind"] != "discrete"
            assert view["scope"] != "reference_chemical_species"
            continue
        svg = structure_svg(view)
        assert svg is not None
        assert ET.fromstring(svg).get("role") == "img"
        mol = Chem.MolFromSmiles(view["smiles"])
        assert mol is not None
        if profile["structure"]["kind"] == "polymer":
            assert view["scope"] != "reference_chemical_species"
        elif view["scope"] == "reference_chemical_species" and variant["molecular_weight"]["value"] is not None:
            # Source formula weights are rounded using different atomic weights.
            assert abs(Descriptors.MolWt(mol) / variant.get("graph_formula_units", 1)
                       - variant["molecular_weight"]["value"]) < 0.2


def test_polymer_mass_does_not_use_repeat_or_backbone_fragment_mass():
    profiles = load_material_profiles()
    for identifier, profile in profiles.items():
        if profile["structure"]["kind"] == "polymer":
            base = profile["identity_variants"][0]
            assert base["molecular_weight"]["value"] is None
            assert "고정값 없음" == mass_text(base)
    pvp = profiles["polyvinylpyrrolidone"]
    k30 = next(item for item in pvp["identity_variants"] if item["name"]["en"] == "Kollidon 30")
    assert k30["molecular_weight"]["range_min"] == 38000
    assert k30["molecular_weight"]["range_max"] == 56000
    assert "SEC/MALLS" in k30["molecular_weight"]["statistic"]
    assert mass_text(k30) == "38,000–56,000 g/mol"


def test_hydration_and_polymer_grade_masses_remain_distinct():
    profiles = load_material_profiles()
    lactose = profiles["lactose"]["identity_variants"]
    assert [item["molecular_weight"]["value"] for item in lactose] == [360.31, 342.30]
    dcp = profiles["dibasic-calcium-phosphate-dihydrate"]["identity_variants"]
    assert [item["molecular_weight"]["value"] for item in dcp] == [172.09, 136.06]
    peg = profiles["polyethylene-glycol-4000-6000"]["identity_variants"]
    assert [item["molecular_weight"]["value"] for item in peg] == [None, 4000, 6000]


def test_substituted_cyclodextrin_average_is_not_the_parent_fragment_mass():
    profile = load_material_profiles()["hydroxypropyl-beta-cyclodextrin"]
    for index, variant in enumerate(profile["identity_variants"]):
        view = structure_view(profile, index)
        assert view["scope"] == "parent_backbone_fragment"
        assert "omitted" in view["caption"]["en"] or "not" in view["caption"]["en"]
    assert [variant["molecular_weight"]["value"] for variant in profile["identity_variants"]] == [None, 1390, 1500]


def test_reference_fingerprints_and_export_include_material_sources_without_rebinding_book():
    catalogue = load_catalogue()
    record = next(item for item in catalogue["records"] if item["id"] == "methylcellulose")
    export = build_review_export("P-MATERIAL", [record["id"]], {}, "", {})
    assert export["source"]["id"] == "gibson-2009"
    assert export["source"]["pages"] == 559
    assert export["material_profile_schema"] == "excipient-material-profiles.v1"
    included = export["reference_records"][0]
    assert included["material_profile_fingerprint"] == profile_fingerprint(included["material_profile"])
    assert included["material_profile"]["sources"]
    changed = deepcopy(included["material_profile"])
    changed["storage"]["ko"] += " changed"
    assert profile_fingerprint(changed) != included["material_profile_fingerprint"]
    assert any(item["id"] == "microcrystalline-cellulose" for item in search_excipients("VIVAPUR"))


def test_catalogue_and_material_profile_identifiers_have_exact_coverage():
    profiles = set(load_material_profiles())
    assert set(BASE_IDS) <= profiles
    assert {record["id"] for record in load_catalogue()["records"]} == profiles
