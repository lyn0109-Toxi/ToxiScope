"""Exact-source identity candidates, separate from pharmacopoeial assertions.

Official USP search-index metadata supplies names/CAS identifiers. PubChem
supplies separate reference graphs. Full USP store pages and certificates were
not accessed; no standard identity, sample occurrence or biological conclusion
is verified by this cross-reference. Letter labels are never generalized.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any


IDENTITY_CANDIDATE_VERSION = "source-linked-impurity-identities.v1"
IDENTITY_CHECKED_ON = "2026-12-04"
_PUG_QUERY = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/74325,11972,904,10871,1326,5429,4687/property/IUPACName,SMILES,ConnectivitySMILES/JSON"

# Chemical names retain the official indexed USP wording. Provider IUPAC names
# and unmodified SMILES are retained separately from strict canonical graphs.
_ROWS = (
    ("usp-apap-api", "USP Acetaminophen Related Compound B RS", "usp-apap-b-identity-candidate",
     "N-(4-hydroxyphenyl)propanamide", "1693-37-4", "1003027", 74325,
     "N-(4-hydroxyphenyl)propanamide", "CCC(=O)NC1=CC=C(C=C1)O", "CCC(=O)Nc1ccc(O)cc1"),
    ("usp-apap-api", "USP Acetaminophen Related Compound C RS", "usp-apap-c-identity-candidate",
     "N-(2-hydroxyphenyl)acetamide", "614-80-2", "1003031", 11972,
     "N-(2-hydroxyphenyl)acetamide", "CC(=O)NC1=CC=CC=C1O", "CC(=O)Nc1ccccc1O"),
    ("usp-apap-api", "USP Acetaminophen Related Compound D RS", "usp-apap-d-identity-candidate",
     "N-phenylacetamide", "103-84-4", "1003042", 904,
     "N-phenylacetamide", "CC(=O)NC1=CC=CC=C1", "CC(=O)Nc1ccccc1"),
    ("usp-apap-api", "USP Acetaminophen Related Compound J RS", "usp-apap-j-identity-candidate",
     "N-(4-chlorophenyl)acetamide", "539-03-7", "1003100", 10871,
     "N-(4-chlorophenyl)acetamide", "CC(=O)NC1=CC=C(C=C1)Cl", "CC(=O)Nc1ccc(Cl)cc1"),
    ("usp-caffeine-api", "USP Caffeine Related Compound C RS", "usp-caffeine-c-identity-candidate",
     "1,3,9-Trimethyl-3,9-dihydro-1H-purine-2,6-dione", "519-32-4", "1086063", 1326,
     "1,3,9-trimethylpurine-2,6-dione", "CN1C=NC2=C1N(C(=O)N(C2=O)C)C", "Cn1c(=O)c2ncn(C)c2n(C)c1=O"),
    ("usp-caffeine-api", "USP Caffeine Related Compound D RS", "usp-caffeine-d-identity-candidate",
     "3,7-Dimethyl-3,7-dihydro-1H-purine-2,6-dione", "83-67-0", "1086064", 5429,
     "3,7-dimethylpurine-2,6-dione", "CN1C=NC2=C1C(=O)NC(=O)N2C", "Cn1cnc2c1c(=O)[nH]c(=O)n2C"),
    ("usp-caffeine-api", "USP Caffeine Related Compound F RS", "usp-caffeine-f-identity-candidate",
     "1,7-Dimethyl-3,7-dihydro-1H-purine-2,6-dione", "611-59-6", "1086066", 4687,
     "1,7-dimethyl-3H-purine-2,6-dione", "CN1C=NC2=C1C(=O)N(C(=O)N2)C", "Cn1c(=O)[nH]c2ncn(C)c2c1=O"),
)


def _candidate(row) -> dict[str, Any]:
    record_id, designation, candidate_id, name, cas, product, cid, provider_name, raw_smiles, smiles = row
    return {
        "record_id": record_id, "designation": designation, "candidate_id": candidate_id,
        "name": name, "cas": cas, "status": "source_linked_candidate", "identity_verified": False,
        "structure": {"smiles": smiles, "cid": cid,
            "source_url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
            "checked_on": IDENTITY_CHECKED_ON, "source_query_url": _PUG_QUERY,
            "raw_provider_smiles": raw_smiles, "provider_iupac_name": provider_name,
            "identity_verified": False,
            "scope": "Separate PubChem reference graph linked by indexed chemical name/CAS; not verification of a USP standard, customer material or impurity formation."},
        "identity_source": {"url": f"https://store.usp.org/product/{product}",
            "title": designation.removeprefix("USP ").removesuffix(" RS") + " — USP Store",
            "access_scope": "official_search_index_metadata", "checked_on": IDENTITY_CHECKED_ON,
            "full_source_accessed": False},
        "customer_impurity_presence_established": False, "detected_in_customer_sample": None,
        "observation_status": "not_assessed",
        "limitations": [
            "Official search-index metadata only; full USP store source and certificate of analysis were not accessed.",
            "Name/CAS-linked candidate only; pharmacopoeial reference-standard identity and impurity occurrence or formation remain unverified.",
            "The exact source record and designation are required; impurity letters are not mapped across parents, monographs or pharmacopoeias.",
        ],
    }


IDENTITY_CANDIDATES = tuple(_candidate(row) for row in _ROWS)
_BY_SOURCE = {(candidate["record_id"], candidate["designation"]): candidate for candidate in IDENTITY_CANDIDATES}


def get_impurity_identity_candidate(record_id: str, designation: str) -> dict[str, Any] | None:
    """Return a detached exact-source candidate; perform no network or inference."""
    if not isinstance(record_id, str) or not isinstance(designation, str):
        return None
    candidate = _BY_SOURCE.get((record_id, designation))
    return deepcopy(candidate) if candidate is not None else None
