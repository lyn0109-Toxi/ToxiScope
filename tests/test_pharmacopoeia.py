"""Public source discovery must preserve scope without implying compliance."""
from copy import deepcopy
import json
import re
import socket
import urllib.request
from urllib.parse import urlparse

import pytest
import requests

from core import pharmacopoeia
from core.pharmacopoeia_sources import PARENTS, PUBLIC_RECORDS
from core.structure import canonical_molecule_from_smiles


APAP = "CC(=O)Nc1ccc(O)cc1"
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
PARENT_BY_ID = {parent["id"]: parent for parent in PARENTS}


def review(parent_id="acetaminophen", **kwargs):
    parent = PARENT_BY_ID[parent_id]
    return pharmacopoeia.build_pharmacopoeial_review(parent["aliases"][0], parent["smiles"], **kwargs)


def record_by_id(report, record_id):
    return next(record for record in report["records"] if record["record_id"] == record_id)


def test_building_every_curated_parent_is_offline(monkeypatch):
    def unexpected_network(*args, **kwargs):
        pytest.fail("Public-source snapshots must not open a network connection")

    monkeypatch.setattr(requests.sessions.Session, "request", unexpected_network)
    monkeypatch.setattr(urllib.request, "urlopen", unexpected_network)
    monkeypatch.setattr(socket.socket, "connect", unexpected_network)
    for parent in PARENTS:
        report = review(parent["id"])
        assert report["automatic_live_search"] is False
        assert report["parent_binding"]["identity_verified"] is False


@pytest.mark.parametrize("parent_id,expected", [
    ("acetaminophen", {"USP": 3, "Ph.Eur.": 2, "BP": 1, "KP": 0}),
    ("aspirin", {"USP": 2, "Ph.Eur.": 1, "BP": 2, "KP": 0}),
    ("telmisartan", {"USP": 2, "Ph.Eur.": 2, "BP": 1, "KP": 0}),
])
def test_actual_curated_records_are_scoped_source_counts_not_independent_verifications(parent_id, expected):
    report = review(parent_id)
    assert len(report["records"]) == sum(expected.values())
    assert len({record["record_id"] for record in report["records"]}) == len(report["records"])
    for authority in report["pharmacopoeias"]:
        records = [record for record in report["records"] if record["pharmacopoeia"] == authority["id"]]
        assert len(records) == expected[authority["id"]]
        assert authority["record_ids"] == [record["record_id"] for record in records]
        assert authority["coverage_status"] == ("public_records_only" if records else "not_loaded")
        assert authority["monograph_fulltext_reviewed"] is False
        assert authority["completeness"] == authority["requirement_status"] == "not_established"
        assert authority["limits"] is None


def test_previews_standards_and_examples_never_become_current_requirements_or_sample_findings():
    expected_access = {
        "official_monograph_preview": "public_preview_only",
        "official_general_chapter_preview": "public_preview_only",
        "official_reference_standard_catalogue": "public_reference_standard_record",
        "official_analytical_example": "public_analytical_example",
    }
    official_hosts = {"doi.usp.org", "crs.edqm.eu", "www.pharmacopoeia.com"}
    for parent in PARENTS:
        report = review(parent["id"])
        assert report["monograph_fulltext_reviewed"] is False
        assert report["compliance_established"] is False
        assert report["customer_impurity_presence_established"] is False
        for record in report["records"]:
            assert urlparse(record["url"]).hostname in official_hosts
            assert record["access_scope"] == expected_access[record["source_kind"]]
            if record["pharmacopoeia"] == "Ph.Eur.":
                assert record["source_kind"] == "official_reference_standard_catalogue"
                assert record["scope"] == {
                    "material": "general",
                    "dosage_form": "표준품명 기준 · 원료/제형 원문 범위 미확인",
                }
            else:
                assert record["scope"]["material"] in {"drug_substance", "drug_product"}
            assert record["effective_edition"] is None
            assert record["edition_currentness"] == "not_verified"
            assert record["limits"] is None
            assert record["requirement_status"] == "not_established"
            assert record["monograph_fulltext_reviewed"] is False
            assert record["chemical_identity_verified"] is False
            assert record["customer_impurity_presence_established"] is False
            for item in record["impurities"]:
                assert item["detected_in_customer_sample"] is None
                assert item["observation_status"] == "not_assessed"
                assert item["customer_impurity_presence_established"] is False


def test_usp_telmisartan_api_b_and_tablet_a_are_distinct_source_associations():
    report = review("telmisartan")
    api = record_by_id(report, "usp-telmisartan-api")
    tablets = record_by_id(report, "usp-telmisartan-tablets")
    assert api["scope"] == {"material": "drug_substance", "dosage_form": "Substance / API"}
    assert tablets["scope"] == {"material": "drug_product", "dosage_form": "Tablets"}
    assert [item["designation"] for item in api["impurities"]] == ["USP Telmisartan Related Compound B RS"]
    assert [item["designation"] for item in tablets["impurities"]] == ["USP Telmisartan Related Compound A RS"]
    assert api["url"] != tablets["url"]
    assert api["citation_year"] == 2020 and tablets["citation_year"] == 2023
    assert api["effective_edition"] is tablets["effective_edition"] is None


def test_bp_peak_letters_and_edqm_codes_do_not_infer_cross_pharmacopoeial_identities():
    apap = review()
    bp = record_by_id(apap, "bp-apap-tablets-example")
    edqm_k = record_by_id(apap, "edqm-apap-k")
    assert bp["citation_year"] is None and "BP 2025" in bp["edition_label"]
    assert bp["impurities"][0]["designation"] == "Impurity K"
    assert edqm_k["catalogue_code"] == "Y0001955" and edqm_k["monograph_id"] == "0049"
    assert bp["scope"]["material"] != edqm_k["scope"]["material"]
    for parent in PARENTS:
        for record in review(parent["id"])["records"]:
            if record["pharmacopoeia"] in {"BP", "Ph.Eur."}:
                for item in record["impurities"]:
                    assert item["chemical_identity"] is None
                    assert item["reference_structure"] is None
    aspirin = record_by_id(review("aspirin"), "bp-aspirin-tablets-example")
    assert {item["designation"] for item in aspirin["impurities"]} == {"Impurity " + letter for letter in "ABCDEF"}
    historical = record_by_id(review("telmisartan"), "bp-telmisartan-tablets-example")
    assert historical["citation_year"] is None and "BP 2018" in historical["edition_label"]
    assert historical["edition_currentness"] == "not_verified" and historical["effective_edition"] is None


def test_kp_notice_is_authority_metadata_without_compound_records_or_absence_conclusion():
    for parent in PARENTS:
        report = review(parent["id"])
        kp = next(authority for authority in report["pharmacopoeias"] if authority["id"] == "KP")
        assert kp["record_ids"] == [] and kp["coverage_status"] == "not_loaded"
        assert kp["completeness"] == kp["requirement_status"] == "not_established"
        assert not any(record["pharmacopoeia"] == "KP" for record in report["records"])
        assert kp["needs_review"]
        sources = [source for source in report["authority_sources"] if source["pharmacopoeia"] == "KP"]
        assert len(sources) == 1
        notice = sources[0]
        assert notice["source_kind"] == "official_authority_notice"
        assert notice["compound_specific"] is False
        assert notice["access_scope"] == "notice_metadata_only"
        assert notice["notice_date"] == "2026-06-29"
        assert notice["url"] == "https://mfds.go.kr/brd/m_211/view.do?seq=14975"
        assert notice["not_established"]


@pytest.mark.parametrize("name,smiles,status,parent_id", [
    ("paracetamol", APAP, "name_and_graph", "acetaminophen"),
    ("aspirin", APAP, "mismatch", None),
    ("paracetamol", None, "name_only", None),
    ("paracetamol", APAP + " trailing-name", "name_only", None),
    ("unknown name", APAP, "graph_only", "acetaminophen"),
    ("unknown name", "CCO", "unmatched", None),
    ("unknown name", "not a SMILES", "unavailable", None),
])
def test_name_and_graph_discovery_states_are_explicit_and_never_verify_identity(name, smiles, status, parent_id):
    report = pharmacopoeia.build_pharmacopoeial_review(name, smiles)
    binding = report["parent_binding"]
    assert binding["status"] == status
    assert binding["parent_id"] == parent_id
    assert binding["identity_verified"] is False
    assert report["compliance_established"] is False
    if parent_id is None:
        assert report["records"] == []
        assert binding["reference_name"] is None
    else:
        assert report["records"] and all(record["parent_id"] == parent_id for record in report["records"])
    if status in {"mismatch", "name_only"}:
        assert report["name_candidate_records"]
        assert all(record["parent_id"] == binding["name_parent_id"] for record in report["name_candidate_records"])
        expected_coverage = "name_structure_conflict" if status == "mismatch" else "structure_unavailable"
        assert all(authority["coverage_status"] == expected_coverage for authority in report["pharmacopoeias"])
    if status == "mismatch":
        assert binding["name_parent_id"] == "aspirin"
        assert binding["graph_parent_id"] == "acetaminophen"


def test_only_explicit_aliases_with_typography_normalization_are_name_matches():
    for alias in ["  PaRaCeTaMoL \n", "아세트아미노펜", "ＡＣＥＴＡＭＩＮＯＰＨＥＮ"]:
        assert pharmacopoeia.build_pharmacopoeial_review(alias, APAP)["parent_binding"]["status"] == "name_and_graph"
    for name in ["para", "paracetamol tablets", "acetaminophen sodium", "APAP"]:
        result = pharmacopoeia.build_pharmacopoeial_review(name, APAP)
        assert result["parent_binding"]["status"] == "graph_only"
        assert result["parent_binding"]["name_parent_id"] is None


def test_canonical_equivalent_submitted_graph_preserves_raw_input_hash():
    first = pharmacopoeia.build_pharmacopoeial_review("paracetamol", APAP)
    raw = " \nOc1ccc(NC(C)=O)cc1\t"
    equivalent = pharmacopoeia.build_pharmacopoeial_review("paracetamol", raw)
    assert equivalent["parent_binding"]["status"] == "name_and_graph"
    assert equivalent["input"]["canonical_smiles"] == first["input"]["canonical_smiles"]
    assert equivalent["input"]["graph_fingerprint"] == first["input"]["graph_fingerprint"]
    assert equivalent["input"]["input_sha256"] != first["input"]["input_sha256"]
    assert equivalent["records"] == first["records"]


@pytest.mark.parametrize("changed_graph", [
    APAP + ".[Na+]",
    "[13CH3]C(=O)Nc1ccc(O)cc1",
    "CC(=O)Nc1ccc([O-])cc1",
])
def test_salt_isotope_and_charge_changes_are_not_stripped_to_bind_a_parent(changed_graph):
    report = pharmacopoeia.build_pharmacopoeial_review("paracetamol", changed_graph)
    assert report["parent_binding"]["input_structure_status"] == "passed"
    assert report["parent_binding"]["status"] == "mismatch"
    assert report["parent_binding"]["graph_parent_id"] is None
    assert report["records"] == [] and report["name_candidate_records"]
    assert report["input"]["graph_fingerprint"] != review()["input"]["graph_fingerprint"]


def test_entered_dosage_form_is_context_and_does_not_recast_api_or_tablet_requirements():
    report = review("aspirin", dosage_form="Oral suspension")
    assert report["input"]["dosage_form"] == "Oral suspension"
    assert report["records"] == review("aspirin")["records"]
    assert record_by_id(report, "usp-aspirin-api")["scope"]["material"] == "drug_substance"
    assert record_by_id(report, "usp-aspirin-tablets")["scope"]["material"] == "drug_product"
    assert record_by_id(report, "edqm-aspirin-peak")["scope"]["material"] == "general"
    rs = record_by_id(report, "bp-aspirin-impurity-rs")
    assert "Gastro-resistant Tablets" in rs["scope"]["dosage_form"]
    assert "2025-05-02" in rs["edition_label"]
    assert rs["limits"] is None and report["compliance_established"] is False


def test_returned_nested_sources_and_reference_structures_are_detached_from_catalogue():
    baseline = review()
    result = review()
    result["records"][0]["scope"]["material"] = "changed"
    result["records"][0]["impurities"][0]["reference_structure"]["smiles"] = "CCO"
    result["records"][0]["not_established"].append("Changed")
    result["authority_sources"][0]["not_established"].append("Changed")
    result["pharmacopoeias"][0]["record_ids"].clear()
    assert review() == baseline
    unbound = pharmacopoeia.build_pharmacopoeial_review("paracetamol", ASPIRIN)
    unbound["name_candidate_records"][0]["impurities"].clear()
    assert pharmacopoeia.build_pharmacopoeial_review("paracetamol", ASPIRIN)["name_candidate_records"][0]["impurities"]


def test_catalogue_fingerprint_is_stable_and_sensitive_to_curated_source_content(monkeypatch):
    baseline = review()["catalogue_fingerprint"]
    assert re.fullmatch(r"[0-9a-f]{64}", baseline)
    assert all(review(parent["id"])["catalogue_fingerprint"] == baseline for parent in PARENTS)
    changed_records = deepcopy(PUBLIC_RECORDS)
    changed_records[0]["supported_claim"] += " New reviewed source annotation."
    monkeypatch.setattr(pharmacopoeia, "PUBLIC_RECORDS", changed_records)
    assert review()["catalogue_fingerprint"] != baseline


def test_text_appendix_preserves_actual_urls_source_types_and_edition_scope():
    report = review("aspirin")
    before = deepcopy(report)
    text = pharmacopoeia.pharmacopoeial_review_text(report)
    assert "not a compliance assessment" in text
    assert "identity not independently verified" in text
    assert "effective editions/acceptance limits are not verified" in text
    for record in report["records"]:
        assert record["url"] in text
        assert record["source_kind"] in text
        assert record["scope"]["dosage_form"] in text
        assert record["edition_label"] in text
    for source in report["authority_sources"]:
        assert source["url"] in text
        assert source["source_kind"] in text
        assert source["access_scope"] in text
    assert report == before


def test_missing_or_legacy_export_input_does_not_claim_absence_or_compliance():
    for report in [None, "old report", {}, {"schema": "older-schema"}]:
        text = pharmacopoeia.pharmacopoeial_review_text(report)
        assert "not available" in text and "no absence or compliance conclusion" in text


def test_local_legacy_leads_remain_unverified_and_separate_from_official_records():
    report = review("telmisartan")
    assert report["legacy_local_references"]
    for item in report["legacy_local_references"]:
        assert item["reference_support"] == "legacy_local_unverified"
        assert item["parent_graph_binding"] == "not_established"
        assert item["source_kind"] == "legacy_local_reference"
        assert item["source_verified"] is False and item["identity_verified"] is False
    assert all(record["source_kind"].startswith("official_") for record in report["records"])
    before = deepcopy(report["legacy_local_references"])
    report["legacy_local_references"][0]["source_verified"] = True
    assert review("telmisartan")["legacy_local_references"] == before


def test_named_pubchem_reference_graphs_are_separate_from_pharmacopoeial_identity_and_observation():
    expected = {"4-Aminophenol": "Nc1ccc(O)cc1", "Salicylic Acid": "O=C(O)c1ccccc1O",
                "Theophylline": "Cn1c(=O)c2[nH]cnc2n(C)c1=O"}
    expected_metadata = {"4-Aminophenol": (403, "2026-12-03"), "Salicylic Acid": (338, "2026-12-03"),
                         "Theophylline": (2153, "2026-12-04")}
    seen = set()
    for parent in PARENTS:
        for record in review(parent["id"])["records"]:
            for item in record["impurities"]:
                reference = item["reference_structure"]
                if reference is None:
                    continue
                name = item["chemical_identity"]
                seen.add(name)
                assert name in expected
                assert (reference["cid"], reference["checked_on"]) == expected_metadata[name]
                assert urlparse(reference["source_url"]).hostname == "pubchem.ncbi.nlm.nih.gov"
                assert reference["identity_verified"] is False
                assert item["detected_in_customer_sample"] is None
                assert item["observation_status"] == "not_assessed"
                assert item["customer_impurity_presence_established"] is False
                assert "Separate PubChem name-linked reference graph" in reference["scope"]
                assert "not verification" in reference["scope"]
                actual = canonical_molecule_from_smiles(reference["smiles"])[1]
                intended = canonical_molecule_from_smiles(expected[name])[1]
                assert actual["status"] == "passed" and actual["graph_fingerprint"] == intended["graph_fingerprint"]
    assert seen == set(expected)


def test_export_snapshot_is_deterministic_json_serializable_and_does_not_mutate_inputs():
    name = {"not": "a chemical name"}
    smiles = ["not", "a SMILES string"]
    original = deepcopy((name, smiles))
    unavailable = pharmacopoeia.build_pharmacopoeial_review(name, smiles)
    assert unavailable["parent_binding"]["status"] == "unavailable"
    assert unavailable["records"] == []
    assert unavailable["input"]["compound_name"] is None
    assert (name, smiles) == original
    for report in [unavailable] + [review(parent["id"]) for parent in PARENTS]:
        assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert review() == review()
