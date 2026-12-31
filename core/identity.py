"""Source-linked structure candidates with opt-in, bounded PubChem lookup.

Technical parsing does not verify that a name, CAS synonym or source record
identifies a particular material. Search never applies a candidate automatically.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from typing import Any

try:
    import requests
except ImportError:  # local/SMILES search can still report the missing dependency
    requests = None

from .compendial import LOCAL_REFERENCE_REVIEW_VERSION, PHARMACOPEIA_DB
from .evidence import make_evidence
from .structure import canonical_molecule_from_smiles
from .structure_catalogue import LOCAL_STRUCTURE_EXAMPLES

SEARCH_SCHEMA = "compound-structure-search.v1"
LOOKUP_REVIEW_VERSION = LOCAL_REFERENCE_REVIEW_VERSION
PUBCHEM_DOCS_URL = "https://pubchem.ncbi.nlm.nih.gov/pcfe/docs/markdown/pug-rest.md"
PUBCHEM_BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound"
MAX_RESULTS = 20
MAX_QUERY_LENGTH = 4096
_SEARCH_LIMITATIONS = [
    "Search returns candidates for explicit selection; no name ambiguity is resolved automatically.",
    "Local names, aliases and library structures are unverified source leads, not compendial authentication or independently checked identity.",
    "PubChem attribution records what the service returned. It does not independently verify material identity, purity, salt form, stereochemistry, biological validity or regulatory acceptance.",
    "Strict RDKit processing checks the supplied representation only. Potentially unspecified stereo remains unspecified; salts and isotopes are not silently normalized away.",
    "Name/CAS lookup uses PubChem name matching, not certified CAS-registry validation. Partial-name discovery is local only; this is not an exhaustive chemical search.",
    "Candidate counts are source-record counts, not independent scientific evidence or confidence scores.",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def _audit(raw_smiles: Any) -> dict[str, Any]:
    # RDKit parser diagnostics can echo source SMILES. Keep those out of logs;
    # the exact input and a technical reason remain in the returned audit.
    try:
        from rdkit import rdBase
    except ImportError:
        return canonical_molecule_from_smiles(raw_smiles)[1]
    with rdBase.BlockLogs():
        return canonical_molecule_from_smiles(raw_smiles)[1]


def _local_records():
    for identifier, name, smiles, aliases in LOCAL_STRUCTURE_EXAMPLES:
        yield {"record_id": "example:" + identifier, "name": name, "smiles": smiles,
               "aliases": list(aliases), "source": "Local illustrative structure catalogue (unverified)",
               "source_url": None, "source_kind": "local_illustrative"}
    for name, data in PHARMACOPEIA_DB.items():
        if data.get("smiles") and data.get("structure_verification_status") != "quarantined":
            yield {"record_id": "library:" + name, "name": name, "smiles": data["smiles"],
                   "aliases": [], "source": "Local legacy compound library (unverified)",
                   "source_url": None, "source_kind": "local_library"}


def _match_record(query: str, record: dict[str, Any]) -> tuple[int, str] | None:
    target = _normalized(query)
    name, aliases = _normalized(record["name"]), [_normalized(alias) for alias in record["aliases"]]
    if target == name:
        return 0, "exact_name"
    if target in aliases:
        return 1, "exact_alias"
    if target in name:
        return 2, "partial_name"
    if any(target in alias for alias in aliases):
        return 3, "partial_alias"
    return None


def _quarantined_local_issues(query: str) -> list[dict[str, Any]]:
    """Explain excluded names without offering their rejected graphs."""
    issues = []
    for name, data in PHARMACOPEIA_DB.items():
        if data.get("structure_verification_status") != "quarantined":
            continue
        aliases = data.get("aliases", [])
        record = {"name": name, "aliases": aliases if isinstance(aliases, (list, tuple)) else []}
        if _match_record(query, record):
            issue = data.get("structure_quarantine", {})
            issues.append({key: list(value) if isinstance(value, list) else value
                           for key, value in issue.items()})
    return issues


def _candidate(raw_smiles: Any, *, name: str, source: str, source_url: str | None,
               source_kind: str, record_id: str, query: str, query_type: str,
               match_type: str, provider_field: str, fetched_at: str | None = None,
               cid: int | None = None, properties: dict[str, Any] | None = None):
    audit = _audit(raw_smiles)
    if audit.get("status") != "passed":
        return None, {"source": source, "cid": cid, "record_id": record_id,
                      "raw_provider_smiles": raw_smiles if isinstance(raw_smiles, str) else None,
                      "provider_smiles_field": provider_field, "structure_audit": audit,
                      "error_code": "dependency_unavailable" if audit.get("status") == "unavailable" else "unsupported_structure"}
    canonical = audit["canonical_smiles"]
    warnings = list(audit.get("warnings", []))
    warnings.append("Name/source attribution is a candidate lead; chemical identity has not been independently verified.")
    if source_kind.startswith("local"):
        warnings.append("Local catalogue/library attribution is unverified and is not a compendial reference-standard identity claim.")
    if provider_field == "ConnectivitySMILES":
        warnings.append("Only PubChem ConnectivitySMILES was supplied: this representation omits stereochemistry and isotope layers. They were not recovered or inferred.")
    identifier = hashlib.sha256((source_kind + "\0" + record_id + "\0" + canonical + "\0" + str(raw_smiles)).encode()).hexdigest()[:24]
    properties = properties or {}
    value = {
        "candidate_id": "structure-" + identifier, "name": name, "label": name,
        "lookup_review_version": LOOKUP_REVIEW_VERSION,
        "smiles": canonical, "canonical_smiles": canonical,
        "raw_provider_smiles": raw_smiles, "provider_smiles_field": provider_field,
        "structure_scope": "connectivity_only" if provider_field == "ConnectivitySMILES" else "as_supplied",
        "structure_audit": audit, "source": source, "source_url": source_url,
        "source_kind": source_kind, "record_id": record_id, "cid": cid,
        "iupac": properties.get("IUPACName") if isinstance(properties.get("IUPACName"), str) else None,
        "inchikey": properties.get("InChIKey") if isinstance(properties.get("InChIKey"), str) else None,
        "provider_connectivity_smiles": properties.get("ConnectivitySMILES") if isinstance(properties.get("ConnectivitySMILES"), str) else None,
        "query": query, "query_type": query_type, "match_type": match_type,
        "fetched_at_utc": fetched_at, "lookup_at_utc": _now(),
        "identity_verified": False, "source_verified": False,
        "uncertainty": warnings,
    }
    value["provenance"] = {
        "provider": source, "source_url": source_url, "record_id": record_id, "cid": cid,
        "lookup_review_version": LOOKUP_REVIEW_VERSION,
        "query": query, "query_type": query_type, "method": match_type,
        "fetched_at_utc": fetched_at, "lookup_at_utc": value["lookup_at_utc"],
        "raw_provider_smiles": raw_smiles, "provider_smiles_field": provider_field,
        "documentation_url": PUBCHEM_DOCS_URL if source_kind == "pubchem" else None,
        "identity_verified": False,
    }
    return value, None


def _response_json(url: str, attempts: list[dict[str, Any]], *, operation: str, params=None):
    attempt = {"provider": "PubChem PUG REST", "method": "GET", "operation": operation,
               "request_url": url, "parameters": dict(params or {}), "attempted_at_utc": _now(),
               "status": "not_performed", "http_status": None}
    attempts.append(attempt)
    if requests is None:
        attempt.update(status="dependency_unavailable", error_code="requests_unavailable")
        return None, attempt
    try:
        response = requests.get(url, params=params, timeout=10)
    except requests.RequestException:
        # Do not print exception text: requests errors can embed the query URL.
        attempt.update(status="network_error", error_code="request_failed")
        return None, attempt
    if type(response.status_code) is not int:
        attempt.update(status="malformed_response", error_code="invalid_http_status")
        return None, attempt
    attempt["http_status"] = response.status_code
    if response.status_code == 404:
        attempt.update(status="no_results", error_code="not_found")
        return None, attempt
    if response.status_code != 200:
        attempt.update(status="http_error", error_code="provider_http_error")
        # Read a narrowly defined fault solely to decide property compatibility.
        if response.status_code == 400:
            try:
                fault = response.json().get("Fault", {})
                message = str(fault.get("Message", ""))
                attempt["property_compatibility_error"] = "propert" in message.casefold() and any(word in message.casefold() for word in ("unknown", "invalid", "unrecognized", "unsupported"))
            except (ValueError, TypeError, AttributeError):
                pass
        return None, attempt
    try:
        data = response.json()
    except (ValueError, TypeError):
        attempt.update(status="malformed_response", error_code="invalid_json")
        return None, attempt
    if not isinstance(data, dict):
        attempt.update(status="malformed_response", error_code="invalid_json_shape")
        return None, attempt
    attempt["status"] = "ok"
    return data, attempt


def _positive_cid(value: Any) -> bool:
    return type(value) is int and 0 < value <= 2147483647


def _pubchem_candidates(query: str, query_type: str, limit: int, attempts: list[dict[str, Any]]):
    if query_type == "cid":
        cids, truncated = [int(query)], False
    else:
        encoded = urllib.parse.quote(query, safe="")
        data, attempt = _response_json(f"{PUBCHEM_BASE}/name/{encoded}/cids/JSON", attempts,
                                       operation="name_to_cids", params={"name_type": "complete"})
        if data is None:
            return [], [], False
        identifiers = data.get("IdentifierList")
        raw_cids = identifiers.get("CID") if isinstance(identifiers, dict) else None
        if not isinstance(raw_cids, list) or any(not _positive_cid(cid) for cid in raw_cids):
            attempt.update(status="malformed_response", error_code="invalid_cid_list")
            return [], [], False
        unique_cids = list(dict.fromkeys(raw_cids))
        cids, truncated = unique_cids[:limit], len(unique_cids) > limit
        attempt.update(matched_cid_count=len(unique_cids), requested_cid_count=len(cids), truncated=truncated)
        if not cids:
            attempt["status"] = "no_results"
            return [], [], False
    cid_path = ",".join(map(str, cids))
    fields = "SMILES,ConnectivitySMILES,IUPACName,InChIKey,Title"
    data, attempt = _response_json(f"{PUBCHEM_BASE}/cid/{cid_path}/property/{fields}/JSON", attempts,
                                   operation="cid_properties")
    if data is None and attempt.get("property_compatibility_error"):
        data, attempt = _response_json(f"{PUBCHEM_BASE}/cid/{cid_path}/property/IsomericSMILES,IUPACName,InChIKey/JSON", attempts,
                                       operation="legacy_property_compatibility_retry")
    if data is None:
        return [], [], truncated
    table = data.get("PropertyTable")
    rows = table.get("Properties") if isinstance(table, dict) else None
    if not isinstance(rows, list):
        attempt.update(status="malformed_response", error_code="invalid_property_table")
        return [], [], truncated
    candidates, rejected, seen, returned_cids = [], [], set(), set()
    fetched_at = _now()
    for row in rows[:MAX_RESULTS * 2]:
        if not isinstance(row, dict) or not _positive_cid(row.get("CID")) or row["CID"] not in cids:
            rejected.append({"source": "PubChem PUG REST", "error_code": "missing_invalid_or_unrequested_cid"})
            continue
        cid = row["CID"]
        returned_cids.add(cid)
        provider_field = next((field for field in ("SMILES", "IsomericSMILES", "ConnectivitySMILES")
                               if isinstance(row.get(field), str) and row[field].strip()), None)
        if provider_field is None:
            rejected.append({"source": "PubChem PUG REST", "cid": cid, "error_code": "missing_provider_smiles"})
            continue
        name = next((row[field].strip() for field in ("Title", "IUPACName") if isinstance(row.get(field), str) and row[field].strip()), f"PubChem CID {cid}")
        candidate, issue = _candidate(row[provider_field], name=name, source="PubChem PUG REST",
            source_url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}", source_kind="pubchem",
            record_id=f"CID:{cid}", query=query, query_type=query_type,
            match_type="cid_property_lookup" if query_type == "cid" else "pubchem_complete_name_match",
            provider_field=provider_field, fetched_at=fetched_at, cid=cid, properties=row)
        if issue:
            rejected.append(issue)
        elif candidate["candidate_id"] not in seen:
            candidates.append(candidate)
            seen.add(candidate["candidate_id"])
    truncated = truncated or len(rows) > MAX_RESULTS * 2 or len(candidates) > limit
    for cid in sorted(set(cids) - returned_cids):
        rejected.append({"source": "PubChem PUG REST", "cid": cid, "error_code": "missing_requested_cid_record"})
    attempt["returned_cid_count"] = len(returned_cids)
    if not rows:
        attempt["status"] = "no_results"
    return candidates[:limit], rejected, truncated


def search_compounds(query, *, query_type="name", allow_external=False, limit=8) -> dict[str, Any]:
    """Return JSON-safe structure candidates; never select or apply one.

    External access is gated on this call's explicit boolean consent. Names and
    CAS-like aliases are not sent externally without it. SMILES input is processed
    locally even if external access was permitted.
    """
    report: dict[str, Any] = {"schema": SEARCH_SCHEMA, "lookup_review_version": LOOKUP_REVIEW_VERSION,
        "source_quality_issues": [], "query": query if isinstance(query, str) else None,
        "query_type": query_type if isinstance(query_type, str) else None, "query_sha256": None,
        "status": "invalid_query", "candidates": [], "lookup_attempts": [], "provenance": [],
        "rejected_candidates": [], "uncertainty": list(_SEARCH_LIMITATIONS),
        "requires_selection": False, "ambiguous": False, "truncated": False,
        "provider_match_count": None,
        "external_requested": allow_external is True, "external_performed": False}
    if type(allow_external) is not bool or type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        report["error_code"] = "invalid_consent_or_limit"
        return report
    if not isinstance(query_type, str) or query_type not in {"name", "cid", "smiles", "cas"}:
        report["error_code"] = "unsupported_query_type"
        return report
    if isinstance(query, int) and not isinstance(query, bool) and query_type == "cid":
        query = str(query)
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_LENGTH:
        report["error_code"] = "query_required_or_too_long"
        return report
    query = query.strip()
    try:
        encoded = query.encode("utf-8")
    except UnicodeError:
        report.update(query=None, query_ascii_repr=ascii(query), error_code="invalid_unicode")
        return report
    if any(ord(character) < 32 or ord(character) == 127 for character in query):
        report["error_code"] = "control_characters_not_supported"
        return report
    query_sha256 = hashlib.sha256(encoded).hexdigest()
    report.update(query=query, query_type=query_type, query_sha256=query_sha256, limit=limit)
    if query_type == "cid" and (not re.fullmatch(r"[1-9][0-9]{0,9}", query) or not _positive_cid(int(query))):
        report["error_code"] = "invalid_cid"
        return report
    if query_type == "cas" and not re.fullmatch(r"[0-9]{2,7}-[0-9]{2}-[0-9]", query):
        report["error_code"] = "invalid_cas_format"
        return report
    if query_type == "smiles":
        candidate, issue = _candidate(query, name="Submitted SMILES", source="User-supplied SMILES (identity unverified)",
            source_url=None, source_kind="submitted", record_id="submitted:" + query_sha256,
            query=query, query_type=query_type, match_type="strict_local_smiles_processing", provider_field="submitted_smiles")
        if candidate:
            report["candidates"] = [candidate]
        else:
            report["rejected_candidates"] = [issue]
            report["status"] = "dependency_unavailable" if issue["error_code"] == "dependency_unavailable" else "invalid_query"
            return report
    else:
        report["source_quality_issues"] = _quarantined_local_issues(query)
        matches = []
        if query_type != "cid":
            for record in _local_records():
                match = _match_record(query, record)
                if match:
                    matches.append((match[0], record["name"], record, match[1]))
            matches.sort(key=lambda item: (item[0], item[1]))
            for _, _, record, match_type in matches[:limit]:
                candidate, issue = _candidate(record["smiles"], name=record["name"], source=record["source"],
                    source_url=record["source_url"], source_kind=record["source_kind"], record_id=record["record_id"],
                    query=query, query_type=query_type, match_type=match_type, provider_field="local_smiles")
                if candidate:
                    report["candidates"].append(candidate)
                else:
                    report["rejected_candidates"].append(issue)
            report["truncated"] = len(matches) > limit
        if allow_external:
            external, rejected, truncated = _pubchem_candidates(query, query_type, limit, report["lookup_attempts"])
            exact_local = [candidate for candidate in report["candidates"] if candidate["match_type"] in {"exact_name", "exact_alias"}]
            partial_local = [candidate for candidate in report["candidates"] if candidate["match_type"] not in {"exact_name", "exact_alias"}]
            # Respect the requested bound without letting broad local matches
            # hide every explicitly requested provider result. With one slot,
            # the consented external record gets that slot; both origins remain
            # separate candidates whenever the bound can accommodate them.
            reserved_local = max(limit - 1, 0) if external else limit
            combined = exact_local[:reserved_local] + external + exact_local[reserved_local:] + partial_local
            report["candidates"] = combined
            report["rejected_candidates"].extend(rejected)
            report["truncated"] |= truncated or len(report["candidates"]) > limit
            report["candidates"] = report["candidates"][:limit]
            report["provider_match_count"] = 1 if query_type == "cid" else next(
                (attempt["matched_cid_count"] for attempt in report["lookup_attempts"] if "matched_cid_count" in attempt), None)
            report["external_performed"] = any(attempt.get("status") != "dependency_unavailable" for attempt in report["lookup_attempts"])
    errors = any(attempt["status"] in {"network_error", "http_error", "malformed_response", "dependency_unavailable"} for attempt in report["lookup_attempts"])
    unavailable = any(issue["error_code"] == "dependency_unavailable" for issue in report["rejected_candidates"]) or any(attempt["status"] == "dependency_unavailable" for attempt in report["lookup_attempts"])
    if report["candidates"]:
        report["status"] = "partial_results" if errors or report["rejected_candidates"] else "candidates"
        report["requires_selection"] = True
        report["ambiguous"] = len(report["candidates"]) > 1 or report["truncated"] or (report["provider_match_count"] or 0) > 1
    elif unavailable:
        report["status"] = "dependency_unavailable"
    elif errors or report["rejected_candidates"]:
        report["status"] = "lookup_error"
    elif not allow_external:
        report["status"] = "consent_required"
    else:
        report["status"] = "no_results"
    report["provenance"] = [candidate["provenance"] for candidate in report["candidates"]]
    return report


def get_smiles_from_name(name: str | None, *, allow_external: bool = False) -> dict | None:
    """Compatibility lookup: only one exact local or external candidate is usable.

    The returned graph is still an unverified identity lead. Partial-name matches
    and multiple provider candidates never select the first result implicitly.
    """
    if not isinstance(name, str) or not name.strip() or type(allow_external) is not bool:
        return None
    local = search_compounds(name, query_type="name", allow_external=False, limit=MAX_RESULTS)
    exact = [candidate for candidate in local["candidates"] if candidate["match_type"] in {"exact_name", "exact_alias"}]
    if len(exact) == 1:
        candidate = exact[0]
    elif not exact and allow_external:
        report = search_compounds(name, query_type="name", allow_external=True, limit=MAX_RESULTS)
        external = [candidate for candidate in report["candidates"] if candidate["source_kind"] == "pubchem"]
        if report["status"] != "candidates" or len(external) != 1 or report["truncated"] or report["rejected_candidates"] or report["provider_match_count"] != 1:
            return None
        candidate = external[0]
    else:
        return None
    candidate = dict(candidate)
    candidate["evidence"] = [make_evidence(
        compound=candidate["name"], evidence_type="unverified identity lookup candidate", endpoint="chemical identity review",
        result="Candidate graph retrieved; identity unverified", source_tier="identity" if candidate["source_kind"] == "pubchem" else "inference",
        source_name=candidate["source"], source_url=candidate["source_url"], reasoning="A source-linked candidate passed technical SMILES processing. Name/material identity, source claims and chemical relevance require independent review.",
        smiles=candidate["canonical_smiles"], confidence="Low", regulatory_mapping=["Identity review required before assessment"],
        details={"cid": candidate["cid"], "identity_verified": False, "raw_provider_smiles": candidate["raw_provider_smiles"], "structure_audit": candidate["structure_audit"]},
    )]
    return candidate
