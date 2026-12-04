"""Scoped public pharmacopoeial references; never a compliance assessment."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import unicodedata
from typing import Any

from .compendial import match_known_impurities
from .pharmacopoeia_sources import AUTHORITIES, AUTHORITY_SOURCES, CATALOGUE_VERSION, PARENTS, PUBLIC_RECORDS, SOURCE_CHECKED_ON
from .structure import canonical_molecule_from_smiles


SCHEMA = "pharmacopoeial-impurity-review.v1"


def _name(value):
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold() if isinstance(value, str) else ""


def build_pharmacopoeial_review(compound_name, smiles, *, dosage_form=None) -> dict[str, Any]:
    """Build an offline source snapshot without sending customer data anywhere.

    Exact names and exact supported graph representations are separate checks.
    Name-only or conflicting source leads never become compound-bound records.
    No applicable limit, complete monograph or batch compliance is inferred.
    """
    _, structure = canonical_molecule_from_smiles(smiles)
    name = _name(compound_name)
    named = next((parent for parent in PARENTS if name and name in {_name(alias) for alias in parent["aliases"]}), None)
    graph_parent = None
    if structure["status"] == "passed":
        graph_parent = next((parent for parent in PARENTS if
            canonical_molecule_from_smiles(parent["smiles"])[1]["canonical_smiles"] == structure["canonical_smiles"]), None)
    if named and graph_parent and named["id"] == graph_parent["id"]:
        binding_status, selected = "name_and_graph", graph_parent
    elif named and structure["status"] == "passed":
        binding_status, selected = "mismatch", None
    elif graph_parent:
        binding_status, selected = "graph_only", graph_parent
    elif named:
        binding_status, selected = "name_only", None
    else:
        binding_status, selected = ("unmatched" if structure["status"] == "passed" else "unavailable"), None
    records = deepcopy([record for record in PUBLIC_RECORDS if selected and record["parent_id"] == selected["id"]])
    unbound = deepcopy([record for record in PUBLIC_RECORDS if named and selected is None and record["parent_id"] == named["id"]])
    binding = {
        "status": binding_status, "parent_id": selected["id"] if selected else None,
        "reference_name": selected["name"] if selected else None,
        "name_parent_id": named["id"] if named else None,
        "graph_parent_id": graph_parent["id"] if graph_parent else None,
        "input_structure_status": structure["status"],
        "reference_structure_source_url": selected["structure_source_url"] if selected else named["structure_source_url"] if named else None,
        "identity_verified": False,
        "scope": "Exact alias/implemented PubChem graph-reference matching for source discovery only; not verification of a material, salt form, pharmacopeial standard or regulatory applicability.",
    }
    authorities = []
    for authority in AUTHORITIES:
        associated = [record["record_id"] for record in records if record["pharmacopoeia"] == authority["id"]]
        coverage = "public_records_only" if associated else "not_loaded"
        if binding_status == "mismatch":
            coverage = "name_structure_conflict"
        elif structure["status"] != "passed":
            coverage = "structure_unavailable"
        authorities.append({**authority, "coverage_status": coverage, "record_ids": associated,
            "monograph_fulltext_reviewed": False, "completeness": "not_established",
            "requirement_status": "not_established", "source_checked_on": max([record["source_checked_on"] for record in records if record["pharmacopoeia"] == authority["id"]] or [SOURCE_CHECKED_ON]),
            "search_terms": [selected["name"] if selected else compound_name] if isinstance(compound_name, str) else [],
            "limits": None,
            "needs_review": ["현재 적용할 각조·제형·판·추보의 원문과 허용기준 확인이 필요합니다.",
                             "자료 미적재·미확인은 약전 미수재나 불순물 부재를 뜻하지 않습니다."]})
    legacy = deepcopy(match_known_impurities(compound_name, smiles if structure["status"] == "passed" else None))
    for item in legacy:
        item["reference_support"] = "legacy_local_unverified"
        item["parent_graph_binding"] = "not_established"
        item["scope"] = "Unverified local name/graph reference lead; not an official monograph finding or observed degradation product."
    dataset_digest = hashlib.sha256(json.dumps({"records": PUBLIC_RECORDS, "parents": PARENTS, "authority_sources": AUTHORITY_SOURCES}, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        "schema": SCHEMA, "catalogue_version": CATALOGUE_VERSION, "catalogue_fingerprint": dataset_digest,
        "source_checked_on": max([record["source_checked_on"] for record in records] or [SOURCE_CHECKED_ON]), "automatic_live_search": False,
        "input": {"compound_name": compound_name if isinstance(compound_name, str) else None,
                  "canonical_smiles": structure["canonical_smiles"], "graph_fingerprint": structure["graph_fingerprint"],
                  "input_sha256": structure["input_sha256"], "dosage_form": dosage_form if isinstance(dosage_form, str) else None},
        "parent_binding": binding, "pharmacopoeias": authorities, "records": records,
        "name_candidate_records": unbound, "legacy_local_references": legacy,
        "authority_sources": deepcopy(list(AUTHORITY_SOURCES)),
        "monograph_fulltext_reviewed": False, "completeness": "not_established",
        "customer_impurity_presence_established": False, "compliance_established": False,
        "limits": ["이 목록은 확인한 공개 자료의 제한된 스냅샷이며 약전 전문이나 전체 불순물 데이터베이스가 아닙니다.",
                   "허용기준·정량값·약전 적합성·고객 시료의 불순물 검출 또는 실제 분해를 판정하지 않습니다.",
                   "원료와 각 제형의 각조, 국가별 약전, 인용 연도와 유효 판은 서로 구분해야 합니다.",
                   "표준품 이름·피크 문자·반응 예측 사이에 화학적 동일성이나 문자의 동등성을 자동 부여하지 않습니다.",
                   "KP는 고시 경로만 확인했으며 품목별 별표 원문·불순물·수치 한도는 아직 확인하지 않았습니다."],
    }


def pharmacopoeial_review_text(report):
    """Concise export appendix retaining scope and actual source URLs."""
    if not isinstance(report, dict) or report.get("schema") != SCHEMA:
        return "Pharmacopoeial sources: not available; no absence or compliance conclusion."
    lines = ["Pharmacopoeial public-source review (not a compliance assessment):",
             f"Catalogue: {report['catalogue_version']}; sources checked {report['source_checked_on']}.",
             f"Parent source binding: {report['parent_binding']['status']}; identity not independently verified.",
             "Full monographs/effective editions/acceptance limits are not verified. Customer impurity presence is not established."]
    for authority in report["pharmacopoeias"]:
        lines.append(f"- {authority['id']}: {authority['coverage_status']}; {len(authority['record_ids'])} loaded public source record(s).")
    for record in report["records"]:
        lines.append(f"- {record['pharmacopoeia']} | {record['title']} | {record['source_kind']} | {record['scope']['dosage_form']} | {record['edition_label']} | {record['url']}")
    for source in report["authority_sources"]:
        lines.append(f"- Authority metadata only: {source['pharmacopoeia']} | {source['source_kind']} | {source['access_scope']} | {source['url']}; not compound-specific evidence.")
    if report["name_candidate_records"]:
        lines.append("Name-only references are retained separately; conflicting/unavailable structures do not establish source applicability.")
    lines.append("KP notice metadata alone does not establish compound-specific requirements. Local leads and reaction hypotheses remain separate, unverified records.")
    return "\n".join(lines)
