"""Bounded, offline discovery over the loaded impurity/source inventories.

Search selects source records; it never confirms chemical identity, absence of
an impurity, a negative assay result, or a regulatory classification.
"""
from __future__ import annotations

from copy import deepcopy
import unicodedata
from typing import Any

from .compendial import PHARMACOPEIA_DB
from .genotoxicity_sources import SOURCE_CHECKED_ON as GENOTOXICITY_CHECKED_ON
from .impurities import SCHEMA as INVENTORY_SCHEMA, _id, build_impurity_inventory
from .impurity_identities import IDENTITY_CHECKED_ON
from .pharmacopoeia import build_pharmacopoeial_review
from .pharmacopoeia_sources import CATALOGUE_VERSION, PARENTS, PUBLIC_RECORDS, SOURCE_CHECKED_ON
from .structure import canonical_molecule_from_smiles


SCHEMA = "impurity-evidence-search.v1"
MAX_QUERY_LENGTH = 4096
LIMITATIONS = (
    "Search covers only loaded local names, reference graphs and source metadata; it is not an exhaustive impurity or scientific literature search.",
    "No match or missing study data means not loaded or not established, never absence of impurities, negative genotoxicity, or safety.",
    "Name, CAS and exact graph matches are discovery links, not independently verified chemical/material identity or a certified CAS-registry match.",
    "Canonical SMILES matching preserves salts, fragments, isotopes and specified stereochemistry; no similarity, substructure, tautomer or salt normalization is performed.",
    "Unresolved source letters and identity-conflicted structures are not assigned graphs or mapped across parents, monographs or pharmacopoeias.",
    "Full parent inventories retain original source scope, assay conditions, result qualifications, candidate identity limits and separate rule screens; customer occurrence, exposure, ICH M7 class and regulatory acceptance are not established.",
    "Recorded source check dates describe local snapshots and are not a live search or a claim that every source was checked on the latest listed date.",
)


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def _canonical(value: Any) -> dict[str, Any]:
    # Invalid SMILES parser diagnostics must not echo customer queries to logs.
    try:
        from rdkit import rdBase
    except ImportError:
        return canonical_molecule_from_smiles(value)[1]
    with rdBase.BlockLogs():
        return canonical_molecule_from_smiles(value)[1]


def _parent_specs() -> list[dict[str, Any]]:
    specs = []
    for parent in PARENTS:
        names = [parent["name"], *parent["aliases"]]
        specs.append({
            "id": parent["id"], "name": parent["name"], "names": names,
            "binding_name": parent["aliases"][0], "smiles": parent["smiles"],
            "canonical_smiles": _canonical(parent["smiles"])["canonical_smiles"],
            "legacy_names": [],
        })
    for name, data in PHARMACOPEIA_DB.items():
        aliases = data.get("aliases", ())
        aliases = aliases if isinstance(aliases, (list, tuple)) else ()
        names = [name, *(alias for alias in aliases if isinstance(alias, str))]
        canonical = _canonical(data.get("smiles"))["canonical_smiles"]
        # Only an explicitly shared controlled name AND the same supported graph
        # can combine catalogue entries. A graph alone never supplies ownership.
        owners = [spec for spec in specs
                  if set(map(_normalized, names)) & set(map(_normalized, spec["names"]))
                  and canonical is not None and canonical == spec["canonical_smiles"]]
        if len(owners) == 1:
            owners[0]["legacy_names"].append(name)
            owners[0]["names"].extend(names)
        else:
            specs.append({
                "id": "legacy:" + name, "name": name, "names": names,
                "binding_name": name, "smiles": data.get("smiles"),
                "canonical_smiles": canonical, "legacy_names": [name],
            })
    return specs


def _coverage(specs: list[dict[str, Any]]) -> dict[str, Any]:
    dates = sorted({SOURCE_CHECKED_ON, GENOTOXICITY_CHECKED_ON, IDENTITY_CHECKED_ON,
                    *(record["source_checked_on"] for record in PUBLIC_RECORDS)})
    return {
        "parent_names": [spec["name"] for spec in specs],
        "parent_ids": [spec["id"] for spec in specs],
        "parent_count": len(specs), "catalogue_version": CATALOGUE_VERSION,
        "source_checked_on": max(dates), "source_checked_dates": dates,
        "source_checked_on_scope": "Latest recorded check date among loaded local snapshots; each source retains its own date.",
        "completeness": "not_established", "monograph_fulltext_reviewed": False,
    }


def _inventory(spec: dict[str, Any]) -> dict[str, Any]:
    review = build_pharmacopoeial_review(spec["binding_name"], spec["smiles"])
    # The legacy builder can also return impurity-graph hits from other parent
    # profiles. Those are not this parent's inventory and must stay separate.
    review["legacy_local_references"] = [
        item for item in review["legacy_local_references"]
        if item.get("parent") in spec["legacy_names"]
    ]
    return build_impurity_inventory(review)


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, str):
                yield item


def _row_terms(row: dict[str, Any]):
    for key in ("name", "name_ko", "raw_designations"):
        yield from _strings(row.get(key))
    chemical = row.get("genotoxicity", {}).get("chemical_reference") or {}
    candidate = row.get("identity_candidate") or {}
    for record in (chemical, candidate):
        for key in ("name", "name_ko", "aliases", "cas", "designation"):
            yield from _strings(record.get(key))
    yield from _strings(candidate.get("structure", {}).get("provider_iupac_name"))
    for record in row.get("raw_source_records", []):
        for key in ("name", "aliases", "cas"):
            yield from _strings(record.get(key))
    for source in row.get("source_assertions", []):
        yield from _strings(source.get("title"))
    for study in row.get("genotoxicity", {}).get("studies", []):
        for key in ("assay", "endpoint", "study_reference"):
            yield from _strings(study.get(key))
        yield from _strings(study.get("source", {}).get("title"))


def _valid_query(query: Any, query_type: Any) -> tuple[str | None, str | None]:
    if not isinstance(query_type, str) or query_type not in {"text", "smiles"}:
        return "invalid_query_type", None
    if not isinstance(query, str):
        return "query_must_be_text", None
    if len(query) > MAX_QUERY_LENGTH:
        return "query_too_long", None
    try:
        query.encode("utf-8")
    except UnicodeEncodeError:
        return "invalid_utf8", None
    if any(unicodedata.category(character) in {"Cc", "Cf"} for character in query):
        return "query_contains_controls", query
    return None, query


def search_impurity_evidence(query, *, query_type="text") -> dict[str, Any]:
    """Return detached complete parent inventories and explicit matched row IDs."""
    error, echoed = _valid_query(query, query_type)
    specs = _parent_specs()
    response = {
        "schema": SCHEMA, "query": echoed,
        "query_type": query_type if isinstance(query_type, str) and query_type in {"text", "smiles"} else None,
        "status": "invalid_input" if error else "empty",
        "search_scope": "local_catalogue", "automatic_external_lookup": False,
        "matches": [], "coverage": _coverage(specs), "limitations": list(LIMITATIONS),
    }
    if error:
        response["error_code"] = error
        return response
    if not query.strip():
        return response
    canonical = None
    if query_type == "smiles":
        audit = _canonical(query)
        if audit["status"] != "passed":
            response.update(status="not_loaded" if audit["status"] == "unavailable" else "invalid_input",
                            error_code="structure_processing_unavailable" if audit["status"] == "unavailable" else "unsupported_smiles")
            return response
        canonical = audit["canonical_smiles"]
    target = _normalized(query) if query_type == "text" else canonical
    for spec in specs:
        inventory = _inventory(spec)
        if query_type == "text":
            names = [_normalized(name) for name in spec["names"]]
            row_terms = [(row["row_id"], [_normalized(term) for term in _row_terms(row)])
                         for row in inventory["rows"]]
            exact_rows = [row_id for row_id, terms in row_terms if target in terms]
            # An exact impurity name (e.g. salicylic acid) outranks a partial
            # parent alias (acetylsalicylic acid); an exact parent still wins.
            parent_match = target in names or (not exact_rows and any(target in name for name in names))
            if parent_match:
                matched = [row["row_id"] for row in inventory["rows"]]
            elif exact_rows:
                matched = exact_rows
            else:
                matched = [row_id for row_id, terms in row_terms if any(target in term for term in terms)]
        else:
            parent_match = target == spec["canonical_smiles"]
            matched = ([row["row_id"] for row in inventory["rows"]] if parent_match else
                       [row["row_id"] for row in inventory["rows"]
                        if row["identity_status"] != "identity_conflict"
                        and row["structure"]["status"] not in {"unavailable", "withheld_identity_conflict"}
                        and row["structure"]["canonical_smiles"] == target])
        if parent_match or matched:
            response["matches"].append({
                "parent_id": spec["id"], "parent_name": spec["name"],
                "match_basis": "parent" if parent_match else "impurity",
                "matched_row_ids": matched, "inventory": inventory,
            })
    response["status"] = "matches" if response["matches"] else "not_loaded"
    return deepcopy(response)


def matched_inventory(match: dict[str, Any]) -> dict[str, Any]:
    """Copy the selected view while retaining the full source inventory's digest."""
    if not isinstance(match, dict) or match.get("match_basis") not in {"parent", "impurity"}:
        raise ValueError("A parent or impurity search match is required.")
    inventory = match.get("inventory")
    if not isinstance(inventory, dict) or inventory.get("schema") != INVENTORY_SCHEMA:
        raise ValueError("An impurity evidence inventory is required.")
    selected = deepcopy(inventory)
    if match["match_basis"] == "parent":
        return selected
    row_ids = match.get("matched_row_ids")
    if not isinstance(row_ids, list) or any(not isinstance(value, str) for value in row_ids):
        raise ValueError("Matched row IDs must be a list of strings.")
    wanted = set(row_ids)
    if not wanted.issubset({row["row_id"] for row in selected["rows"]}):
        raise ValueError("Matched row IDs must belong to the source parent inventory.")
    selected["source_inventory_fingerprint"] = selected["inventory_fingerprint"]
    selected["rows"] = [row for row in selected["rows"] if row["row_id"] in wanted]
    selected["inventory_fingerprint"] = _id({"parent_context": selected["parent_context"], "rows": selected["rows"]})
    return selected
