"""Indexed USP identity leads never resolve original impurity-letter records."""
from copy import deepcopy
import json
from urllib.parse import urlparse

import pytest
import requests

from core.impurity_identities import IDENTITY_CANDIDATES, IDENTITY_CANDIDATE_VERSION, get_impurity_identity_candidate
from core.pharmacopoeia_sources import PUBLIC_RECORDS
from core.structure import canonical_molecule_from_smiles


EXPECTED = {
    ("usp-apap-api", "USP Acetaminophen Related Compound B RS"): (74325, "1693-37-4", "1003027"),
    ("usp-apap-api", "USP Acetaminophen Related Compound C RS"): (11972, "614-80-2", "1003031"),
    ("usp-apap-api", "USP Acetaminophen Related Compound D RS"): (904, "103-84-4", "1003042"),
    ("usp-apap-api", "USP Acetaminophen Related Compound J RS"): (10871, "539-03-7", "1003100"),
    ("usp-caffeine-api", "USP Caffeine Related Compound C RS"): (1326, "519-32-4", "1086063"),
    ("usp-caffeine-api", "USP Caffeine Related Compound D RS"): (5429, "83-67-0", "1086064"),
    ("usp-caffeine-api", "USP Caffeine Related Compound F RS"): (4687, "611-59-6", "1086066"),
}


def test_only_seven_exact_source_links_are_frozen_and_lookup_is_offline(monkeypatch):
    monkeypatch.setattr(requests.sessions.Session, "request", lambda *args, **kwargs: pytest.fail("Candidate lookup must stay offline"))
    assert IDENTITY_CANDIDATE_VERSION == "source-linked-impurity-identities.v1"
    assert len(IDENTITY_CANDIDATES) == 7
    assert {(candidate["record_id"], candidate["designation"]) for candidate in IDENTITY_CANDIDATES} == set(EXPECTED)
    assert len({candidate["candidate_id"] for candidate in IDENTITY_CANDIDATES}) == 7
    for key in EXPECTED:
        candidate = get_impurity_identity_candidate(*key)
        assert candidate is not None
        assert candidate["status"] == "source_linked_candidate"


@pytest.mark.parametrize("key,expected", EXPECTED.items())
def test_reference_graphs_match_actual_raw_pubchem_snapshots_and_scoped_sources(key, expected):
    candidate = get_impurity_identity_candidate(*key)
    assert candidate is not None
    cid, cas, product = expected
    assert (candidate["record_id"], candidate["designation"]) == key
    assert candidate["name"] and candidate["cas"] == cas
    assert candidate["identity_verified"] is False
    structure = candidate["structure"]
    assert structure["cid"] == cid
    assert structure["source_url"] == f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}"
    assert structure["checked_on"] == "2026-12-04" and structure["identity_verified"] is False
    query = structure["source_query_url"]
    assert urlparse(query).hostname == "pubchem.ncbi.nlm.nih.gov"
    assert "/cid/74325,11972,904,10871,1326,5429,4687/" in query
    _, raw = canonical_molecule_from_smiles(structure["raw_provider_smiles"])
    _, canonical = canonical_molecule_from_smiles(structure["smiles"])
    assert raw["status"] == canonical["status"] == "passed"
    assert raw["canonical_smiles"] == structure["smiles"]
    assert raw["graph_fingerprint"] == canonical["graph_fingerprint"]
    source = candidate["identity_source"]
    assert source["url"] == f"https://store.usp.org/product/{product}"
    assert source["access_scope"] == "official_search_index_metadata"
    assert source["full_source_accessed"] is False and source["checked_on"] == "2026-12-04"
    assert "USP Store" in source["title"]
    assert candidate["customer_impurity_presence_established"] is False
    assert candidate["detected_in_customer_sample"] is None and candidate["observation_status"] == "not_assessed"
    assert "not verification" in structure["scope"] and candidate["limitations"]
    assert not {"genotoxicity", "class", "ttc_info", "daily_dose_mg", "risk", "probability"}.intersection(candidate)
    assert json.loads(json.dumps(candidate, allow_nan=False)) == candidate


@pytest.mark.parametrize("record_id,designation", [
    ("usp-apap-tablets", "USP Acetaminophen Related Compound B RS"),
    ("bp-apap-tablets-example", "Impurity C"),
    ("edqm-apap-j", "Paracetamol impurity J CRS"),
    ("edqm-caffeine-suitability", "USP Caffeine Related Compound C RS"),
    ("usp-caffeine-api", "USP Acetaminophen Related Compound C RS"),
    ("usp-apap-api", "USP Caffeine Related Compound C RS"),
    ("usp-caffeine-api", "USP Caffeine Related Compound A RS"),
    ("usp-caffeine-api", "USP Caffeine Related Compound B RS"),
    ("usp-caffeine-api", "USP Theophylline RS"),
    ("USP-CAFFEINE-API", "USP Caffeine Related Compound C RS"),
    ("usp-caffeine-api", "USP Caffeine Related Compound C RS "),
    ("usp-caffeine-api", "C"), (None, "C"), ([], "C"),
])
def test_other_sources_letters_forms_or_nonexact_keys_never_infer_a_candidate(record_id, designation):
    assert get_impurity_identity_candidate(record_id, designation) is None


def test_shared_letters_are_different_candidates_with_distinct_graphs():
    for letter in ("C", "D"):
        apap = get_impurity_identity_candidate("usp-apap-api", f"USP Acetaminophen Related Compound {letter} RS")
        caffeine = get_impurity_identity_candidate("usp-caffeine-api", f"USP Caffeine Related Compound {letter} RS")
        assert apap is not None and caffeine is not None
        assert apap["candidate_id"] != caffeine["candidate_id"]
        assert apap["structure"]["cid"] != caffeine["structure"]["cid"]
        assert apap["structure"]["smiles"] != caffeine["structure"]["smiles"]


def test_original_unknown_letter_records_are_unchanged_and_candidate_results_detached():
    catalogue = deepcopy(PUBLIC_RECORDS)
    identities = deepcopy(IDENTITY_CANDIDATES)
    for record in PUBLIC_RECORDS:
        for item in record["impurities"]:
            key = (record["record_id"], item["designation"])
            if key not in EXPECTED:
                continue
            assert item["chemical_identity"] is None and item["reference_structure"] is None
            candidate = get_impurity_identity_candidate(*key)
            assert candidate is not None
            candidate["structure"]["smiles"] = "CCO"
            candidate["identity_source"]["full_source_accessed"] = True
            candidate["limitations"].clear()
            again = get_impurity_identity_candidate(*key)
            assert again is not None
            assert again["identity_source"]["full_source_accessed"] is False
            assert again["structure"]["smiles"] != "CCO" and again["limitations"]
    assert PUBLIC_RECORDS == catalogue and IDENTITY_CANDIDATES == identities
