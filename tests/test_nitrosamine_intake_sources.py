"""Curated-source transcription and identity checks, not toxicological validation.

Golden values below were separately read from current FDA tables and the EMA
Rev.14 workbook. Tests do not query a regulator or predict a permitted limit.
"""
from datetime import date
import json
import math
from pathlib import Path
from urllib.parse import urlparse

import pytest
from rdkit import Chem
from rdkit.Chem import Descriptors, rdMolDescriptors


DATA_PATH = Path(__file__).resolve().parents[1] / "core/data/nitrosamine_intake_sources.json"
DATA = json.loads(DATA_PATH.read_text())
RECORDS = DATA["records"]
EXPECTED = {
    "ndma": ("62-75-9", "CN(C)N=O", 96, None, "C2H6N2O", 74.08, 6124),
    "ndea": ("55-18-5", "CCN(CC)N=O", 26.5, None, "C4H10N2O", 102.14, 5921),
    "nmba": ("61445-55-4", "CN(CCCC(=O)O)N=O", 1500, 4, "C5H10N2O3", 146.14, 43659),
    "nmpa": ("614-00-6", "CN(c1ccccc1)N=O", 100, 2, "C7H8N2O", 136.15, 11957),
    "nipea": ("16339-04-1", "CCN(C(C)C)N=O", 400, 3, "C5H12N2O", 116.16, 27824),
    "ndipa": ("601-77-4", "CC(C)N(C(C)C)N=O", 1500, 5, "C6H14N2O", 130.19, 11758),
}
LEGACY_IDS = {
    f"{authority}-{compound}-lifetime-2026-12-31"
    for compound in EXPECTED for authority in ("fda", "ema")
}
LEGACY_RECORDS = [record for record in RECORDS if record.get("id") in LEGACY_IDS]


def canonical(smiles):
    mol = Chem.MolFromSmiles(smiles)
    assert mol is not None
    return Chem.MolToSmiles(mol, isomericSmiles=True)


def test_expanded_dataset_preserves_six_golden_compounds_and_twelve_authority_records():
    assert DATA["schema"] == "nitrosamine-intake-sources.v1"
    assert DATA["snapshot_date"] == "2026-12-31"
    assert DATA["record_count"] == len(RECORDS) >= 12
    assert DATA["unique_compound_count"] >= len(EXPECTED) == 6
    assert len({r["id"] for r in RECORDS}) == len(RECORDS)
    assert {record["id"] for record in LEGACY_RECORDS} == LEGACY_IDS
    assert len(LEGACY_RECORDS) == 12
    assert {(r["compound_id"], r["jurisdiction"]) for r in LEGACY_RECORDS} == {
        (compound, authority) for compound in EXPECTED for authority in ("FDA", "EMA")
    }


@pytest.mark.parametrize("record", LEGACY_RECORDS, ids=lambda r: r["id"])
def test_current_published_value_and_basis_are_transcribed_without_rederivation(record):
    cas, _, value, category, _, _, _ = EXPECTED[record["compound_id"]]
    assert record["cas"] == cas
    assert isinstance(record["ai_ng_day"], (int, float))
    assert not isinstance(record["ai_ng_day"], bool)
    assert math.isfinite(record["ai_ng_day"]) and record["ai_ng_day"] > 0
    assert record["ai_ng_day"] == value
    assert record["potency_category"] == category
    assert record["basis"] == ("compound_specific" if category is None else "cpca")
    assert record["intake_context"] == "lifetime_reference"
    assert record["limit_is_published_not_app_derived"] is True
    assert record["cpca_performed_by_app"] is False
    assert record["automatic_product_applicability_established"] is False
    assert record["original_toxicology_studies_independently_reviewed"] is False


@pytest.mark.parametrize("record", LEGACY_RECORDS, ids=lambda r: r["id"])
def test_cas_structure_formula_and_pubchem_property_identity_agree(record):
    cas, smiles, _, _, formula, mw, cid = EXPECTED[record["compound_id"]]
    assert canonical(record["smiles"]) == canonical(smiles)
    mol = Chem.MolFromSmiles(record["smiles"])
    assert len(Chem.GetMolFrags(mol)) == 1 and Chem.GetFormalCharge(mol) == 0
    assert not any(atom.GetIsotope() for atom in mol.GetAtoms())
    assert mol.HasSubstructMatch(Chem.MolFromSmarts("N-N=O"))
    assert rdMolDescriptors.CalcMolFormula(mol) == record["molecular_formula"] == formula
    assert record["molecular_weight_g_mol"] == mw
    assert abs(Descriptors.MolWt(mol) - mw) < 0.02
    assert record["pubchem_cid"] == cid
    digits = cas.replace("-", "")
    assert sum(int(value) * pos for pos, value in enumerate(reversed(digits[:-1]), 1)) % 10 == int(digits[-1])
    assert f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}" in record["identity_source_urls"]
    assert any(f"/compound/name/{cas}/property/" in url for url in record["identity_source_urls"])
    assert len(record["identity_response_sha256"]) == 64
    assert set(record["identity_response_sha256"]) <= set("0123456789abcdef")


@pytest.mark.parametrize("record", LEGACY_RECORDS, ids=lambda r: r["id"])
def test_each_limit_retains_current_authority_section_date_and_use_boundaries(record):
    snapshot = date.fromisoformat(DATA["snapshot_date"])
    assert date.fromisoformat(record["source_date"]) <= date.fromisoformat(record["retrieved_on"]) == snapshot
    host = urlparse(record["source_url"]).hostname
    assert host == ("www.fda.gov" if record["jurisdiction"] == "FDA" else "www.ema.europa.eu")
    assert record["source_url"] not in record["identity_source_urls"]
    assert all(urlparse(url).scheme == "https" for url in record["identity_source_urls"])
    assert len(record["limitations"]) >= 4
    assert all(isinstance(item, str) and item.strip() for item in record["limitations"])
    boundaries = " ".join(record["limitations"]).lower()
    assert "lifetime" in boundaries and "product" in boundaries
    assert "negative" in boundaries and "qsar" in boundaries
    if record["jurisdiction"] == "FDA":
        assert record["source_date"] == "2026-09-24"
        assert ("Table 2" if record["basis"] == "compound_specific" else "Table 1") in record["source_section"]
    else:
        assert record["source_date"] == "2026-10-13"
        assert "N-nitrosamines worksheet" in record["source_section"]
        assert record["source_workbook_sha256"] == "f9ce9fdf32e67d34b5805e326aa3d81fe74f315e65a32b746af1280407cf0c5e"


def test_cpca_potency_category_is_not_recorded_as_ich_m7_class():
    for record in LEGACY_RECORDS:
        assert "ich_m7_class" not in record
        assert "final_ich_m7_class" not in record
        if record["basis"] == "cpca":
            assert "not a category calculated by this app or an ICH M7 impurity class" in " ".join(record["limitations"])


def test_authorities_are_not_merged_even_when_current_limits_happen_to_agree():
    for compound in EXPECTED:
        fda, ema = [next(r for r in LEGACY_RECORDS if r["compound_id"] == compound and r["jurisdiction"] == authority)
                    for authority in ("FDA", "EMA")]
        assert fda["id"] != ema["id"] and fda["source_url"] != ema["source_url"]
        assert fda["ai_ng_day"] == ema["ai_ng_day"]


def test_ema_header_and_landing_metadata_difference_is_preserved():
    source = next(s for s in DATA["sources"] if s["id"] == "ema-appendix-1-rev14")
    assert source["document_header_date"] == "2026-10-01"
    assert source["landing_page_updated_on"] == "2026-10-13"
    assert source["document_header_reference"] == "EMA/CHMP/219920/2026/Rev. 14"
    assert source["landing_page_reference"] == "EMA/42261/2025 Rev.14"
    assert source["date_reference_note"]


def test_old_common_six_compound_limits_are_not_silently_reused():
    fda = {r["compound_id"]: r for r in LEGACY_RECORDS if r["jurisdiction"] == "FDA"}
    assert fda["nmba"]["ai_ng_day"] != 96
    assert fda["nipea"]["ai_ng_day"] != 26.5
    assert fda["ndipa"]["ai_ng_day"] != 26.5
    assert fda["nmpa"]["ai_ng_day"] != 26.5


def test_no_general_qsar_or_negative_assay_override_is_encoded_in_source_data():
    notes = " ".join(DATA["policy_notes"]).lower()
    assert "not a glp enhanced ames study" in notes
    assert "beyond an enhanced ames" in notes
    assert "does not apply adjustment factors" in notes
    assert "no temporary/interim" in notes
    assert "absence-of-risk" in notes
