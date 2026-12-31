"""Source-linked structure search checks; not verification of chemical identity."""
import copy
import hashlib
import json
from unittest.mock import patch

import pytest
import requests

import core.identity as identity
from core.identity import get_smiles_from_name, search_compounds
from core.structure_catalogue import LOCAL_STRUCTURE_EXAMPLES


def response(payload=None, *, status=200, text=None):
    value = requests.Response()
    value.status_code = status
    value._content = (text if text is not None else json.dumps(payload)).encode()
    value.headers["Content-Type"] = "application/json"
    return value


def property_payload(*rows):
    return {"PropertyTable": {"Properties": list(rows)}}


def cid_payload(*values):
    return {"IdentifierList": {"CID": list(values)}}


def test_offline_exact_alias_partial_and_ambiguous_discovery_never_uses_network():
    with patch("requests.get", side_effect=AssertionError("Unexpected network")) as get:
        exact = search_compounds("aspirin")
        alias = search_compounds("아스피린")
        partial = search_compounds("benz")
        stereo = search_compounds("difluoroethene")
        assert get.call_count == 0
    assert exact["candidates"][0]["match_type"] == "exact_name"
    assert alias["candidates"][0]["match_type"] == "exact_alias"
    assert len(partial["candidates"]) > 1 and partial["ambiguous"]
    assert len(stereo["candidates"]) == 2 and stereo["requires_selection"]
    assert stereo["candidates"][0]["canonical_smiles"] != stereo["candidates"][1]["canonical_smiles"]
    assert all(candidate["structure_audit"]["status"] == "passed" for candidate in stereo["candidates"])


def test_local_candidates_and_compatibility_evidence_do_not_claim_checked_compendial_identity():
    with patch("requests.get", side_effect=AssertionError("Unexpected network")):
        report = search_compounds("Aspirin")
        compatibility = get_smiles_from_name("Aspirin", allow_external=True)
    candidate = report["candidates"][0]
    assert candidate["identity_verified"] is False
    assert candidate["source_verified"] is False
    assert candidate["source_url"] is None
    assert candidate["cid"] is None
    assert candidate["fetched_at_utc"] is None
    assert "unverified" in candidate["source"].lower()
    assert candidate["raw_provider_smiles"]
    assert candidate["smiles"] == candidate["structure_audit"]["canonical_smiles"]
    assert compatibility["evidence"][0]["confidence"] == "Low"
    assert compatibility["evidence"][0]["source_tier"] == "inference"
    assert "identity unverified" in compatibility["evidence"][0]["result"].lower()


def test_quarantined_atorvastatin_graph_is_excluded_from_offline_candidate_and_compatibility_lookup():
    before = copy.deepcopy(identity.PHARMACOPEIA_DB["Atorvastatin"])
    for query in ("Atorvastatin", "atorva"):
        with patch("requests.get", side_effect=AssertionError("Unexpected network")) as get:
            report = search_compounds(query)
        assert get.call_count == 0
        assert report["candidates"] == [] and not report["requires_selection"]
        assert report["lookup_review_version"] == identity.LOOKUP_REVIEW_VERSION
        issue = report["source_quality_issues"][0]
        assert issue["record_id"] == "library:Atorvastatin" and issue["status"] == "quarantined"
        assert issue["review_source_urls"] == ["https://pubchem.ncbi.nlm.nih.gov/compound/60823"]
        assert before["smiles"] not in json.dumps(report)
    assert get_smiles_from_name("Atorvastatin") is None
    assert identity.PHARMACOPEIA_DB["Atorvastatin"] == before


def test_quarantine_does_not_block_explicit_external_source_discovery_or_invent_a_replacement():
    # A provider response is still a candidate; the rejected graph is not repaired.
    with patch("requests.get", side_effect=[response(cid_payload(60823)), response(property_payload({
        "CID": 60823, "Title": "Atorvastatin", "SMILES": "CCO",
    }))]) as get:
        report = search_compounds("Atorvastatin", allow_external=True)
    assert get.call_count == 2 and report["status"] == "candidates"
    assert len(report["candidates"]) == 1
    candidate = report["candidates"][0]
    assert candidate["source_kind"] == "pubchem" and candidate["record_id"] == "CID:60823"
    assert candidate["raw_provider_smiles"] == "CCO" and candidate["identity_verified"] is False
    assert candidate["lookup_review_version"] == candidate["provenance"]["lookup_review_version"] == identity.LOOKUP_REVIEW_VERSION
    assert report["source_quality_issues"][0]["status"] == "quarantined"


def test_all_local_examples_are_parseable_unverified_leads_without_fabricated_provider_ids():
    for _, name, _, _ in LOCAL_STRUCTURE_EXAMPLES:
        report = search_compounds(name, limit=20)
        exact = [candidate for candidate in report["candidates"] if candidate["match_type"] == "exact_name"]
        assert exact, name
        assert all(candidate["structure_audit"]["status"] == "passed" for candidate in exact)
        assert all(candidate["identity_verified"] is False and candidate["cid"] is None for candidate in exact)


def test_search_and_compatibility_do_not_implicitly_choose_a_partial_or_ambiguous_name():
    assert search_compounds("benz")["requires_selection"]
    assert get_smiles_from_name("benz") is None
    assert get_smiles_from_name("difluoroethene") is None


@pytest.mark.parametrize("query,query_type", [("PRIVATE-CANDIDATE-A", "name"), ("2244", "cid"), ("50-78-2", "cas")])
def test_no_external_request_without_this_calls_consent(query, query_type):
    with patch("requests.get", side_effect=AssertionError("Network prohibited")) as get:
        report = search_compounds(query, query_type=query_type)
    assert get.call_count == 0
    assert not report["external_performed"]
    assert all(candidate["source_kind"] != "pubchem" for candidate in report["candidates"])


def test_external_consent_does_not_persist_to_a_different_query():
    with patch("requests.get", return_value=response(status=404)) as get:
        search_compounds("Synthetic Public A", allow_external=True)
        second = search_compounds("Private B")
    assert get.call_count == 1
    assert second["status"] == "consent_required"
    assert second["lookup_attempts"] == []


@pytest.mark.parametrize("smiles", ["[13CH3]CO", "[2H]O[2H]", "[Na+].[Cl-]", "F/C=C/F", "N[C@@H](C)C(=O)O"])
def test_direct_smiles_is_strictly_audited_locally_even_if_external_access_allowed(smiles):
    with patch("requests.get", side_effect=AssertionError("Unexpected external SMILES disclosure")):
        report = search_compounds(smiles, query_type="smiles", allow_external=True)
    assert report["status"] == "candidates"
    candidate = report["candidates"][0]
    assert candidate["raw_provider_smiles"] == smiles
    assert candidate["structure_audit"]["status"] == "passed"
    assert candidate["structure_audit"]["identity_verified"] is False
    assert candidate["source_kind"] == "submitted"
    assert candidate["source_url"] is None
    assert report["lookup_attempts"] == []


@pytest.mark.parametrize("query", ["CCO trailing-name", "CCO |atomProp:0.foo.bar|", "C(C)(C)(C)(C)C", "*", "invalid-private-smiles"])
def test_invalid_or_unsupported_smiles_are_not_simplified_and_are_not_logged(query, capsys):
    with patch("requests.get", side_effect=AssertionError("Unexpected network")):
        report = search_compounds(query, query_type="smiles")
    assert report["status"] == "invalid_query"
    assert report["candidates"] == []
    assert report["rejected_candidates"][0]["structure_audit"]["status"] != "passed"
    logs = capsys.readouterr()
    assert query not in logs.out and query not in logs.err


def test_modern_pubchem_properties_retain_exact_cid_query_source_and_provider_stereo_smiles():
    raw = "N[C@@H](C)C(=O)O"
    with patch("requests.get", side_effect=[response(cid_payload(5950)), response(property_payload({
        "CID": 5950, "Title": "Provider candidate", "SMILES": raw,
        "ConnectivitySMILES": "CC(C(=O)O)N", "IUPACName": "Provider IUPAC text", "InChIKey": "Provider key",
    }))]) as get:
        report = search_compounds("Synthetic name", allow_external=True)
    assert get.call_count == 2
    assert "/name/Synthetic%20name/cids/JSON" in get.call_args_list[0].args[0]
    assert get.call_args_list[0].kwargs["params"] == {"name_type": "complete"}
    assert "/cid/5950/property/SMILES,ConnectivitySMILES" in get.call_args_list[1].args[0]
    candidate = report["candidates"][0]
    assert candidate["cid"] == 5950
    assert candidate["source_url"] == "https://pubchem.ncbi.nlm.nih.gov/compound/5950"
    assert candidate["query"] == "Synthetic name"
    assert candidate["provider_smiles_field"] == "SMILES"
    assert candidate["raw_provider_smiles"] == raw
    assert candidate["provider_connectivity_smiles"] == "CC(C(=O)O)N"
    assert candidate["fetched_at_utc"] and candidate["provenance"]["fetched_at_utc"]
    assert candidate["structure_audit"]["summary"]["defined_stereo_count"] == 1
    assert report["requires_selection"] and candidate["identity_verified"] is False
    assert report["query_sha256"] == hashlib.sha256(b"Synthetic name").hexdigest()
    assert json.loads(json.dumps(report)) == report


@pytest.mark.parametrize("provider_field", ["IsomericSMILES", "ConnectivitySMILES"])
def test_property_field_compatibility_is_explicit_without_inventing_missing_stereo(provider_field):
    with patch("requests.get", return_value=response(property_payload({"CID": 2244, provider_field: "CCO"}))) as get:
        report = search_compounds("2244", query_type="cid", allow_external=True)
    assert get.call_count == 1
    candidate = report["candidates"][0]
    assert candidate["provider_smiles_field"] == provider_field
    assert candidate["raw_provider_smiles"] == "CCO"
    if provider_field == "ConnectivitySMILES":
        assert candidate["structure_scope"] == "connectivity_only"
        assert any("omits stereochemistry and isotope" in value for value in candidate["uncertainty"])


def test_actual_unsupported_property_fault_allows_one_documented_legacy_retry():
    with patch("requests.get", side_effect=[
        response({"Fault": {"Message": "Unrecognized property SMILES"}}, status=400),
        response(property_payload({"CID": 2244, "IsomericSMILES": "CCO"})),
    ]) as get:
        report = search_compounds("2244", query_type="cid", allow_external=True)
    assert get.call_count == 2
    assert "IsomericSMILES" in get.call_args_list[1].args[0]
    assert report["lookup_attempts"][1]["operation"] == "legacy_property_compatibility_retry"
    assert report["candidates"][0]["provider_smiles_field"] == "IsomericSMILES"


def test_name_404_is_one_recorded_no_result_without_a_second_provider_fallback():
    with patch("requests.get", return_value=response(status=404)) as get:
        report = search_compounds("Synthetic unknown", allow_external=True)
        compatibility = get_smiles_from_name("Another unknown", allow_external=True)
    assert get.call_count == 2  # one per explicitly consented query
    assert all("pubchem.ncbi.nlm.nih.gov" in call.args[0] for call in get.call_args_list)
    assert report["status"] == "no_results"
    assert len(report["lookup_attempts"]) == 1
    assert report["lookup_attempts"][0]["http_status"] == 404
    assert compatibility is None


def test_limit_bounds_provider_ids_and_returns_all_ambiguity_for_explicit_selection():
    with patch("requests.get", side_effect=[response(cid_payload(*range(1, 13))), response(property_payload(
        {"CID": 1, "SMILES": "CCO"}, {"CID": 2, "SMILES": "CCN"}, {"CID": 3, "SMILES": "CCCl"},
    ))]) as get:
        report = search_compounds("Synthetic ambiguous", allow_external=True, limit=3)
    assert "/cid/1,2,3/property/" in get.call_args_list[1].args[0]
    assert len(report["candidates"]) == 3
    assert report["truncated"] and report["ambiguous"] and report["requires_selection"]


def test_multiple_external_name_candidates_are_not_implicitly_selected_by_compatibility_api():
    with patch("requests.get", side_effect=[response(cid_payload(1, 2)), response(property_payload(
        {"CID": 1, "SMILES": "CCO"}, {"CID": 2, "SMILES": "CCN"},
    ))]):
        assert get_smiles_from_name("Synthetic ambiguous", allow_external=True) is None


@pytest.mark.parametrize("payload", [None, [], {"wrong": []}, {"IdentifierList": {"CID": [True]}}, {"IdentifierList": {"CID": ["2244"]}}])
def test_malformed_identifier_payload_has_explicit_failure(payload):
    with patch("requests.get", return_value=response(payload)):
        report = search_compounds("Synthetic unavailable", allow_external=True)
    assert report["status"] == "lookup_error"
    assert report["candidates"] == []
    assert report["lookup_attempts"][0]["status"] == "malformed_response"


@pytest.mark.parametrize("row", [
    {"CID": 9999, "SMILES": "CCO"}, {"SMILES": "CCO"}, {"CID": True, "SMILES": "CCO"},
    {"CID": 2244}, {"CID": 2244, "SMILES": "CCO name"}, {"CID": 2244, "SMILES": "*"},
])
def test_invalid_unrequested_or_unsupported_provider_records_do_not_become_candidates(row):
    with patch("requests.get", return_value=response(property_payload(row))):
        report = search_compounds("2244", query_type="cid", allow_external=True)
    assert report["status"] == "lookup_error"
    assert report["candidates"] == []
    assert report["rejected_candidates"]


def test_missing_requested_provider_records_are_explicit_partial_results():
    with patch("requests.get", side_effect=[response(cid_payload(1, 2)), response(property_payload({"CID": 1, "SMILES": "CCO"}))]):
        report = search_compounds("Synthetic incomplete", allow_external=True)
    assert report["status"] == "partial_results"
    assert len(report["candidates"]) == 1
    assert any(item["error_code"] == "missing_requested_cid_record" and item["cid"] == 2 for item in report["rejected_candidates"])


@pytest.mark.parametrize("failure", [requests.Timeout("PRIVATE-query-should-not-appear"), requests.ConnectionError("PRIVATE-query-should-not-appear")])
def test_network_failure_does_not_echo_query_or_exception_text_to_logs(failure, capsys):
    with patch("requests.get", side_effect=failure):
        report = search_compounds("PRIVATE-query-should-not-appear", allow_external=True)
    assert report["status"] == "lookup_error"
    assert report["lookup_attempts"][0]["error_code"] == "request_failed"
    captured = capsys.readouterr()
    assert not captured.out and not captured.err


@pytest.mark.parametrize("status", [400, 403, 429, 500, 503])
def test_http_failure_is_explicit_without_unjustified_compatibility_or_nci_retry(status):
    with patch("requests.get", return_value=response({"Fault": {"Message": "Request failed"}}, status=status)) as get:
        report = search_compounds("2244", query_type="cid", allow_external=True)
    assert report["status"] == "lookup_error"
    assert get.call_count == 1
    assert report["lookup_attempts"][0]["http_status"] == status


def test_malformed_json_is_a_recorded_lookup_failure():
    with patch("requests.get", return_value=response(text="not JSON")):
        report = search_compounds("2244", query_type="cid", allow_external=True)
    assert report["status"] == "lookup_error"
    assert report["lookup_attempts"][0]["error_code"] == "invalid_json"


def test_missing_rdkit_is_explicit_and_does_not_fabricate_a_graph():
    import core.identity as identity

    with patch("core.identity.canonical_molecule_from_smiles", return_value=(None, {"status": "unavailable", "errors": ["RDKit unavailable"]})):
        report = identity.search_compounds("CCO", query_type="smiles")
    assert report["status"] == "dependency_unavailable"
    assert report["candidates"] == []


def test_missing_requests_dependency_is_reported_without_losing_offline_leads():
    import core.identity as identity

    with patch("core.identity.requests", None):
        missing = identity.search_compounds("2244", query_type="cid", allow_external=True)
        local = identity.search_compounds("aspirin", allow_external=True)
    assert missing["status"] == "dependency_unavailable"
    assert local["status"] == "partial_results" and local["candidates"]


@pytest.mark.parametrize("query,kwargs", [
    (None, {}), (True, {}), ("", {}), ("\ud800", {}), ("abc\nprivate", {}),
    ("aspirin", {"allow_external": "yes"}), ("aspirin", {"limit": True}),
    ("aspirin", {"limit": 0}), ("aspirin", {"limit": 21}),
    ("aspirin", {"query_type": "auto"}), ("0", {"query_type": "cid"}),
    ("1,2", {"query_type": "cid"}), ("cid:2244", {"query_type": "cid"}),
    ("not-a-cas", {"query_type": "cas"}),
])
def test_invalid_query_options_do_not_trigger_network_and_return_json_safe_failure(query, kwargs):
    with patch("requests.get", side_effect=AssertionError("Unexpected network")):
        report = search_compounds(query, **kwargs)
    assert report["status"] == "invalid_query"
    assert report["candidates"] == []
    assert json.loads(json.dumps(report)) == report


def test_report_mutation_does_not_modify_catalogue_or_future_candidate_provenance():
    report = search_compounds("aspirin")
    original = copy.deepcopy(report["candidates"][0])
    report["candidates"][0]["uncertainty"].append("Changed by caller")
    report["candidates"][0]["structure_audit"]["status"] = "forged"
    again = search_compounds("aspirin")["candidates"][0]
    assert again["candidate_id"] == original["candidate_id"]
    assert again["structure_audit"]["status"] == "passed"
    assert "Changed by caller" not in again["uncertainty"]



def test_compatibility_refuses_partial_or_rejected_provider_ambiguity_even_with_one_surviving_graph():
    for second_row in ({"CID": 2, "SMILES": "*"}, None):
        rows = [{"CID": 1, "SMILES": "CCO"}] + ([second_row] if second_row else [])
        with patch("requests.get", side_effect=[response(cid_payload(1, 2)), response(property_payload(*rows))]):
            assert get_smiles_from_name("Synthetic incomplete ambiguous") is None  # no consent
        with patch("requests.get", side_effect=[response(cid_payload(1, 2)), response(property_payload(*rows))]):
            assert get_smiles_from_name("Synthetic incomplete ambiguous", allow_external=True) is None


def test_original_provider_match_count_stays_ambiguous_after_one_invalid_record_is_rejected():
    with patch("requests.get", side_effect=[response(cid_payload(1, 2)), response(property_payload(
        {"CID": 1, "SMILES": "CCO"}, {"CID": 2, "SMILES": "*"},
    ))]):
        report = search_compounds("Synthetic reduced ambiguity", allow_external=True)
    assert len(report["candidates"]) == 1
    assert report["provider_match_count"] == 2
    assert report["ambiguous"] and report["status"] == "partial_results"
    assert report["lookup_attempts"][0]["matched_cid_count"] == 2


@pytest.mark.parametrize("limit", [1, 2, 3])
def test_consented_provider_result_is_not_crowded_out_by_broad_local_partial_matches(limit):
    with patch("requests.get", side_effect=[response(cid_payload(241)), response(property_payload({"CID": 241, "SMILES": "c1ccccc1", "Title": "Provider Benzene"}))]):
        report = search_compounds("benz", allow_external=True, limit=limit)
    assert len(report["candidates"]) <= limit
    assert any(candidate["source_kind"] == "pubchem" for candidate in report["candidates"])
    assert report["truncated"]


def test_exact_local_and_provider_candidates_keep_distinct_provenance_when_both_fit():
    with patch("requests.get", side_effect=[response(cid_payload(2244)), response(property_payload({"CID": 2244, "SMILES": "CC(=O)Oc1ccccc1C(=O)O", "Title": "Aspirin"}))]):
        report = search_compounds("aspirin", allow_external=True, limit=2)
    assert [candidate["source_kind"] for candidate in report["candidates"]] == ["local_illustrative", "pubchem"]
    assert len({candidate["candidate_id"] for candidate in report["candidates"]}) == 2
    assert report["candidates"][0]["source_url"] is None
    assert report["candidates"][1]["source_url"].endswith("/2244")
