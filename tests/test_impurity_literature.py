"""Mocked PubMed metadata checks; no external calls or scientific adjudication."""
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import requests

import core.impurity_literature as literature
from core.impurity_literature import search_impurity_literature


_REAL_THROTTLE = literature._throttle


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(literature, "_throttle", lambda: None)


def response(payload=None, *, status=200, text=None):
    value = requests.Response()
    value.status_code = status
    value._content = (text if text is not None else json.dumps(payload)).encode()
    value.headers["Content-Type"] = "application/json"
    return value


def search_result(*identifiers, total=None, **extra):
    return {"esearchresult": {"count": str(len(identifiers) if total is None else total),
                              "idlist": list(identifiers), **extra}}


def summary_record(pmid="123456", **extra):
    return {"uid": pmid, "title": "Synthetic assay candidate, not a verified outcome.",
            "fulljournalname": "Synthetic journal", "pubdate": "2025 Jan",
            "articleids": [{"idtype": "doi", "value": "10.1234/example"}], **extra}


def summaries(*identifiers, **overrides):
    result = {"uids": list(identifiers), **{pmid: summary_record(pmid) for pmid in identifiers}}
    result.update(overrides)
    return {"result": result}


def test_call_without_consent_is_local_and_has_no_network_side_effects():
    with patch("requests.get", side_effect=AssertionError("No consent")) as get:
        report = search_impurity_literature("PRIVATE-CANDIDATE-1")
    assert get.call_count == 0
    assert report["status"] == "not_requested"
    assert report["external_performed"] is False
    assert report["records"] == []
    assert report["fetched_at_utc"] is None
    assert report["automatic_truth_extraction"] is False


@pytest.mark.parametrize("query", [None, 42, "", "  ", "x" * 513, "bad\nquery", "bad\x00query",
    "bad\u202equery", "bad\ud800query", 'caffeine" OR asthma', "name[All Fields]", "name\\query"])
def test_invalid_or_query_language_input_does_not_transmit(query):
    with patch("requests.get", side_effect=AssertionError("Invalid input")) as get:
        report = search_impurity_literature(query, allow_external=True)
    assert get.call_count == 0
    assert report["status"] == "invalid_input"
    assert report["external_performed"] is False
    assert report["records"] == []


@pytest.mark.parametrize("options", [{"allow_external": 1}, {"allow_external": "true"},
    {"limit": True}, {"limit": 0}, {"limit": 11}, {"limit": 1.5}])
def test_invalid_option_types_never_restore_consent(options):
    with patch("requests.get", side_effect=AssertionError("Invalid options")) as get:
        report = search_impurity_literature("Synthetic name", **options)
    assert get.call_count == 0
    assert report["status"] == "invalid_input"


def test_fixed_official_endpoints_bounded_metadata_and_explicit_query_attribution():
    with patch("requests.get", side_effect=[response(search_result("123456")), response(summaries("123456"))]) as get:
        report = search_impurity_literature(" Salicylic   acid ", allow_external=True, limit=5)
    assert report["status"] == "matches"
    assert report["query"] == " Salicylic   acid "
    assert report["search_expression"].startswith('"Salicylic acid"[Title/Abstract] AND (')
    assert all(term in report["search_expression"] for term in ("impurit*", "degrad*", "genotox*", "mutagen*", "Ames"))
    assert [call.args[0] for call in get.call_args_list] == [literature.ESEARCH_URL, literature.ESUMMARY_URL]
    assert get.call_count == 2
    for call in get.call_args_list:
        assert call.kwargs["allow_redirects"] is False
        assert call.kwargs["timeout"] == (3.05, 8)
        assert call.kwargs["params"]["retmode"] == "json"
        assert call.kwargs["params"]["db"] == "pubmed"
        assert "api_key" not in call.kwargs["params"]
        assert "email" not in call.kwargs["params"]
    assert get.call_args_list[0].kwargs["params"]["retmax"] == 5
    assert get.call_args_list[1].kwargs["params"]["id"] == "123456"
    record, = report["records"]
    assert record == {"pmid": "123456", "title": "Synthetic assay candidate, not a verified outcome.",
        "journal": "Synthetic journal", "published": "2025 Jan", "url": "https://pubmed.ncbi.nlm.nih.gov/123456/",
        "doi": "10.1234/example", "review_status": "unreviewed", "source_kind": "automated_bibliographic_candidate"}
    assert report["external_performed"] and report["fetched_at_utc"]
    assert report["automatic_truth_extraction"] is False
    assert report["partial"] is False
    assert report["error"] is None
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_previous_consent_is_not_reused_for_another_query_or_call():
    with patch("requests.get", return_value=response(search_result())) as get:
        first = search_impurity_literature("Public synthetic candidate", allow_external=True)
        second = search_impurity_literature("PRIVATE-CANDIDATE-2")
    assert first["status"] == "not_found"
    assert second["status"] == "not_requested"
    assert get.call_count == 1


def test_actual_zero_hits_is_search_metadata_only_not_negative_study_evidence():
    with patch("requests.get", return_value=response(search_result())) as get:
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert get.call_count == 1
    assert report["status"] == "not_found" and report["provider_total"] == 0
    assert report["records"] == [] and report["error"] is None
    assert report["limitations"]
    assert "overall_genotoxicity_conclusion" not in report
    assert "ich_m7_class" not in report


@pytest.mark.parametrize("payload", [None, [], {"error": "provider failure"}, {},
    {"esearchresult": None}, {"esearchresult": {"count": "1"}},
    {"esearchresult": {"count": "1", "idlist": {}}},
    {"esearchresult": {"count": "NaN", "idlist": []}},
    {"esearchresult": {"count": False, "idlist": []}},
    search_result(total=3), search_result("123456", total=0),
    search_result("not-a-pmid"), search_result("0"), search_result("00123"),
    search_result("123456", errorlist={"phrasesnotfound": ["No query phrase"]}),
])
def test_malformed_search_responses_are_errors_rather_than_no_study_findings(payload):
    with patch("requests.get", return_value=response(payload)) as get:
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert get.call_count == 1
    assert report["status"] == "error"
    assert report["records"] == []
    assert report["error"]


@pytest.mark.parametrize("first", [response(status=429), response(status=500), response(status=302), response(text="not JSON")])
def test_http_and_json_failure_preserve_unknown_state(first):
    with patch("requests.get", return_value=first):
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert report["status"] == "error"
    assert report["external_performed"] is True
    assert report["records"] == []


def test_network_exception_text_does_not_escape_or_expose_request_details():
    secret_error = "PRIVATE-PROXY-TOKEN-DO-NOT-ECHO"
    with patch("requests.get", side_effect=requests.ConnectionError(secret_error)):
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert report["status"] == "error" and report["error"]["code"] == "network_error"
    assert secret_error not in json.dumps(report)


def test_summary_network_failure_is_not_a_zero_result():
    with patch("requests.get", side_effect=[response(search_result("123456")), requests.Timeout("read timed out")]) as get:
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert get.call_count == 2
    assert report["provider_total"] == 1
    assert report["status"] == "error" and report["error"]["code"] == "network_error"
    assert report["records"] == []


@pytest.mark.parametrize("payload", [{}, {"result": []}, {"result": {}},
    {"result": {"uids": []}}, {"result": {"uids": "123456"}},
    summaries("123456", **{"123456": {"uid": "999999", "title": "Wrong source identifier"}}),
    summaries("123456", **{"123456": {"uid": "123456", "title": ""}}),
    summaries("123456", **{"123456": {"uid": "123456", "error": "Retracted metadata"}}),
    summaries("999999"),
])
def test_unverified_summary_shapes_and_identifier_binding_do_not_become_candidates(payload):
    with patch("requests.get", side_effect=[response(search_result("123456")), response(payload)]):
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert report["status"] == "error"
    assert report["records"] == []


def test_partial_verified_metadata_is_retained_with_explicit_warning():
    data = summaries("123456", "234567", **{"234567": {"uid": "234567", "title": ""}})
    with patch("requests.get", side_effect=[response(search_result("123456", "234567")), response(data)]):
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert report["status"] == "matches" and report["partial"] is True
    assert report["error"]["code"] == "partial_metadata"
    assert [record["pmid"] for record in report["records"]] == ["123456"]


def test_result_bounds_deduplication_and_no_unrequested_identifiers():
    ids = ["123456", "123456", "234567", "345678"]
    data = summaries("234567", "123456", "999999")
    with patch("requests.get", side_effect=[response(search_result(*ids, total=100)), response(data)]) as get:
        report = search_impurity_literature("Synthetic name", allow_external=True, limit=2)
    assert get.call_args_list[1].kwargs["params"]["id"] == "123456,234567"
    assert [record["pmid"] for record in report["records"]] == ["123456", "234567"]
    assert report["truncated"] is True and report["provider_total"] == 100
    assert report["partial"] is True


def test_metadata_is_plain_bounded_text_and_links_are_never_taken_from_provider_fields():
    title = '<i>Ames</i> &amp; mutagenicity<script>discard this</script>\u202e\nresults'
    data = summaries("123456", **{"123456": summary_record(title=title, fulljournalname="J" * 600,
        pubdate="D" * 300, url="https://evil.invalid/", articleids=[
            {"idtype": "doi", "value": "https://evil.invalid/"}, {"idtype": "doi", "value": "10.1234/real"}])})
    with patch("requests.get", side_effect=[response(search_result("123456")), response(data)]):
        report = search_impurity_literature("Synthetic name", allow_external=True)
    record, = report["records"]
    assert record["title"] == "Ames & mutagenicity results"
    assert len(record["journal"]) == 300 and len(record["published"]) == 100
    assert record["url"] == "https://pubmed.ncbi.nlm.nih.gov/123456/"
    assert record["doi"] == "10.1234/real"
    assert record["review_status"] == "unreviewed"
    assert not any(key in record for key in ("reported_result", "genotoxicity", "risk", "safe", "identity_verified"))


def test_query_warnings_are_bounded_metadata_and_not_interpreted_as_assay_results():
    warnings = {"outputmessages": ["<b>Query interpretation warning</b>"]}
    with patch("requests.get", side_effect=[response(search_result(warninglist=warnings)), response({})]) as get:
        report = search_impurity_literature("Synthetic name", allow_external=True)
    assert get.call_count == 1
    assert report["provider_warnings"] == ["Query interpretation warning"]
    assert report["status"] == "not_found"


def test_missing_optional_dependency_leaves_the_catalogue_usable(monkeypatch):
    monkeypatch.setattr(literature, "requests", None)
    report = search_impurity_literature("Synthetic name", allow_external=True)
    assert report["status"] == "error"
    assert report["external_performed"] is False
    assert report["error"]["code"] == "dependency_unavailable"


def test_process_pacing_wait_is_bounded_and_contains_no_query_data(monkeypatch):
    monkeypatch.setattr(literature, "_LAST_REQUEST", 10.0)
    clock = SimpleNamespace(monotonic=Mock(side_effect=[10.1, 10.35]), sleep=Mock())
    monkeypatch.setattr(literature, "time", clock)
    _REAL_THROTTLE()
    assert clock.sleep.call_count == 1
    assert clock.sleep.call_args.args[0] == pytest.approx(0.25)
    assert literature._LAST_REQUEST == 10.35
