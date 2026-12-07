"""Opt-in PubChem source retrieval with exact, preserved-graph binding.

Public API:
* make_source_targets(name, assessment, inventory) retains parent and row IDs.
* target_fingerprint(target) hashes the stable target context, never a URL.
* validate_inventory_context(assessment, inventory) checks the stored checksum
  and its current parent graph; this does not authenticate scientific claims.
* lookup_substance_sources(target, allow_external=False) returns one bounded,
  audited source-review envelope. No other API performs network access.
* validate_source_review(review, target) rechecks snapshots without network IO.

Target fields: target_id, role(parent/related), row_id, name, kind,
identity_status, canonical_smiles, graph_fingerprint, queryable,
unavailable_reason, formation_status, customer_sample_status,
target_fingerprint. Queryability is technical graph processing, not identity.

Review fields: schema, target, target_fingerprint, status, binding,
records, lookup_attempts, discovery_links, limitations, fetched_at_utc,
truncation. Each loaded record retains CID, heading/field/value/units,
source URL, retrieval time, access kind and underlying references. Discovery
links and references are never followed automatically or counted as fetched.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import math
import re
import time
from typing import Any
from urllib.parse import quote, urlparse

try:
    import requests
except ImportError:
    requests = None

from .structure import audit_rule_atoms, canonical_molecule_from_smiles


SCHEMA = "substance-source-review.v1"
SOURCE_IMPLEMENTATION_VERSION = "pubchem-exact-graph-sources.v2"
_LEGACY_IMPLEMENTATION_VERSION = "pubchem-exact-graph-sources.v1"
SOURCE_CATALOGUE_CHECKED_ON = "2026-12-07"
PUBCHEM_BASE = "https://pubchem.ncbi.nlm.nih.gov"
PUG_REST_DOCUMENTATION = "https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest"
PUG_VIEW_DOCUMENTATION = "https://pubchem.ncbi.nlm.nih.gov/docs/pug-view"
MAX_CIDS = 3
MAX_RECORDS = 40
MAX_REQUESTS = 9
MAX_RESPONSE_BYTES = 2_000_000
MAX_TEXT_LENGTH = 4000
MAX_REFERENCE_COUNT = 16
MAX_JSON_NODES = 30_000
MAX_JSON_DEPTH = 32
REQUEST_TIMEOUT = (3.05, 12)
REQUEST_BUDGET_SECONDS = 75
_TARGET_FIELDS = ("target_id", "role", "row_id", "name", "kind", "identity_status",
                  "canonical_smiles", "graph_fingerprint", "queryable", "unavailable_reason",
                  "formation_status", "customer_sample_status")
_REVIEW_STATUSES = {"consent_required", "target_unavailable", "source_records_loaded", "partial",
                    "not_found", "lookup_error", "binding_failed", "ambiguous_identity"}
_BINDING_STATUSES = {"not_assessed", "matched", "failed", "ambiguous", "unavailable"}
_LEGACY_LIMITATIONS = (
    "External retrieval requires explicit consent and sends this target's SMILES to PubChem only; no names or customer documents are transmitted.",
    "An exact returned graph links a PubChem record, not an independently authenticated material, pharmacopoeial standard or observed impurity.",
    "PUG-REST descriptors are computed/provider-reported properties, not measured experimental outcomes.",
    "PUG-View annotations are PubChem summaries with cited underlying references; the original sources and studies have not been independently reviewed here.",
    "Missing records, provider failures and HTTP 404 are retrieval outcomes, not negative toxicology or proof of absence.",
    "This bounded snapshot does not establish completeness, impurity formation, safety, ICH M7 class, acceptable intake, bioequivalence or regulatory acceptance.",
    "Discovery portals and returned reference links remain unrequested and are not loaded evidence or independent replications.",
)
_LIMITATIONS = _LEGACY_LIMITATIONS + (
    "Reported uses and drug warnings may concern different formulations, salts, populations, off-label uses or historical sources; they do not establish a current approved indication or a clinical adverse-reaction rate for this material.",
    "Reported manufacturing methods are source descriptions, not a verified customer process, synthesis recommendation or demonstration of novelty.",
)
_PROPERTIES = ("SMILES", "IUPACName", "MolecularFormula", "MolecularWeight", "ExactMass", "XLogP",
               "Charge", "HBondDonorCount", "HBondAcceptorCount", "TPSA")
_LEGACY_HEADINGS = ("Pharmacology and Biochemistry", "Toxicity", "Safety and Hazards")
# Exact PUG-View TOC headings, not text searches. Dedicated requests prevent a
# long pharmacology, toxicity or GHS section from hiding these separate topics.
_HEADINGS = ("Drug Indication", "Therapeutic Uses", "Drug Warnings", "Methods of Manufacturing",
             *_LEGACY_HEADINGS)
_NARRATIVE_PATHS = {
    ("Drug and Medication Information", "Drug Indication"): ("uses", "provider_reported_use"),
    ("Drug and Medication Information", "Therapeutic Uses"): ("uses", "provider_reported_use"),
    ("Drug and Medication Information", "Drug Warnings"): ("adverse_effects", "provider_reported_drug_warning"),
    ("Use and Manufacturing", "Methods of Manufacturing"): ("synthesis", "provider_reported_manufacturing"),
}
_UNITS = {"MolecularWeight": "g/mol", "ExactMass": "Da", "TPSA": "Å²", "Charge": "elementary charge"}


def _source_contract(implementation_version):
    if implementation_version == _LEGACY_IMPLEMENTATION_VERSION:
        return _LEGACY_HEADINGS, 5, _LEGACY_LIMITATIONS
    if implementation_version == SOURCE_IMPLEMENTATION_VERSION:
        return _HEADINGS, MAX_REQUESTS, _LIMITATIONS
    return None


def _narrative_path(path, requested_heading=None):
    result = _NARRATIVE_PATHS.get(tuple(path))
    if result is None and len(path) == 1 and requested_heading == path[0]:
        # A heading-specific response may omit its enclosing TOC heading. It
        # must still be the exact requested node, never a Name/text keyword.
        matches = [value for key, value in _NARRATIVE_PATHS.items() if key[-1] == path[0]]
        result = matches[0] if len(matches) == 1 else None
    return result


def classify_narrative_record(record) -> str | None:
    """Classify source headings, never infer a clinical claim from prose.

    ``uses`` means source-reported use, including potentially off-label or
    formulation-specific statements. ``adverse_effects`` covers drug warnings,
    not a verified adverse reaction or incidence estimate. Generic toxicity,
    occupational Adverse Effects, GHS, MOA and overdose data do not qualify.
    This classifier does not authenticate a snapshot; use validate_source_review.
    """
    if (not isinstance(record, Mapping) or record.get("provider") != "PubChem"
            or record.get("kind") != "pubchem_annotation"
            or record.get("source_kind") != "pubchem_annotation"
            or record.get("retrieval_status") != "loaded"
            or record.get("original_source_reviewed") is not False
            or record.get("scientific_validity_established") is not False
            or not _text(record.get("heading"))):
        return None
    path = record["heading"].split(" / ")
    if "source_section_path" in record and record["source_section_path"] != path:
        return None
    result = _narrative_path(path, record.get("requested_heading"))
    return result[0] if result else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: Any, limit: int = MAX_TEXT_LENGTH) -> bool:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return not any(ord(character) < 32 and character not in "\n\t\r" for character in value)


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, allow_nan=False,
        sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def target_fingerprint(target: Mapping[str, Any]) -> str:
    """Hash only the declared target context; this is not source authentication."""
    if not isinstance(target, Mapping):
        return _digest(None)
    values = {field: target.get(field) for field in _TARGET_FIELDS}
    try:
        return _digest(values)
    except (TypeError, ValueError, OverflowError):
        return _digest(None)


def _audit(smiles):
    try:
        from rdkit import rdBase
    except ImportError:
        return canonical_molecule_from_smiles(smiles)[1]
    with rdBase.BlockLogs():
        return canonical_molecule_from_smiles(smiles)[1]


def _assessment_graph(assessment):
    if not isinstance(assessment, Mapping):
        return None
    stored = assessment.get("structure_audit")
    if not isinstance(stored, Mapping) or audit_rule_atoms(assessment).get("status") != "passed":
        return None
    audit = _audit(stored.get("input_smiles"))
    if (audit["status"] != "passed" or audit["canonical_smiles"] != assessment.get("canonical_smiles")
            or audit["graph_fingerprint"] != stored.get("graph_fingerprint")
            or audit["input_sha256"] != stored.get("input_sha256")):
        return None
    return audit


def validate_inventory_context(assessment, inventory) -> bool:
    """Check current graph, parent context, row IDs and the inventory checksum.

    A self-consistent checksum is a processing link, not verification of the
    underlying source assertions or experimental study contents.
    """
    audit = _assessment_graph(assessment)
    if not audit or not isinstance(inventory, Mapping) or inventory.get("schema") != "impurity-evidence-inventory.v1":
        return False
    if (inventory.get("parent_dose_is_impurity_exposure") is not False
            or inventory.get("customer_sample_status") != "not_assessed"
            or inventory.get("completeness") != "not_established"
            or type(inventory.get("official_sources_bound")) is not bool):
        return False
    context, rows = inventory.get("parent_context"), inventory.get("rows")
    if not isinstance(context, Mapping) or not isinstance(context.get("input"), Mapping) or not isinstance(rows, list):
        return False
    submitted = context["input"]
    if (submitted.get("canonical_smiles") != audit["canonical_smiles"]
            or submitted.get("graph_fingerprint") != audit["graph_fingerprint"]):
        return False
    ids = [row.get("row_id") if isinstance(row, Mapping) else None for row in rows]
    if any(not _text(value, 200) or value == "parent" for value in ids) or len(set(ids)) != len(ids):
        return False
    try:
        payload = {"parent_context": context, "rows": rows}
        checksum = hashlib.sha256(json.dumps((payload,), ensure_ascii=True, sort_keys=True,
            default=str, separators=(",", ":")).encode()).hexdigest()[:24]
    except (TypeError, ValueError, OverflowError):
        return False
    return checksum == inventory.get("inventory_fingerprint")


def _target(identifier, name, kind, identity_status, audit, *, role="related", reason=None, formation="not_established"):
    passed = audit is not None and audit.get("status") == "passed" and reason is None
    target = {"target_id": identifier, "role": role, "row_id": None if role == "parent" else identifier,
        "name": name if _text(name, 500) else "Unnamed structure", "kind": kind,
        "identity_status": identity_status,
        "canonical_smiles": audit["canonical_smiles"] if passed else None,
        "graph_fingerprint": audit["graph_fingerprint"] if passed else None,
        "queryable": bool(passed), "unavailable_reason": reason if reason else None if passed else "structure_unavailable",
        "formation_status": formation, "customer_sample_status": "not_assessed"}
    target["target_fingerprint"] = target_fingerprint(target)
    return target


def make_source_targets(compound_name, assessment, inventory) -> list[dict[str, Any]]:
    """Return parent plus related rows, retaining visible unqueryable targets."""
    parent = _assessment_graph(assessment)
    targets = [_target("parent", compound_name, "parent", "submitted_graph_unverified", parent, role="parent",
                       reason=None if parent else "current_structure_assessment_unavailable")]
    context_ok = validate_inventory_context(assessment, inventory)
    rows = inventory.get("rows", []) if isinstance(inventory, Mapping) else []
    if not isinstance(rows, list):
        return targets
    seen = {"parent"}
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            targets.append(_target(f"unavailable-row-{index}", "Malformed inventory row", "unavailable", "unavailable", None,
                                   reason="inventory_row_malformed"))
            continue
        identifier = row.get("row_id")
        identifier_ok = _text(identifier, 200) and identifier not in seen
        identifier = identifier if identifier_ok else f"unavailable-row-{index}"
        seen.add(identifier)
        identity = row.get("identity_status")
        kind = row.get("origin_kind")
        identity = identity if _text(identity, 100) else "unavailable"
        kind = kind if _text(kind, 100) else "unavailable"
        structure = row.get("structure")
        structure = structure if isinstance(structure, Mapping) else {}
        stored = structure.get("audit")
        stored = stored if isinstance(stored, Mapping) else {}
        audit = _audit(stored.get("input_smiles"))
        reason = None
        if not context_ok:
            reason = "inventory_context_unbound"
        elif not identifier_ok:
            reason = "inventory_row_id_invalid"
        elif identity in {"identity_conflict", "unresolved_source_item"} or structure.get("status") == "withheld_identity_conflict":
            reason = "identity_conflict" if identity == "identity_conflict" else "structure_unavailable"
        elif (audit["status"] != "passed" or structure.get("canonical_smiles") != audit["canonical_smiles"]
                or structure.get("graph_fingerprint") != audit["graph_fingerprint"]
                or stored.get("input_sha256") != audit["input_sha256"]):
            reason = "structure_snapshot_unbound"
        targets.append(_target(identifier, row.get("name"), kind, identity, audit,
            reason=reason, formation=row.get("formation_status") if _text(row.get("formation_status"), 100) else "not_established"))
    return targets


def _valid_target(target) -> bool:
    if not isinstance(target, Mapping) or type(target.get("queryable")) is not bool:
        return False
    if any(not _text(target.get(field), 500) for field in
           ("target_id", "name", "kind", "identity_status", "formation_status")):
        return False
    role = target.get("role")
    if role not in ("parent", "related") or target.get("customer_sample_status") != "not_assessed":
        return False
    if ((role == "parent" and (target["target_id"] != "parent" or target.get("row_id") is not None))
            or (role == "related" and (target.get("row_id") != target["target_id"] or target["target_id"] == "parent"))):
        return False
    if target.get("target_fingerprint") != target_fingerprint(target):
        return False
    if not target["queryable"]:
        return (target.get("canonical_smiles") is None and target.get("graph_fingerprint") is None
                and _text(target.get("unavailable_reason"), 200))
    if (target.get("unavailable_reason") is not None or target.get("identity_status") in
            ("identity_conflict", "unresolved_source_item", "unavailable")):
        return False
    audit = _audit(target.get("canonical_smiles"))
    return bool(audit["status"] == "passed" and audit["canonical_smiles"] == target["canonical_smiles"]
                and audit["graph_fingerprint"] == target.get("graph_fingerprint"))


def _target_copy(target):
    return {**{field: deepcopy(target.get(field)) for field in _TARGET_FIELDS},
            "target_fingerprint": target.get("target_fingerprint")}


def _safe_url(value):
    if not _text(value, 3000) or any(ord(char) <= 32 for char in value):
        return None
    try:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return None
        if parsed.port not in (None, 443) or "." not in parsed.hostname or parsed.hostname.endswith(".local"):
            return None
        try:
            if not ipaddress.ip_address(parsed.hostname).is_global:
                return None
        except ValueError:
            pass
        return value
    except (ValueError, UnicodeError):
        return None


def _discovery_links(_name):
    rows = (
        ("fda-gsrs", "FDA GSRS / UNII Search", "https://precision.fda.gov/uniisearch", "Substance identifiers; a UNII does not imply approval or review."),
        ("ncats-gsrs", "NCATS public GSRS", "https://gsrs.ncats.nih.gov/ginas/app/ui/home", "Public substance registration discovery; source identity remains to be reviewed."),
        ("dailymed", "DailyMed", "https://dailymed.nlm.nih.gov/dailymed/", "Manual search in submitted labeling; no customer/project label is embedded in this link; incomplete coverage and no impurity or approval inference."),
        ("ntp", "NTP Substance Search", "https://ntp.niehs.nih.gov/research/apptoxres/substance-search", "Manual search for NTP studies; the portal itself is not a retrieved study."),
        ("oecd", "OECD eChemPortal", "https://www.echemportal.org/echemportal/", "Participating-source chemical information; source owners retain responsibility."),
        ("echa", "ECHA CHEM", "https://chem.echa.europa.eu/", "REACH and classification source discovery; availability and applicability require review."),
        ("ema", "EMA search", "https://www.ema.europa.eu/search", "EMA content discovery; not every nationally authorised product is covered."),
    )
    return [{"source_id": identifier, "name": label, "url": url, "scope": scope,
             "source_kind": "discovery_link", "retrieval_status": "not_retrieved",
             "source_checked_on": SOURCE_CATALOGUE_CHECKED_ON} for identifier, label, url, scope in rows]


def _empty_binding(status="not_assessed"):
    return {"status": status, "matched_cids": [], "cid_checks": [],
            "basis": "Strict canonical isomeric graph equality after same_stereo_isotope discovery; no salt, isotope, hydrogen or tautomer normalization."}


def _tree_ok(value) -> bool:
    stack, nodes = [(value, 0)], 0
    while stack:
        current, depth = stack.pop()
        nodes += 1
        if nodes > MAX_JSON_NODES or depth > MAX_JSON_DEPTH:
            return False
        if isinstance(current, dict):
            if any(not isinstance(key, str) for key in current):
                return False
            stack.extend((key, depth + 1) for key in current)
            stack.extend((child, depth + 1) for child in current.values())
        elif isinstance(current, list):
            stack.extend((child, depth + 1) for child in current)
        elif isinstance(current, str):
            try:
                current.encode("utf-8")
            except UnicodeError:
                return False
        elif current is not None and type(current) not in (bool, int, float):
            return False
        elif type(current) is float and not math.isfinite(current):
            return False
    return True


def _path(operation, *, cids=None, cid=None):
    if operation == "identity_search":
        return "/rest/pug/compound/fastidentity/smiles/cids/JSON"
    if operation == "properties":
        if not isinstance(cids, list) or not cids or any(not _cid(value) for value in cids):
            raise ValueError("A bounded validated CID list is required")
        return "/rest/pug/compound/cid/" + ",".join(map(str, cids)) + "/property/" + ",".join(_PROPERTIES) + "/JSON"
    return f"/rest/pug_view/data/compound/{cid}/JSON"


def _request_spec(operation, target, *, cids=None, cid=None, heading=None):
    if operation == "identity_search":
        return {"method": "POST", "request_url": PUBCHEM_BASE + _path(operation),
                "parameters": {"identity_type": "same_stereo_isotope", "MaxSeconds": 8, "MaxRecords": MAX_CIDS + 1},
                "body": {"smiles": target["canonical_smiles"]}, "cid": None, "heading": None}
    if operation == "properties":
        return {"method": "GET", "request_url": PUBCHEM_BASE + _path(operation, cids=cids),
                "parameters": {}, "body": None, "cid": None, "heading": None}
    return {"method": "GET", "request_url": PUBCHEM_BASE + _path(operation, cid=cid),
            "parameters": {"heading": heading}, "body": None, "cid": cid, "heading": heading}


def _strict_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    def no_constant(_value):
        raise ValueError("non-finite JSON number")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=no_constant)


def _fetch(report, spec, operation, deadline, last_request):
    attempt = {**deepcopy(spec), "operation": operation, "attempted_at_utc": _now(),
               "status": "not_performed", "http_status": None, "response_bytes": None,
               "error_code": None, "response_fingerprint": None}
    report["lookup_attempts"].append(attempt)
    remaining = deadline - time.monotonic()
    if len(report["lookup_attempts"]) > MAX_REQUESTS or remaining <= 0.1:
        attempt.update(status="budget_exhausted", error_code="request_budget_exhausted")
        return None
    if requests is None:
        attempt.update(status="dependency_unavailable", error_code="requests_unavailable")
        return None
    delay = max(0.0, 0.21 - (time.monotonic() - last_request[0]))
    if delay:
        if delay >= remaining:
            attempt.update(status="budget_exhausted", error_code="request_budget_exhausted")
            return None
        time.sleep(delay)
    last_request[0] = time.monotonic()
    remaining = deadline - last_request[0]
    response = None
    try:
        # The spec is generated internally, never from a target/provider URL.
        response = requests.request(spec["method"], spec["request_url"], params=spec["parameters"], data=spec["body"],
            headers={"Accept": "application/json"}, allow_redirects=False, stream=True,
            timeout=(min(REQUEST_TIMEOUT[0], remaining), min(REQUEST_TIMEOUT[1], remaining)))
        status = response.status_code
        if type(status) is not int:
            attempt.update(status="malformed_response", error_code="invalid_http_status")
            return None
        attempt["http_status"] = status
        if 300 <= status < 400:
            attempt.update(status="redirect_blocked", error_code="provider_redirect_not_followed")
            return None
        if status != 200:
            attempt.update(status="not_found" if status == 404 else "http_error", error_code="provider_not_found" if status == 404 else "provider_http_error")
            return None
        returned = urlparse(response.url)
        requested = urlparse(spec["request_url"])
        if (returned.scheme != "https" or returned.hostname != "pubchem.ncbi.nlm.nih.gov"
                or returned.path != requested.path or returned.username or returned.password or returned.port not in (None, 443)):
            attempt.update(status="malformed_response", error_code="unexpected_response_url")
            return None
        content_type = response.headers.get("Content-Type", "")
        length = response.headers.get("Content-Length")
        if not isinstance(content_type, str) or "application/json" not in content_type.casefold():
            attempt.update(status="malformed_response", error_code="unexpected_content_type")
            return None
        if length is not None and (not isinstance(length, str) or not length.isdigit() or int(length) > MAX_RESPONSE_BYTES):
            attempt.update(status="response_too_large", error_code="response_size_limit")
            return None
        chunks, size = [], 0
        for chunk in response.iter_content(chunk_size=65_536):
            if time.monotonic() >= deadline:
                attempt.update(status="budget_exhausted", error_code="request_budget_exhausted")
                return None
            if not isinstance(chunk, bytes):
                attempt.update(status="malformed_response", error_code="invalid_response_bytes")
                return None
            size += len(chunk)
            if size > MAX_RESPONSE_BYTES:
                attempt.update(status="response_too_large", error_code="response_size_limit", response_bytes=size)
                return None
            chunks.append(chunk)
        attempt["response_bytes"] = size
        payload = _strict_json(b"".join(chunks))
        if not isinstance(payload, dict) or not _tree_ok(payload):
            attempt.update(status="malformed_response", error_code="invalid_json_shape_or_limits")
            return None
        fingerprint = _digest(payload)
        attempt.update(status="ok", response_fingerprint=fingerprint)
        snapshot = {**deepcopy(spec), "operation": operation, "payload": payload,
                    "payload_fingerprint": fingerprint, "fetched_at_utc": _now()}
        report["provider_snapshots"].append(snapshot)
        return snapshot
    except (requests.RequestException, ValueError, TypeError, UnicodeError, RecursionError):
        attempt.update(status="lookup_error", error_code="request_or_json_failed")
        return None
    finally:
        if response is not None:
            response.close()


def _cid(value):
    return type(value) is int and 0 < value <= 2_147_483_647


def _identifiers(payload):
    if not isinstance(payload, dict):
        return None
    table = payload.get("IdentifierList")
    values = table.get("CID") if isinstance(table, dict) else None
    if not isinstance(values, list) or any(not _cid(value) for value in values) or len(set(values)) != len(values):
        return None
    return values


def _bind(target, payload, cids):
    binding = _empty_binding("failed")
    table = payload.get("PropertyTable")
    rows = table.get("Properties") if isinstance(table, dict) else None
    if (not isinstance(rows, list) or len(rows) != len(cids) or any(not isinstance(row, dict) for row in rows)
            or any(not _cid(row.get("CID")) for row in rows)
            or {row["CID"] for row in rows} != set(cids) or len({row["CID"] for row in rows}) != len(rows)):
        return binding, None, "requested_cid_property_table_mismatch"
    matched, unusable = [], False
    for row in rows:
        # Current PUG-REST SMILES includes stereo/isotopes. A connectivity-only
        # return never substitutes for this field, even for an achiral target.
        raw = row.get("SMILES")
        audit = _audit(raw)
        exact = bool(audit["status"] == "passed" and audit["canonical_smiles"] == target["canonical_smiles"]
                     and audit["graph_fingerprint"] == target["graph_fingerprint"])
        binding["cid_checks"].append({"cid": row["CID"], "status": "matched" if exact else "failed",
            "provider_smiles": raw if _text(raw) else None, "smiles_field": "SMILES" if _text(raw) else None,
            "canonical_smiles": audit["canonical_smiles"], "graph_fingerprint": audit["graph_fingerprint"],
            "reason": None if exact else "isomeric_graph_missing_or_not_exact"})
        if exact:
            matched.append(row)
        elif audit["status"] != "passed":
            unusable = True
    if unusable:
        return binding, None, "returned_isomeric_graph_unavailable"
    if len(matched) != 1:
        binding["status"] = "ambiguous" if len(matched) > 1 else "failed"
        return binding, None, "multiple_exact_cids" if matched else "no_exact_returned_graph"
    binding.update(status="matched", matched_cids=[matched[0]["CID"]])
    return binding, matched[0], None


def _record(target, cid, kind, heading, field, value, units, source_url, fetched, refs, **extra):
    record = {"target_fingerprint": target["target_fingerprint"], "provider": "PubChem", "kind": kind,
        "source_kind": kind, "cid": cid, "heading": heading, "field": field, "value": value, "units": units,
        "source_url": source_url, "fetched_at_utc": fetched,
        "access_kind": "pubchem_computed_property" if kind == "computed_property" else "pubchem_aggregated_annotation",
        "retrieval_status": "loaded", "underlying_references": refs,
        "original_source_reviewed": False, "scientific_validity_established": False,
        "scope": "Computed/provider-reported descriptor; not a measured study outcome." if kind == "computed_property" else
                 "PubChem annotation summary; underlying sources are cited, not independently retrieved or verified.", **extra}
    record["record_id"] = "substance-record-" + _digest(record)[:24]
    return record


def _property_records(target, row, snapshot):
    records = []
    for field in _PROPERTIES[1:]:
        value = row.get(field)
        if value is None:
            continue
        if field in ("IUPACName", "MolecularFormula"):
            valid = _text(value, MAX_TEXT_LENGTH)
        else:
            valid = (type(value) in (int, float) or isinstance(value, str)
                     and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value) is not None)
            try:
                numeric = float(value) if valid else float("nan")
                valid = valid and math.isfinite(numeric)
                if field in ("MolecularWeight", "ExactMass"):
                    valid = valid and numeric > 0
                elif field in ("HBondDonorCount", "HBondAcceptorCount"):
                    valid = valid and numeric >= 0 and numeric.is_integer()
                elif field == "TPSA":
                    valid = valid and numeric >= 0
                elif field == "Charge":
                    valid = valid and numeric.is_integer()
            except (ValueError, OverflowError):
                valid = False
        if not valid:
            return [], "property_value_invalid"
        records.append(_record(target, row["CID"], "computed_property", "PUG-REST properties", field,
            value, _UNITS.get(field), f"{PUBCHEM_BASE}/compound/{row['CID']}", snapshot["fetched_at_utc"], [], computed=True))
    return records, None


def _annotation_sections(sections, requested_heading, flags):
    requested_heading_seen = False
    pending: list[tuple[Any, tuple[str, ...]]] = [(section, ()) for section in reversed(sections)]
    while pending:
        section, ancestors = pending.pop()
        if not isinstance(section, dict) or not _text(section.get("TOCHeading"), 300):
            flags["errors"].append("annotation_section_malformed")
            continue
        path = ancestors + (section["TOCHeading"],)
        if section["TOCHeading"] == requested_heading:
            requested_heading_seen = True
        children = section.get("Section", [])
        info_rows = section.get("Information", [])
        if not isinstance(children, list) or not isinstance(info_rows, list):
            flags["errors"].append("annotation_information_malformed")
            continue
        pending.extend((child, path) for child in reversed(children))
        # Responses may include enclosing sections. Prefixes and siblings are
        # not evidence for this exact requested node and its descendants.
        if requested_heading not in path:
            if info_rows:
                flags["errors"].append("annotation_outside_requested_heading_ignored")
            continue
        if info_rows:
            yield path, info_rows
    if not requested_heading_seen:
        flags["errors"].append("annotation_requested_heading_missing")


def _annotation_rows(sections, requested_heading, flags, *, legacy):
    groups = _annotation_sections(sections, requested_heading, flags)
    if legacy:
        for path, rows in groups:
            for info in rows:
                yield path, info
        return
    # A late leaf such as genotoxicity must not disappear merely because a
    # preceding toxicity section has 40 entries. No value/prose is classified.
    groups = list(groups)
    priority_leaves = {"EFSA Genotoxicity", "Genotoxicity", "Mutagenicity", "Genetic Toxicity"}
    groups.sort(key=lambda group: 0 if (group[0][-1] in priority_leaves
        or _narrative_path(group[0], requested_heading)) else 1)
    for offset in range(max((len(rows) for _path_value, rows in groups), default=0)):
        for path, rows in groups:
            if offset < len(rows):
                yield path, rows[offset]


def _annotation_records(target, snapshot, *, implementation_version=SOURCE_IMPLEMENTATION_VERSION):
    payload, cid = snapshot["payload"], snapshot["cid"]
    headings, _max_requests, _limitations = _source_contract(implementation_version)
    legacy = implementation_version == _LEGACY_IMPLEMENTATION_VERSION
    requested_heading = snapshot.get("heading")
    if not isinstance(requested_heading, str) or requested_heading not in headings:
        return [], {"errors": ["annotation_requested_heading_unsupported"], "records": False, "text_values": False, "references": False}
    record = payload.get("Record")
    if not isinstance(record, dict) or record.get("RecordType") != "CID" or type(record.get("RecordNumber")) is not int or record["RecordNumber"] != cid:
        return [], {"errors": ["annotation_record_cid_mismatch"], "records": False, "text_values": False, "references": False}
    references = record.get("Reference", [])
    if not isinstance(references, list) or any(not isinstance(ref, dict) or not _cid(ref.get("ReferenceNumber")) for ref in references):
        return [], {"errors": ["annotation_reference_table_malformed"], "records": False, "text_values": False, "references": False}
    if len({ref["ReferenceNumber"] for ref in references}) != len(references):
        return [], {"errors": ["annotation_reference_numbers_duplicated"], "records": False, "text_values": False, "references": False}
    by_number = {ref["ReferenceNumber"]: ref for ref in references}
    sections = record.get("Section")
    flags = {"errors": [], "records": False, "text_values": False, "references": False}
    if not isinstance(sections, list):
        flags["errors"].append("annotation_sections_missing")
        return [], flags
    records = []
    for path, info in _annotation_rows(sections, requested_heading, flags, legacy=legacy):
        if len(records) >= MAX_RECORDS:
            flags["records"] = True
            return records, flags
        if not isinstance(info, dict) or not isinstance(info.get("Value"), dict):
            flags["errors"].append("annotation_value_malformed")
            continue
        value_record = info["Value"]
        strings = value_record.get("StringWithMarkup")
        numbers = value_record.get("Number")
        if isinstance(strings, list) and strings and all(isinstance(item, dict) and isinstance(item.get("String"), str) for item in strings):
            value = "\n".join(item["String"] for item in strings)
        elif isinstance(numbers, list) and numbers and all(type(item) in (int, float) and math.isfinite(item) for item in numbers):
            value = deepcopy(numbers)
        else:
            flags["errors"].append("annotation_value_type_unsupported")
            continue
        original_length = len(value)
        truncated = original_length > MAX_TEXT_LENGTH
        if truncated:
            value = value[:MAX_TEXT_LENGTH]
            flags["text_values"] = True
        numbers_raw = info.get("ReferenceNumber")
        reference_numbers = numbers_raw if isinstance(numbers_raw, list) else [numbers_raw] if _cid(numbers_raw) else []
        if any(not _cid(number) for number in reference_numbers):
            flags["errors"].append("annotation_reference_number_malformed")
            continue
        if len(reference_numbers) > MAX_REFERENCE_COUNT:
            flags["references"] = True
        refs = []
        for number in reference_numbers[:MAX_REFERENCE_COUNT]:
            raw = by_number.get(number)
            refs.append({"reference_number": number, "source_name": raw.get("SourceName") if raw else None,
                "source_id": raw.get("SourceID") if raw else None, "name": raw.get("Name") if raw else None,
                "description": raw.get("Description") if raw else None, "url": _safe_url(raw.get("URL")) if raw else None,
                "license": {key: deepcopy(raw[key]) for key in ("LicenseNote", "LicenseURL") if raw and key in raw},
                "resolution_status": "resolved" if raw else "unresolved", "original_source_reviewed": False,
                "raw_reference": deepcopy(raw)})
        if not refs:
            refs = [{"reference_number": None, "source_name": None, "source_id": None, "name": None,
                     "description": None, "url": None, "license": {}, "resolution_status": "not_supplied",
                     "original_source_reviewed": False, "raw_reference": None}]
        heading = " / ".join(path)
        field = info.get("Name") if _text(info.get("Name"), 300) else path[-1]
        metadata = {}
        if not legacy:
            narrative = _narrative_path(path, requested_heading)
            metadata = {"requested_heading": requested_heading, "source_section_path": list(path),
                        "source_topic": narrative[0] if narrative else "other_annotation",
                        "claim_scope": narrative[1] if narrative else "provider_annotation_summary"}
        records.append(_record(target, cid, "pubchem_annotation", heading, field, value,
            value_record.get("Unit") if _text(value_record.get("Unit"), 100) else None,
            f"{PUBCHEM_BASE}/compound/{cid}#section=" + quote(path[-1], safe=""), snapshot["fetched_at_utc"], refs,
            value_truncated=truncated, original_value_length=original_length,
            annotation_references=deepcopy(info.get("Reference", [])), extended_references=deepcopy(info.get("ExtendedReference", [])),
            **metadata))
    return records, flags


def _derive(target, snapshots, *, implementation_version=SOURCE_IMPLEMENTATION_VERSION):
    headings, _max_requests, _limitations = _source_contract(implementation_version)
    binding, records, errors = _empty_binding("unavailable"), [], []
    truncation = {"cids": False, "records": False, "text_values": False, "references": False}
    searches = [snapshot for snapshot in snapshots if snapshot["operation"] == "identity_search"]
    props = [snapshot for snapshot in snapshots if snapshot["operation"] == "properties"]
    annotations = [snapshot for snapshot in snapshots if snapshot["operation"] == "annotations"]
    if len(searches) != 1:
        return binding, records, truncation, ["identity_search_not_completed"], "lookup_error"
    cids = _identifiers(searches[0]["payload"])
    if cids is None:
        return _empty_binding("failed"), records, truncation, ["invalid_cid_list"], "binding_failed"
    if not cids:
        return binding, records, truncation, [], "not_found"
    if len(cids) > MAX_CIDS:
        truncation["cids"] = True
        return _empty_binding("ambiguous"), records, truncation, ["cid_limit_exceeded"], "ambiguous_identity"
    if len(props) != 1:
        return binding, records, truncation, ["property_lookup_not_completed"], "lookup_error"
    binding, row, error = _bind(target, props[0]["payload"], cids)
    if error:
        return binding, records, truncation, [error], "ambiguous_identity" if binding["status"] == "ambiguous" else "binding_failed"
    records, error = _property_records(target, row, props[0])
    if error:
        errors.append(error)
    seen_headings, annotation_buckets = set(), []
    for snapshot in annotations:
        if snapshot["cid"] != row["CID"] or snapshot["heading"] not in headings or snapshot["heading"] in seen_headings:
            errors.append("annotation_snapshot_scope_mismatch")
            continue
        seen_headings.add(snapshot["heading"])
        values, flags = _annotation_records(target, snapshot, implementation_version=implementation_version)
        annotation_buckets.append(values)
        errors.extend(flags["errors"])
        for field in truncation:
            truncation[field] |= flags.get(field, False)
    if len(records) + sum(len(bucket) for bucket in annotation_buckets) > MAX_RECORDS:
        truncation["records"] = True
    # Preserve several retrieved subjects within the global cap rather than
    # allowing the first, often long pharmacology section to consume all slots.
    offsets = [0] * len(annotation_buckets)
    while len(records) < MAX_RECORDS:
        advanced = False
        for index, bucket in enumerate(annotation_buckets):
            if offsets[index] < len(bucket) and len(records) < MAX_RECORDS:
                records.append(bucket[offsets[index]])
                offsets[index] += 1
                advanced = True
        if not advanced:
            break
    if len(seen_headings) != len(headings):
        errors.append("annotation_headings_not_all_retrieved")
    status = "partial" if errors or any(truncation.values()) else "source_records_loaded"
    return binding, records, truncation, list(dict.fromkeys(errors)), status


def lookup_substance_sources(target, *, allow_external=False) -> dict[str, Any]:
    """Retrieve one target only, with consent, fixed routes and no retries."""
    valid = _valid_target(target)
    safe_target = _target_copy(target) if valid else _target("parent", "Unavailable target", "parent", "unavailable", None,
                                                          role="parent", reason="target_metadata_invalid")
    report = {"schema": SCHEMA, "implementation_version": SOURCE_IMPLEMENTATION_VERSION,
        "target": safe_target, "target_fingerprint": safe_target["target_fingerprint"], "status": "consent_required",
        "binding": _empty_binding(), "records": [], "lookup_attempts": [], "provider_snapshots": [],
        "discovery_links": _discovery_links(safe_target["name"]), "limitations": list(_LIMITATIONS),
        "external_requested": allow_external is True, "automatic_external_lookup": False,
        "transmitted_query": None, "fetched_at_utc": None, "source_checked_on": SOURCE_CATALOGUE_CHECKED_ON,
        "truncation": {"cids": False, "records": False, "text_values": False, "references": False}, "source_issues": []}
    if not valid or not safe_target["queryable"]:
        report.update(status="target_unavailable", binding=_empty_binding("unavailable"))
        return report
    if allow_external is not True:
        return report
    deadline, last_request = time.monotonic() + REQUEST_BUDGET_SECONDS, [float("-inf")]
    report["transmitted_query"] = {"type": "smiles", "value": safe_target["canonical_smiles"]}
    search = _fetch(report, _request_spec("identity_search", safe_target), "identity_search", deadline, last_request)
    cids = _identifiers(search["payload"]) if search else None
    if cids and len(cids) <= MAX_CIDS:
        props = _fetch(report, _request_spec("properties", safe_target, cids=cids), "properties", deadline, last_request)
        binding, row, _error = _bind(safe_target, props["payload"], cids) if props else (_empty_binding(), None, None)
        if row and binding["status"] == "matched":
            for heading in _HEADINGS:
                if len(report["lookup_attempts"]) >= MAX_REQUESTS:
                    break
                _fetch(report, _request_spec("annotations", safe_target, cid=row["CID"], heading=heading),
                       "annotations", deadline, last_request)
    binding, records, truncation, errors, status = _derive(safe_target, report["provider_snapshots"])
    if not search and report["lookup_attempts"] and report["lookup_attempts"][0]["status"] == "not_found":
        status, errors = "not_found", ["provider_404_not_a_negative_result"]
    report.update(status=status, binding=binding, records=records, truncation=truncation,
                  source_issues=errors, fetched_at_utc=_now())
    return report


def validate_source_review(review, target) -> bool:
    """Rebuild a bounded source snapshot without fetching or trusting flags."""
    if not _valid_target(target) or not isinstance(review, dict) or not _tree_ok(review):
        return False
    contract = _source_contract(review.get("implementation_version"))
    if contract is None:
        return False
    headings, max_requests, limitations = contract
    if (review.get("schema") != SCHEMA
            or review.get("target_fingerprint") != target["target_fingerprint"]
            or review.get("target") != _target_copy(target) or not isinstance(review.get("status"), str)
            or review["status"] not in _REVIEW_STATUSES
            or review.get("automatic_external_lookup") is not False
            or review.get("discovery_links") != _discovery_links(target["name"])
            or review.get("limitations") != list(limitations)
            or review.get("source_checked_on") != SOURCE_CATALOGUE_CHECKED_ON):
        return False
    attempts, snapshots = review.get("lookup_attempts"), review.get("provider_snapshots")
    if (not isinstance(attempts, list) or len(attempts) > max_requests
            or not isinstance(snapshots, list) or len(snapshots) > max_requests
            or not isinstance(review.get("records"), list) or len(review["records"]) > MAX_RECORDS):
        return False
    if review["status"] in ("consent_required", "target_unavailable"):
        expected = _empty_binding("unavailable" if review["status"] == "target_unavailable" else "not_assessed")
        return (not attempts and not snapshots and review["records"] == [] and review.get("binding") == expected
                and review.get("transmitted_query") is None
                and (review["status"] != "consent_required" or target["queryable"]))
    if (not target["queryable"] or review.get("external_requested") is not True
            or review.get("transmitted_query") != {"type": "smiles", "value": target["canonical_smiles"]}
            or not _text(review.get("fetched_at_utc"), 100)):
        return False
    searches = [snapshot for snapshot in snapshots if isinstance(snapshot, dict) and snapshot.get("operation") == "identity_search"]
    cids = _identifiers(searches[0].get("payload", {})) if len(searches) == 1 else None
    allowed_operations = ("identity_search", "properties", "annotations")
    for attempt in attempts:
        if not isinstance(attempt, dict) or attempt.get("operation") not in allowed_operations:
            return False
        operation = attempt["operation"]
        if operation == "properties" and (not cids or len(cids) > MAX_CIDS):
            return False
        if operation == "annotations" and (not _cid(attempt.get("cid")) or attempt.get("heading") not in headings):
            return False
        expected = _request_spec(operation, target, cids=cids, cid=attempt.get("cid"), heading=attempt.get("heading"))
        if any(attempt.get(field) != expected[field] for field in expected) or not _text(attempt.get("attempted_at_utc"), 100):
            return False
    for snapshot in snapshots:
        if not isinstance(snapshot, dict) or snapshot.get("operation") not in allowed_operations:
            return False
        if not isinstance(snapshot.get("payload"), dict) or _digest(snapshot["payload"]) != snapshot.get("payload_fingerprint"):
            return False
        try:
            if len(json.dumps(snapshot["payload"], ensure_ascii=False).encode()) > MAX_RESPONSE_BYTES:
                return False
        except (ValueError, UnicodeError):
            return False
        matching = [attempt for attempt in attempts if attempt.get("status") == "ok"
                    and attempt.get("operation") == snapshot["operation"]
                    and all(attempt.get(field) == snapshot.get(field) for field in ("request_url", "method", "parameters", "body", "cid", "heading"))
                    and attempt.get("http_status") == 200 and attempt.get("response_fingerprint") == snapshot["payload_fingerprint"]]
        if len(matching) != 1 or not _text(snapshot.get("fetched_at_utc"), 100):
            return False
    for attempt in attempts:
        if attempt.get("status") == "ok":
            matching = [snapshot for snapshot in snapshots
                        if snapshot.get("operation") == attempt["operation"]
                        and all(snapshot.get(field) == attempt.get(field) for field in
                                ("request_url", "method", "parameters", "body", "cid", "heading"))
                        and snapshot.get("payload_fingerprint") == attempt.get("response_fingerprint")]
            if len(matching) != 1:
                return False
    binding, records, truncation, errors, status = _derive(target, snapshots,
        implementation_version=review["implementation_version"])
    if not snapshots and attempts and attempts[0].get("status") == "not_found":
        status, errors = "not_found", ["provider_404_not_a_negative_result"]
    return bool(review.get("binding") == binding and review["records"] == records
                and review.get("truncation") == truncation and review.get("source_issues") == errors
                and review["status"] == status)
