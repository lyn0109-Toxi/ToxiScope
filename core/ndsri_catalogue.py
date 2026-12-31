"""Local official-reference browsing; search is not a chemical identity test."""
from collections import Counter
from copy import deepcopy
import re

from .intake_review import load_intake_catalogue
from .identity import LOOKUP_REVIEW_VERSION
from .structure import canonical_molecule_from_smiles

SCHEMA = "ndsri-catalogue-browser.v1"


def _strings(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [part for item in value for part in _strings(item)]
    return []


def _is_ndsri(row):
    return row.get("group") == "ndsri"


def search_ndsri_catalogue(query="", jurisdiction="all", ndsri_only=True, limit=25):
    catalogue = load_intake_catalogue()
    valid = (isinstance(query, str) and len(query) <= 120 and jurisdiction in ("all", "FDA", "EMA")
             and isinstance(ndsri_only, bool) and type(limit) is int and 1 <= limit <= 50)
    text = query.strip() if isinstance(query, str) else ""
    records = catalogue["records"] if catalogue["status"] == "current" else []
    keys = Counter((r["jurisdiction"], r["graph_fingerprint"]) for r in records)
    ndsris = [r for r in records if _is_ndsri(r)]
    result = {"schema": SCHEMA, "status": "current" if valid and catalogue["status"] == "current" else "invalid_query" if not valid else "unavailable",
        "catalogue_fingerprint": catalogue["fingerprint"], "catalogue_version": catalogue["version"], "snapshot_date": catalogue["snapshot_date"],
        "query": {"text": text, "jurisdiction": jurisdiction, "ndsri_only": ndsri_only, "limit": limit},
        "total_reference_count": len(records), "total_compound_count": len({r["graph_fingerprint"] for r in records}),
        "ndsri_reference_count": len(ndsris), "ndsri_compound_count": len({r["graph_fingerprint"] for r in ndsris}),
        "authority_counts": dict(Counter(r["jurisdiction"] for r in records)),
        "matched_count": 0, "displayed_count": 0, "truncated": False, "items": [],
        "scope": "Official-reference snapshot and exact-graph selection; no occurrence, potency prediction, adopted intake or final classification."}
    if result["status"] != "current":
        return result
    terms = re.split(r"\s+", text.casefold()) if text else []
    matches = []
    for row in records:
        if jurisdiction != "all" and row["jurisdiction"] != jurisdiction:
            continue
        if ndsri_only and not _is_ndsri(row):
            continue
        fields = [row.get(k) for k in ("id", "name", "cas", "synonyms", "aliases", "api_parent", "api_parents", "source_api")]
        haystack = " ".join(part for field in fields for part in _strings(field)).casefold()
        if not all(term in haystack for term in terms):
            continue
        item = deepcopy(row)
        item["selection_allowed"] = keys[(row["jurisdiction"], row["graph_fingerprint"])] == 1
        matches.append(item)
    matches.sort(key=lambda r: (r["name"].casefold(), r["jurisdiction"], r["id"]))
    result.update(matched_count=len(matches), displayed_count=min(len(matches), limit), truncated=len(matches) > limit, items=matches[:limit])
    return result


def resolve_ndsri_selection(snapshot, record_id):
    """Replay filters and source fingerprint; ignore copied/edited display values."""
    if not isinstance(snapshot, dict) or snapshot.get("schema") != SCHEMA or snapshot.get("status") != "current" or not isinstance(record_id, str):
        return None
    query = snapshot.get("query")
    if not isinstance(query, dict):
        return None
    fresh = search_ndsri_catalogue(query.get("text"), query.get("jurisdiction"), query.get("ndsri_only"), query.get("limit"))
    if fresh["status"] != "current" or not fresh["catalogue_fingerprint"] or fresh["catalogue_fingerprint"] != snapshot.get("catalogue_fingerprint"):
        return None
    for row in fresh["items"]:
        if row["id"] == record_id and row["selection_allowed"]:
            return {**deepcopy(row), "catalogue_fingerprint": fresh["catalogue_fingerprint"], "catalogue_version": fresh["catalogue_version"]}
    return None


def candidate_from_catalogue_record(record):
    """Create the existing input-provenance contract from a fresh source row."""
    if not isinstance(record, dict) or not isinstance(record.get("id"), str):
        return None
    catalogue = load_intake_catalogue()
    if catalogue["status"] != "current" or record.get("catalogue_fingerprint") != catalogue["fingerprint"]:
        return None
    rows = [r for r in catalogue["records"] if r["id"] == record["id"]]
    if len(rows) != 1:
        return None
    row = rows[0]
    if sum(r["jurisdiction"] == row["jurisdiction"] and r["graph_fingerprint"] == row["graph_fingerprint"] for r in catalogue["records"]) != 1:
        return None
    _, audit = canonical_molecule_from_smiles(row["smiles"])
    if audit.get("status") != "passed" or audit["graph_fingerprint"] != row["graph_fingerprint"]:
        return None
    return {"name": row["name"], "smiles": row["smiles"], "raw_provider_smiles": row["smiles"],
            "canonical_smiles": audit["canonical_smiles"], "structure_audit": audit,
            "lookup_review_version": LOOKUP_REVIEW_VERSION, "source_kind": "regulatory_catalogue",
            "source": row["jurisdiction"] + " official nitrosamine reference", "source_url": row["source_url"],
            "cas": row["cas"], "provider_smiles_field": "Official-table SMILES", "identity_verified": False,
            "provenance": {"lookup_review_version": LOOKUP_REVIEW_VERSION, "catalogue_fingerprint": catalogue["fingerprint"],
                           "catalogue_version": catalogue["version"], "record_id": row["id"], "source_url": row["source_url"]},
            "catalogue_reference": deepcopy(row)}
