"""Opt-in retrieval binds exact graphs and distinguishes records from links."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from core import substance_sources as sources
from core.compendial import PHARMACOPEIA_DB
from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from core.qsar import assess_mutagenicity


SMILES = "Cn1c(=O)c2c(ncn2C)n(C)c1=O"
SECRET = "CONFIDENTIAL-project-label"


def target(smiles=SMILES, name=SECRET):
    return sources.make_source_targets(name, assess_mutagenicity(smiles), None)[0]


def properties(cid=2519, smiles=SMILES):
    return {"PropertyTable": {"Properties": [{"CID": cid, "SMILES": smiles,
        "IUPACName": "1,3,7-trimethylpurine-2,6-dione", "MolecularFormula": "C8H10N4O2",
        "MolecularWeight": "194.19", "ExactMass": 194.0804, "XLogP": -0.1,
        "Charge": 0, "HBondDonorCount": 0, "HBondAcceptorCount": 3, "TPSA": 61.8}]}}


def annotation(cid=2519, heading="Toxicity", value="Synthetic provider annotation", **kwargs):
    info = {"ReferenceNumber": 1, "Value": {"StringWithMarkup": [{"String": value}]},
        "Reference": ["Synthetic citation"], "ExtendedReference": [{"DOI": "10.0000/synthetic", "PMID": "123"}]}
    info.update(kwargs)
    return {"Record": {"RecordType": "CID", "RecordNumber": cid,
        "Reference": [{"ReferenceNumber": 1, "SourceName": "Synthetic authoritative source",
            "SourceID": "SYN-1", "Name": "Synthetic reference title", "URL": "https://example.org/source",
            "LicenseNote": "Synthetic licence", "LicenseURL": "https://example.org/license"}],
        "Section": [{"TOCHeading": heading, "Information": [info]}]}}


class Response:
    def __init__(self, payload=None, *, status=200, raw=None, url=None, headers=None):
        self.payload, self.status_code, self.override_url = payload, status, url
        self.raw = raw if raw is not None else json.dumps(payload, allow_nan=False).encode()
        self.headers = {"Content-Type": "application/json", **(headers or {})}
        self.url = url
        self.closed = False

    def iter_content(self, chunk_size):
        for offset in range(0, len(self.raw), chunk_size):
            yield self.raw[offset:offset + chunk_size]

    def close(self):
        self.closed = True


@pytest.fixture
def provider(monkeypatch):
    calls, responses = [], []

    def request(method, url, **kwargs):
        calls.append({"method": method, "url": url, **deepcopy(kwargs)})
        assert responses, "Unexpected request beyond the synthetic response inventory"
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if response.url is None:
            response.url = url
        return response

    monkeypatch.setattr(sources.requests, "request", request)
    monkeypatch.setattr(sources.time, "sleep", lambda delay: None)
    return calls, responses


def complete(provider, *, requested=(2519,), props=None, annotations=None):
    _calls, responses = provider
    responses.extend([Response({"IdentifierList": {"CID": list(requested)}}), Response(props or properties())])
    responses.extend(Response(value) for value in (annotations or [annotation(heading=heading) for heading in sources._HEADINGS]))


def test_targets_preserve_parent_related_scope_and_unknown_codes_without_external_access(provider):
    assessment = assess_mutagenicity("CC(=O)Nc1ccc(O)cc1")
    review = build_pharmacopoeial_review("paracetamol", assessment["canonical_smiles"])
    inventory = build_impurity_inventory(review)
    before = deepcopy((assessment, inventory))
    targets = sources.make_source_targets(SECRET, assessment, inventory)
    assert len(targets) == len(inventory["rows"]) + 1 == 9
    assert targets[0]["target_id"] == "parent" and targets[0]["role"] == "parent"
    assert targets[0]["name"] == SECRET and targets[0]["queryable"] is True
    assert [item["target_id"] for item in targets[1:]] == [row["row_id"] for row in inventory["rows"]]
    assert sum(item["queryable"] for item in targets[1:]) == 5
    assert all(item["canonical_smiles"] is None for item in targets if not item["queryable"])
    assert all(item["target_fingerprint"] == sources.target_fingerprint(item) for item in targets)
    assert provider[0] == [] and (assessment, inventory) == before


@pytest.mark.parametrize("mutation", [
    lambda inv: inv["parent_context"]["input"].update(canonical_smiles="CCO"),
    lambda inv: inv.update(inventory_fingerprint="corrupt"),
    lambda inv: inv["rows"].append(deepcopy(inv["rows"][0])),
    lambda inv: inv.update(customer_sample_status="observed"),
    lambda inv: inv.update(parent_dose_is_impurity_exposure=True),
])
def test_stale_or_corrupt_inventory_retains_visible_but_unqueryable_related_targets(mutation):
    assessment = assess_mutagenicity("CC(=O)Nc1ccc(O)cc1")
    inventory = build_impurity_inventory(build_pharmacopoeial_review("paracetamol", assessment["canonical_smiles"]))
    mutation(inventory)
    assert sources.validate_inventory_context(assessment, inventory) is False
    targets = sources.make_source_targets("paracetamol", assessment, inventory)
    assert targets[0]["queryable"] is True
    assert len(targets) == len(inventory["rows"]) + 1
    assert not any(item["queryable"] for item in targets[1:])


def test_identity_conflict_and_unsupported_parent_never_become_name_based_queries(provider):
    assessment = assess_mutagenicity(PHARMACOPEIA_DB["Brivaracetam"]["smiles"])
    inventory = build_impurity_inventory(build_pharmacopoeial_review("Brivaracetam", assessment["canonical_smiles"]))
    targets = sources.make_source_targets("Brivaracetam", assessment, inventory)
    conflict = next(item for item in targets if item["name"] == "2-Bromobutyryl chloride")
    assert conflict["queryable"] is False and conflict["identity_status"] == "identity_conflict"
    report = sources.lookup_substance_sources(conflict, allow_external=True)
    assert report["status"] == "target_unavailable" and not report["lookup_attempts"]
    assert sources.validate_source_review(report, conflict) is True
    invalid = sources.make_source_targets("known name", assess_mutagenicity("CCO trailing name"), inventory)
    assert not any(item["queryable"] for item in invalid)
    assert provider[0] == []


@pytest.mark.parametrize("consent", [False, None, "yes", 1])
def test_external_consent_must_be_explicit_true_and_discovery_links_never_count_as_data(provider, consent):
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=consent)
    assert report["status"] == "consent_required" and report["records"] == []
    assert report["lookup_attempts"] == report["provider_snapshots"] == []
    assert sources.validate_source_review(report, selected)
    assert all(link["source_kind"] == "discovery_link" and link["retrieval_status"] == "not_retrieved" for link in report["discovery_links"])
    assert SECRET not in json.dumps(report["discovery_links"])
    assert provider[0] == []


def test_complete_lookup_sends_only_smiles_and_rebuilds_bound_properties_and_annotation_references(provider):
    complete(provider)
    selected = target()
    before = deepcopy(selected)
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "source_records_loaded"
    assert report["binding"]["matched_cids"] == [2519]
    assert len(report["records"]) == 12 and len(report["lookup_attempts"]) == 5
    assert sources.validate_source_review(report, selected)
    calls, responses = provider
    assert not responses and len(calls) == 5
    assert calls[0]["method"] == "POST" and calls[0]["data"] == {"smiles": selected["canonical_smiles"]}
    assert calls[0]["params"]["identity_type"] == "same_stereo_isotope"
    assert SECRET not in json.dumps(calls)
    assert all(call["allow_redirects"] is False and call["stream"] is True for call in calls)
    assert all(call["url"].startswith(sources.PUBCHEM_BASE + "/rest/") for call in calls)
    assert all(record["cid"] == 2519 and record["target_fingerprint"] == selected["target_fingerprint"] for record in report["records"])
    assert all(record["original_source_reviewed"] is False and record["scientific_validity_established"] is False for record in report["records"])
    descriptor = next(record for record in report["records"] if record["field"] == "MolecularWeight")
    assert descriptor["computed"] is True and descriptor["value"] == "194.19" and descriptor["units"] == "g/mol"
    annotated = next(record for record in report["records"] if record["kind"] == "pubchem_annotation")
    assert annotated["underlying_references"][0]["source_name"] == "Synthetic authoritative source"
    assert annotated["underlying_references"][0]["license"]["LicenseNote"] == "Synthetic licence"
    assert annotated["extended_references"][0]["DOI"] == "10.0000/synthetic"
    assert selected == before and json.loads(json.dumps(report, allow_nan=False)) == report


@pytest.mark.parametrize("change", [
    lambda row: row.update(CID=999),
    lambda row: row.update(SMILES="CCO"),
    lambda row: (row.pop("SMILES"), row.update(ConnectivitySMILES=SMILES)),
    lambda row: row.update(SMILES="C[C@H](O)F"),
])
def test_missing_foreign_or_nonexact_returned_isomeric_graph_withholds_all_facts(provider, change):
    props = properties()
    change(props["PropertyTable"]["Properties"][0])
    complete(provider, props=props)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "binding_failed" and report["records"] == []
    assert len(provider[0]) == 2
    assert sources.validate_source_review(report, selected)


@pytest.mark.parametrize("identifiers", [[True], ["2519"], [0], [2519, 2519]])
def test_malformed_cids_never_drive_property_or_annotation_requests(provider, identifiers):
    provider[1].append(Response({"IdentifierList": {"CID": identifiers}}))
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "binding_failed" and report["records"] == []
    assert len(provider[0]) == 1 and sources.validate_source_review(report, selected)


def test_multiple_exact_cids_and_cid_overflow_are_ambiguous_without_arbitrary_first_selection(provider):
    props = properties()
    other = deepcopy(props["PropertyTable"]["Properties"][0])
    other["CID"] = 999
    props["PropertyTable"]["Properties"].append(other)
    complete(provider, requested=(2519, 999), props=props)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "ambiguous_identity" and report["records"] == []
    assert len(provider[0]) == 2 and sources.validate_source_review(report, selected)
    provider[0].clear()
    provider[1].clear()
    provider[1].append(Response({"IdentifierList": {"CID": [1, 2, 3, 4]}}))
    overflow = sources.lookup_substance_sources(selected, allow_external=True)
    assert overflow["status"] == "ambiguous_identity" and overflow["truncation"]["cids"] is True
    assert overflow["records"] == [] and len(provider[0]) == 1
    assert sources.validate_source_review(overflow, selected)


@pytest.mark.parametrize("response,status", [
    (Response(status=404), "not_found"), (Response(status=503), "lookup_error"),
    (Response(status=302, headers={"Location": "https://example.org/evil"}), "lookup_error"),
    (Response({"IdentifierList": {"CID": [2519]}}, url="https://example.org/evil"), "lookup_error"),
    (Response(raw=b'{"IdentifierList":{"CID":[2519]},"IdentifierList":{}}'), "lookup_error"),
    (Response(raw=b'{"value":NaN}'), "lookup_error"),
    (Response(raw=b'{"unsafe":"\\ud800"}'), "lookup_error"),
    (Response(raw=b'[]'), "lookup_error"),
])
def test_provider_errors_redirects_and_malicious_payloads_remain_retrieval_failures(provider, response, status):
    provider[1].append(deepcopy(response))
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == status and report["records"] == []
    assert len(provider[0]) == 1
    assert sources.validate_source_review(report, selected)


def test_streamed_response_size_and_deadline_limits_are_explicit(provider, monkeypatch):
    provider[1].append(Response(raw=b"x" * 101))
    monkeypatch.setattr(sources, "MAX_RESPONSE_BYTES", 100)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["records"] == [] and report["lookup_attempts"][0]["error_code"] == "response_size_limit"
    assert sources.validate_source_review(report, selected)
    provider[0].clear()
    provider[1].append(Response({"IdentifierList": {"CID": [2519]}}))
    monkeypatch.setattr(sources, "time", SimpleNamespace(monotonic=lambda: 50.0, sleep=lambda value: None))
    monkeypatch.setattr(sources, "REQUEST_BUDGET_SECONDS", 0)
    timed_out = sources.lookup_substance_sources(selected, allow_external=True)
    assert provider[0] == [] and timed_out["records"] == []
    assert timed_out["lookup_attempts"][0]["status"] == "budget_exhausted"
    assert sources.validate_source_review(timed_out, selected)


def test_annotation_cid_scope_is_not_inferred_from_a_successful_http_response(provider):
    complete(provider, annotations=[annotation(cid=999, value="DO NOT BIND"), annotation(), annotation(heading="Safety and Hazards")])
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "partial"
    assert "annotation_record_cid_mismatch" in report["source_issues"]
    assert "DO NOT BIND" not in json.dumps(report["records"])
    assert sources.validate_source_review(report, selected)


def test_missing_and_unsafe_reference_links_remain_unresolved_unfetched_metadata(provider):
    payload = annotation(heading="Pharmacology and Biochemistry", ReferenceNumber=[1, 999])
    payload["Record"]["Reference"][0]["URL"] = "javascript:alert(1)"
    complete(provider, annotations=[payload, annotation(), annotation(heading="Safety and Hazards")])
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    records = [record for record in report["records"] if record["kind"] == "pubchem_annotation"]
    refs = records[0]["underlying_references"]
    assert refs[0]["url"] is None and refs[0]["raw_reference"]["URL"] == "javascript:alert(1)"
    assert refs[1]["resolution_status"] == "unresolved" and refs[1]["source_name"] is None
    assert all(ref["original_source_reviewed"] is False for ref in refs)
    assert len(provider[0]) == 5 and all("example.org" not in call["url"] for call in provider[0])
    assert sources.validate_source_review(report, selected)


def test_record_and_value_caps_are_audited_instead_of_silent_complete_coverage(provider):
    payload = annotation(heading="Pharmacology and Biochemistry", value="a" * (sources.MAX_TEXT_LENGTH + 1))
    payload["Record"]["Section"][0]["Information"] *= sources.MAX_RECORDS + 1
    complete(provider, annotations=[payload, annotation(), annotation(heading="Safety and Hazards")])
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert len(report["records"]) == sources.MAX_RECORDS
    assert report["status"] == "partial"
    assert report["truncation"]["records"] is report["truncation"]["text_values"] is True
    record = next(record for record in report["records"] if record["kind"] == "pubchem_annotation")
    assert record["value_truncated"] is True and len(record["value"]) == sources.MAX_TEXT_LENGTH
    assert record["original_value_length"] == sources.MAX_TEXT_LENGTH + 1
    assert sources.validate_source_review(report, selected)


def test_global_cap_retains_annotation_breadth_instead_of_only_the_first_heading(provider):
    payloads = []
    for heading in sources._HEADINGS:
        payload = annotation(heading=heading)
        template = payload["Record"]["Section"][0]["Information"][0]
        payload["Record"]["Section"][0]["Information"] = [
            {**deepcopy(template), "Name": f"{heading} synthetic fact {index}"} for index in range(35)]
        payloads.append(payload)
    complete(provider, annotations=payloads)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    annotations = [record for record in report["records"] if record["kind"] == "pubchem_annotation"]
    counts = [sum(record["heading"] == heading for record in annotations) for heading in sources._HEADINGS]
    assert min(counts) >= 10 and max(counts) - min(counts) <= 1
    assert report["status"] == "partial" and report["truncation"]["records"] is True
    assert sources.validate_source_review(report, selected)


def test_unrequested_same_cid_annotation_headings_are_withheld_with_explicit_partial_status(provider):
    complete(provider, annotations=[annotation(heading="Unrequested heading", value="OUTSIDE SCOPE") for _ in sources._HEADINGS])
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "partial"
    assert len(report["records"]) == 9 and all(record["kind"] == "computed_property" for record in report["records"])
    assert "annotation_requested_heading_missing" in report["source_issues"]
    assert "annotation_outside_requested_heading_ignored" in report["source_issues"]
    assert "OUTSIDE SCOPE" not in json.dumps(report["records"])
    assert sources.validate_source_review(report, selected)
    report["status"] = "source_records_loaded"
    assert sources.validate_source_review(report, selected) is False


@pytest.mark.parametrize("include_outside", [False, True])
def test_exact_requested_nested_subtree_is_kept_without_ancestor_sibling_or_prefix_matches(provider, include_outside):
    payloads = []
    for heading in sources._HEADINGS:
        payload = annotation(heading=heading, value="IN SCOPE")
        requested = payload["Record"]["Section"][0]
        child = deepcopy(requested["Information"][0])
        child["Value"]["StringWithMarkup"][0]["String"] = "IN SCOPE DETAIL"
        requested["Section"] = [{"TOCHeading": "Detail", "Information": [child]}]
        outside = deepcopy(child)
        outside["Value"]["StringWithMarkup"][0]["String"] = "OUTSIDE SCOPE"
        wrapper = {"TOCHeading": "Enclosing topic", "Section": [requested]}
        if include_outside:
            wrapper["Information"] = [outside]
            wrapper["Section"].append({"TOCHeading": heading + " extra", "Information": [deepcopy(outside)]})
        payload["Record"]["Section"] = [wrapper]
        payloads.append(payload)
    complete(provider, annotations=payloads)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    annotations = [record for record in report["records"] if record["kind"] == "pubchem_annotation"]
    assert len(annotations) == 6 and {record["value"] for record in annotations} == {"IN SCOPE", "IN SCOPE DETAIL"}
    assert all(any(heading in record["heading"].split(" / ") for heading in sources._HEADINGS) for record in annotations)
    assert report["status"] == ("partial" if include_outside else "source_records_loaded")
    assert ("annotation_outside_requested_heading_ignored" in report["source_issues"]) == include_outside
    assert sources.validate_source_review(report, selected)


@pytest.mark.parametrize("mutation", [
    lambda report: report["records"][0].update(value="fabricated value"),
    lambda report: report["records"][0].update(cid=999),
    lambda report: report["records"][0].update(source_url="https://example.org/foreign"),
    lambda report: report["records"][0].update(original_source_reviewed=True),
    lambda report: report["records"][0].update(kind="official_monograph"),
    lambda report: report["binding"]["cid_checks"][0].update(graph_fingerprint="corrupt"),
    lambda report: report["target"].update(name="Other parent"),
    lambda report: report["discovery_links"][0].update(retrieval_status="loaded"),
    lambda report: report["lookup_attempts"][0].update(method="GET"),
    lambda report: report.update(transmitted_query={"type": "name", "value": SECRET}),
    lambda report: report.update(status=[]),
    lambda report: report.update(limitations=[]),
    lambda report: report.update(source_checked_on="2050-01-01"),
])
def test_pure_validator_rejects_stale_cross_target_or_tampered_records_without_network(provider, mutation):
    complete(provider)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    before = deepcopy(report)
    calls = len(provider[0])
    mutation(report)
    assert sources.validate_source_review(report, selected) is False
    assert sources.validate_source_review(before, target("CCO")) is False
    assert len(provider[0]) == calls


def test_all_annotation_404s_keep_computed_properties_and_explicit_partial_status(provider):
    provider[1].extend([Response({"IdentifierList": {"CID": [2519]}}), Response(properties())] + [Response(status=404) for _ in range(3)])
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "partial" and len(report["records"]) == 9
    assert all(record["kind"] == "computed_property" for record in report["records"])
    assert report["source_issues"] == ["annotation_headings_not_all_retrieved"]
    assert sources.validate_source_review(report, selected)


def test_invalid_numeric_descriptors_are_not_promoted_as_computed_property_values(provider):
    props = properties()
    props["PropertyTable"]["Properties"][0]["MolecularWeight"] = "SAFE Class 5"
    complete(provider, props=props)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    assert report["status"] == "partial" and "property_value_invalid" in report["source_issues"]
    assert not any(record["kind"] == "computed_property" for record in report["records"])
    assert sources.validate_source_review(report, selected)


def test_successful_attempt_without_its_raw_provider_snapshot_cannot_validate(provider):
    complete(provider)
    selected = target()
    report = sources.lookup_substance_sources(selected, allow_external=True)
    report["provider_snapshots"].pop()
    binding, records, truncation, errors, status = sources._derive(selected, report["provider_snapshots"])
    report.update(binding=binding, records=records, truncation=truncation, source_issues=errors, status=status)
    assert sources.validate_source_review(report, selected) is False
