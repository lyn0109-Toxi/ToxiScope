"""Caffeine public references remain scoped, unobserved source associations."""
from copy import deepcopy
import json
from urllib.parse import urlparse

import pytest
import requests

from core.pharmacopoeia import build_pharmacopoeial_review
from core.pharmacopoeia_sources import CATALOGUE_VERSION, PARENTS, PUBLIC_RECORDS, SOURCE_CHECKED_ON
from core.structure import canonical_molecule_from_smiles


CAFFEINE_RAW = "CN1C=NC2=C1C(=O)N(C(=O)N2C)C"
CAFFEINE = "Cn1c(=O)c2c(ncn2C)n(C)c1=O"
THEOPHYLLINE_RAW = "CN1C2=C(C(=O)N(C1=O)C)NC=N2"
THEOPHYLLINE = "Cn1c(=O)c2[nH]cnc2n(C)c1=O"


@pytest.mark.parametrize("name,smiles", [("Caffeine", CAFFEINE_RAW), ("  카페인  ", CAFFEINE),
                                        ("ＣＡＦＦＥＩＮＥ", CAFFEINE_RAW)])
def test_caffeine_exact_aliases_and_equivalent_graph_bind_two_offline_sources(monkeypatch, name, smiles):
    def no_live_lookup(*args, **kwargs):
        pytest.fail("Building a frozen caffeine inventory must not access the network")

    monkeypatch.setattr(requests.sessions.Session, "request", no_live_lookup)
    report = build_pharmacopoeial_review(name, smiles)
    assert report["parent_binding"]["status"] == "name_and_graph"
    assert report["parent_binding"]["parent_id"] == "caffeine"
    assert report["input"]["canonical_smiles"] == CAFFEINE
    assert report["automatic_live_search"] is False
    assert {record["record_id"] for record in report["records"]} == {"usp-caffeine-api", "edqm-caffeine-suitability"}
    assert report["name_candidate_records"] == []
    assert report["parent_binding"]["identity_verified"] is False
    counts = {authority["id"]: len(authority["record_ids"]) for authority in report["pharmacopoeias"]}
    assert counts == {"USP": 1, "Ph.Eur.": 1, "BP": 0, "KP": 0}


def test_verified_pubchem_caffeine_graph_reference_keeps_actual_query_and_raw_graph():
    parent = next(parent for parent in PARENTS if parent["id"] == "caffeine")
    assert parent["cid"] == 2519
    assert set(parent["aliases"]) == {"caffeine", "카페인"}
    assert parent["structure_source_url"] == "https://pubchem.ncbi.nlm.nih.gov/compound/2519"
    assert parent["raw_provider_smiles"] == CAFFEINE_RAW
    _, audit = canonical_molecule_from_smiles(parent["raw_provider_smiles"])
    assert audit["status"] == "passed" and audit["canonical_smiles"] == parent["smiles"] == CAFFEINE
    query = parent["structure_source_query_url"]
    assert urlparse(query).hostname == "pubchem.ncbi.nlm.nih.gov"
    assert "/cid/2519,2153/property/IUPACName,SMILES,ConnectivitySMILES/JSON" in query
    assert parent["structure_checked_on"] == "2026-12-04"


def test_usp_nf_api_preview_has_only_supported_letters_and_explicit_theophylline():
    records = build_pharmacopoeial_review("caffeine", CAFFEINE)["records"]
    usp = next(record for record in records if record["pharmacopoeia"] == "USP")
    assert usp["title"] == "Caffeine"
    assert usp["url"] == "https://doi.usp.org/USPNF/USPNF_M11170_05_01.html"
    assert usp["scope"] == {"material": "drug_substance", "dosage_form": "Substance / API"}
    assert usp["citation_year"] == 2024
    assert usp["source_kind"] == "official_monograph_preview"
    assert usp["access_scope"] == "public_preview_only"
    items = usp["impurities"]
    assert [item["designation"] for item in items] == ["USP Caffeine Related Compound C RS",
        "USP Caffeine Related Compound D RS", "USP Caffeine Related Compound F RS", "USP Theophylline RS"]
    for item in items[:3]:
        assert item["chemical_identity"] is None and item["reference_structure"] is None
    assert items[3]["chemical_identity"] == "Theophylline"
    assert "FCC" not in json.dumps(usp)


def test_named_theophylline_reference_graph_is_separate_from_identity_or_sample_verification():
    report = build_pharmacopoeial_review("caffeine", CAFFEINE)
    usp = next(record for record in report["records"] if record["record_id"] == "usp-caffeine-api")
    item = next(item for item in usp["impurities"] if item["chemical_identity"] == "Theophylline")
    structure = item["reference_structure"]
    assert structure["cid"] == 2153
    assert structure["smiles"] == THEOPHYLLINE
    assert structure["raw_provider_smiles"] == THEOPHYLLINE_RAW
    assert structure["source_url"] == "https://pubchem.ncbi.nlm.nih.gov/compound/2153"
    assert structure["checked_on"] == "2026-12-04"
    assert structure["identity_verified"] is False
    _, audit = canonical_molecule_from_smiles(structure["raw_provider_smiles"])
    assert audit["status"] == "passed" and audit["canonical_smiles"] == THEOPHYLLINE
    assert audit["graph_fingerprint"] != canonical_molecule_from_smiles(CAFFEINE)[1]["graph_fingerprint"]
    assert item["detected_in_customer_sample"] is None
    assert item["observation_status"] == "not_assessed"
    assert item["customer_impurity_presence_established"] is False
    assert "not verification" in structure["scope"]
    assert "formation of an impurity" in structure["scope"]


def test_edqm_system_suitability_is_not_a_list_of_individual_impurity_components():
    report = build_pharmacopoeial_review("caffeine", CAFFEINE)
    edqm = next(record for record in report["records"] if record["pharmacopoeia"] == "Ph.Eur.")
    assert edqm["title"] == "Caffeine for system suitability CRS"
    assert edqm["url"] == "https://crs.edqm.eu/db/4DCGI/View=Y0000787"
    assert edqm["source_kind"] == "official_reference_standard_catalogue"
    assert edqm["catalogue_code"] == "Y0000787" and edqm["monograph_id"] == "0267, 0268"
    item, = edqm["impurities"]
    assert item["designation"] == "Caffeine for system suitability CRS"
    assert item["role"] == "reference_standard_mentioned"
    assert item["chemical_identity"] is None and item["reference_structure"] is None
    assert edqm["citation_year"] is None and edqm["effective_edition"] is None


def test_new_reference_dates_do_not_rewrite_historical_checks_or_create_limits():
    assert CATALOGUE_VERSION == "public-compendial-sources.v2"
    assert SOURCE_CHECKED_ON == "2026-12-03"
    old = [record for record in PUBLIC_RECORDS if record["parent_id"] != "caffeine"]
    new = [record for record in PUBLIC_RECORDS if record["parent_id"] == "caffeine"]
    assert len(old) == 16 and len(new) == 2
    assert {record["source_checked_on"] for record in old} == {"2026-12-03"}
    assert {record["source_checked_on"] for record in new} == {"2026-12-04"}
    for record in new:
        assert record["limits"] is None
        assert record["monograph_fulltext_reviewed"] is False
        assert record["edition_currentness"] == "not_verified" and record["effective_edition"] is None
        assert record["requirement_status"] == "not_established"
        assert record["chemical_identity_verified"] is False
        assert record["customer_impurity_presence_established"] is False
    assert all(item["reference_structure"]["checked_on"] == "2026-12-03"
               for record in old for item in record["impurities"] if item["reference_structure"])


@pytest.mark.parametrize("name,smiles,status", [("caffeine", None, "name_only"),
    ("카페인", CAFFEINE_RAW + " trailing-name", "name_only"),
    ("caffeine", THEOPHYLLINE, "mismatch"), ("caffeine", CAFFEINE + ".O", "mismatch")])
def test_missing_rejected_other_and_hydrated_graphs_cannot_bind_caffeine_records(name, smiles, status):
    report = build_pharmacopoeial_review(name, smiles)
    assert report["parent_binding"]["status"] == status
    assert report["records"] == []
    assert len(report["name_candidate_records"]) == 2
    assert report["compliance_established"] is report["customer_impurity_presence_established"] is False


def test_caffeine_records_do_not_alias_extended_names_or_mutate_shared_snapshots():
    before = deepcopy(PUBLIC_RECORDS)
    report = build_pharmacopoeial_review("Caffeine Tablets", CAFFEINE, dosage_form="Tablets")
    assert report["parent_binding"]["status"] == "graph_only"
    assert report["parent_binding"]["name_parent_id"] is None
    assert all(record["scope"]["dosage_form"] != "Tablets" for record in report["records"])
    assert report["compliance_established"] is False
    usp = next(record for record in report["records"] if record["record_id"] == "usp-caffeine-api")
    usp["impurities"][-1]["reference_structure"]["smiles"] = "CCO"
    assert PUBLIC_RECORDS == before
