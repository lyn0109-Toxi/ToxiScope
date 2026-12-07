"""Opt-in PubMed bibliographic candidates; no automatic study adjudication.

Only two fixed, public NCBI E-utilities are used. Returned metadata is not
converted into impurity occurrence, a genotoxicity result, or customer evidence.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
import re
from threading import Lock
import time
import unicodedata
from typing import Any

try:
    import requests
except ImportError:  # importing the UI must still permit offline catalogue use
    requests = None


SCHEMA = "impurity-literature-search.v1"
DOCUMENTATION_URL = "https://www.ncbi.nlm.nih.gov/books/NBK25499/"
ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
MAX_QUERY_LENGTH = 512
_PMID = re.compile(r"[1-9][0-9]{0,11}\Z", re.ASCII)
_REQUEST_LOCK = Lock()
_LAST_REQUEST = 0.0
_REQUEST_INTERVAL = 0.35  # NCBI's anonymous allowance is at most 3 calls/second.
_LIMITATIONS = (
    "PubMed results are automated bibliographic candidates, not reviewed source evidence or a complete literature review.",
    "Titles and metadata do not establish an impurity's occurrence, chemical identity, experimental outcome, safety or ICH M7 classification.",
    "No abstracts or full study reports are retrieved, and no positive/negative genotoxicity result is extracted automatically.",
    "No result, a truncated list, an unavailable service or a malformed response does not establish absence of impurities, studies or genotoxicity.",
    "A search term is sent to NCBI only for the explicitly consented call; consent is not stored by this client.",
)


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.ignored += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.ignored:
            self.ignored -= 1

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def _plain(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    parser = _PlainText()
    parser.feed(value[: limit * 4])
    cleaned = "".join(parser.parts)
    cleaned = "".join(" " if unicodedata.category(character).startswith("C") else character for character in cleaned)
    return " ".join(cleaned.split())[:limit]


def _error(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _throttle() -> None:
    global _LAST_REQUEST
    with _REQUEST_LOCK:
        delay = _REQUEST_INTERVAL - (time.monotonic() - _LAST_REQUEST)
        if delay > 0:
            time.sleep(min(delay, _REQUEST_INTERVAL))
        _LAST_REQUEST = time.monotonic()


def _request_json(url: str, params: dict[str, Any]):
    _throttle()
    try:
        response = requests.get(url, params=params, timeout=(3.05, 8),
            headers={"Accept": "application/json", "User-Agent": "ToxiScope-ImpurityEvidence/1.0"},
            allow_redirects=False)
    except requests.RequestException:
        # Exception messages can include a confidential query URL; never log or
        # return the raw exception or response body.
        return None, _error("network_error", "The PubMed service could not be reached. Local records remain available.")
    if type(response.status_code) is not int or response.status_code != 200:
        return None, _error("http_error", "PubMed did not return a successful response. This is not an absence-of-evidence result.")
    try:
        payload = response.json()
    except (ValueError, TypeError):
        return None, _error("invalid_json", "The PubMed response was not valid JSON.")
    if not isinstance(payload, dict):
        return None, _error("invalid_response", "The PubMed response format could not be verified.")
    if payload.get("error"):
        return None, _error("provider_error", "PubMed reported a service or query error.")
    return payload, None


def _count(value: Any) -> int | None:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value, re.ASCII):
        return int(value)
    if type(value) is int and 0 <= value <= 999_999_999_999:
        return value
    return None


def _record(pmid: str, value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict) or value.get("error") or value.get("uid") != pmid:
        return None
    title = _plain(value.get("title"), 1200)
    if not title:
        return None
    doi = None
    article_ids = value.get("articleids")
    if isinstance(article_ids, list):
        for identifier in article_ids[:30]:
            if isinstance(identifier, dict) and identifier.get("idtype") == "doi":
                candidate = _plain(identifier.get("value"), 400)
                if re.fullmatch(r"10\.[0-9]{4,9}/[^\s<>\"\[\]]+", candidate, re.ASCII):
                    doi = candidate
                    break
    return {
        "pmid": pmid, "title": title,
        "journal": _plain(value.get("fulljournalname") or value.get("source"), 300),
        "published": _plain(value.get("pubdate"), 100),
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", "doi": doi,
        "review_status": "unreviewed", "source_kind": "automated_bibliographic_candidate",
    }


def search_impurity_literature(query, *, allow_external=False, limit=5) -> dict[str, Any]:
    """Discover metadata after per-call consent; do not infer scientific facts."""
    report = {
        "schema": SCHEMA, "query": query if isinstance(query, str) else None,
        "search_expression": None, "status": "not_requested", "records": [],
        "external_performed": False, "automatic_truth_extraction": False,
        "partial": False, "truncated": False, "provider_total": None,
        "fetched_at_utc": None, "provider_warnings": [], "error": None,
        "documentation_url": DOCUMENTATION_URL, "limitations": list(_LIMITATIONS),
    }
    if type(allow_external) is not bool or type(limit) is not int or not 1 <= limit <= 10:
        report.update(status="invalid_input", error=_error("invalid_options", "Consent must be a Boolean and limit must be an integer from 1 to 10."))
        return report
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_LENGTH:
        report.update(status="invalid_input", error=_error("invalid_query", "Use a nonempty substance name or CAS identifier of at most 512 characters."))
        return report
    try:
        query.encode("utf-8")
    except UnicodeEncodeError:
        report.update(status="invalid_input", error=_error("invalid_query", "The search term must contain valid UTF-8 text."))
        return report
    if any(unicodedata.category(character).startswith("C") for character in query) or any(character in query for character in '\\"[]'):
        report.update(status="invalid_input", error=_error("invalid_query", "Use a substance name or CAS identifier, not control characters or an Entrez query expression."))
        return report
    phrase = " ".join(query.split())
    expression = f'"{phrase}"[Title/Abstract] AND (impurit*[Title/Abstract] OR degrad*[Title/Abstract] OR genotox*[Title/Abstract] OR mutagen*[Title/Abstract] OR Ames[Title/Abstract])'
    report["search_expression"] = expression
    if not allow_external:
        return report
    if requests is None:
        report.update(status="error", error=_error("dependency_unavailable", "The requests dependency is unavailable; local records remain available."))
        return report
    report["external_performed"] = True
    search, error = _request_json(ESEARCH_URL, {"db": "pubmed", "term": expression, "retmode": "json", "retmax": limit, "sort": "relevance", "tool": "ToxiScope"})
    if error:
        report.update(status="error", error=error)
        return report
    result = search.get("esearchresult")
    if not isinstance(result, dict) or result.get("errorlist"):
        report.update(status="error", error=_error("invalid_search_response", "The PubMed search result could not be verified."))
        return report
    total, raw_ids = _count(result.get("count")), result.get("idlist")
    if total is None or not isinstance(raw_ids, list):
        report.update(status="error", error=_error("invalid_search_response", "The PubMed result count or identifier list was malformed."))
        return report
    report["provider_total"] = total
    warnings = result.get("warninglist")
    if isinstance(warnings, dict):
        report["provider_warnings"] = [_plain(item, 500) for values in list(warnings.values())[:10]
            for item in (values[:10] if isinstance(values, list) else [values]) if _plain(item, 500)]
    identifiers = []
    rejected = 0
    for identifier in raw_ids[:100]:
        if not isinstance(identifier, str) or not _PMID.fullmatch(identifier) or identifier in identifiers:
            rejected += 1
        else:
            identifiers.append(identifier)
        if len(identifiers) == limit:
            break
    if not identifiers:
        if total == 0 and not raw_ids:
            report.update(status="not_found", fetched_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        else:
            report.update(status="error", error=_error("invalid_search_response", "PubMed reported hits without usable identifiers. No absence conclusion is available."))
        return report
    if total < len(identifiers):
        report.update(status="error", error=_error("invalid_search_response", "The PubMed result count and identifiers were inconsistent."))
        return report
    report["truncated"] = total > len(identifiers)
    summaries, error = _request_json(ESUMMARY_URL, {"db": "pubmed", "id": ",".join(identifiers), "retmode": "json", "tool": "ToxiScope"})
    if error:
        report.update(status="error", error=error)
        return report
    summary_result = summaries.get("result")
    returned_ids = summary_result.get("uids") if isinstance(summary_result, dict) else None
    if not isinstance(returned_ids, list) or not returned_ids:
        report.update(status="error", error=_error("invalid_summary_response", "PubMed summary metadata could not be verified."))
        return report
    valid_returned = [identifier for identifier in returned_ids if isinstance(identifier, str) and _PMID.fullmatch(identifier)]
    rejected += len(returned_ids) - len(valid_returned)
    rejected += sum(identifier not in identifiers for identifier in valid_returned)
    for identifier in identifiers:
        if identifier not in valid_returned:
            rejected += 1
            continue
        record = _record(identifier, summary_result.get(identifier))
        if record:
            report["records"].append(record)
        else:
            rejected += 1
    report["fetched_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if not report["records"]:
        report.update(status="error", error=_error("invalid_summary_response", "No requested PubMed summaries could be verified. This is not a negative evidence result."))
        return report
    report["status"] = "matches"
    if rejected:
        report.update(partial=True, error=_error("partial_metadata", "Some PubMed identifiers or summaries were omitted because their metadata could not be verified."))
    return report
