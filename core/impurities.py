"""Source occurrences and reference structures with separate study/rule layers."""
from copy import deepcopy
import hashlib
import json

from .genotoxicity import get_genotoxicity_evidence
from .impurity_identities import get_impurity_identity_candidate
from .pharmacopoeia_sources import PARENTS
from .qsar import SCREENING_LIMITATIONS, SCREENING_METHOD, _run_expert_rule_screen
from .structure import audit_rule_atoms, canonical_molecule_from_smiles


SCHEMA = "impurity-evidence-inventory.v1"


def _id(*values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=True, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()[:24]


def _structure(raw, status, *, source_url=None, scope=None):
    _, audit = canonical_molecule_from_smiles(raw)
    return {"status": status if audit["status"] == "passed" else "unavailable",
        "canonical_smiles": audit["canonical_smiles"], "graph_fingerprint": audit["graph_fingerprint"],
        "audit": audit, "source_url": source_url,
        "scope": scope or "Supplied reference graph only; chemical identity and customer-sample occurrence are not independently verified."}


def _rule_screen(structure):
    if not structure.get("canonical_smiles") or structure["status"] in {"unavailable", "withheld_identity_conflict"}:
        return None
    raw = structure["audit"]["input_smiles"]
    alerts, inventory = _run_expert_rule_screen(raw)
    result = {"status": "alert" if alerts else "review", "canonical_smiles": structure["canonical_smiles"],
        "structure_audit": deepcopy(structure["audit"]), "expert_alerts": alerts, "screening_inventory": inventory,
        "screening_method": SCREENING_METHOD, "class": "Not assigned (expert review required)",
        "limitations": list(SCREENING_LIMITATIONS), "impurity_exposure": None,
        "scope": "Limited rule matches on this row's reference/candidate graph only; not an experimental study, independent QSAR or customer impurity assessment."}
    result["rule_atom_audit"] = audit_rule_atoms(result)
    return result


def _row(identifier, origin, name, identity_status, structure, *, kind="impurity_reference", candidate=None):
    evidence = get_genotoxicity_evidence(structure.get("canonical_smiles"))
    if identity_status == "identity_conflict":
        evidence.update(coverage_status="identity_conflict", chemical_reference=None, studies=[])
    return {"row_id": identifier, "origin_kind": origin, "record_kind": kind, "name": name, "name_ko": name,
        "identity_status": identity_status, "structure": structure, "identity_candidate": deepcopy(candidate),
        "raw_designations": [], "source_assertions": [], "raw_source_records": [],
        "genotoxicity": evidence, "rule_assessment": _rule_screen(structure),
        "formation_status": "not_established", "customer_sample_status": "not_assessed",
        "impurity_exposure": None, "notes": ["참고·후보 구조와 문헌의 연결이며 실제 생성·검출·표준품 동일성의 확인이 아닙니다."]}


def _official_assertion(record, item, index):
    return {"occurrence_id": "source-" + _id(record["record_id"], index, item["designation"]),
        "record_id": record["record_id"], "designation": item["designation"], "title": record["title"],
        "url": record["url"], "pharmacopoeia": record["pharmacopoeia"], "source_kind": record["source_kind"],
        "role": item["role"], "scope": deepcopy(record["scope"]), "edition_label": record["edition_label"],
        "source_checked_on": record["source_checked_on"], "supported_claim": record["supported_claim"],
        "monograph_fulltext_reviewed": False, "requirement_status": "not_established"}


def _known_identity_conflict(item):
    # A specifically reviewed legacy inconsistency, not a nomenclature validator.
    return (item.get("parent") == "Brivaracetam" and item.get("id") == "PGI-1"
            and item.get("name") == "2-Bromobutyryl chloride" and item.get("smiles") == "CCCC(=O)Cl")


def build_impurity_inventory(pharmacopoeial_review, products=None):
    """Keep unresolved codes/materials separate; group only explicit graph references."""
    report = pharmacopoeial_review if isinstance(pharmacopoeial_review, dict) else {}
    rows, grouped = [], {}
    binding = report.get("parent_binding") or {}
    parent_input = report.get("input") or {}
    _, parent_audit = canonical_molecule_from_smiles(parent_input.get("canonical_smiles"))
    parent_reference = next((parent for parent in PARENTS if parent["id"] == binding.get("parent_id")), None)
    bound = bool(report.get("schema") == "pharmacopoeial-impurity-review.v1"
        and binding.get("status") in {"name_and_graph", "graph_only"}
        and parent_audit["status"] == "passed" and parent_reference
        and parent_audit["graph_fingerprint"] == parent_input.get("graph_fingerprint")
        and parent_audit["canonical_smiles"] == canonical_molecule_from_smiles(parent_reference["smiles"])[1]["canonical_smiles"])
    for record in report.get("records", []) if bound else []:
        if record.get("parent_id") != binding.get("parent_id"):
            continue
        for index, item in enumerate(record.get("impurities", [])):
            assertion = _official_assertion(record, item, index)
            reference = item.get("reference_structure")
            candidate = get_impurity_identity_candidate(record["record_id"], item["designation"])
            if item.get("chemical_identity") and isinstance(reference, dict):
                structure = _structure(reference.get("smiles"), "available_reference", source_url=reference.get("source_url"), scope=reference.get("scope"))
                identity, origin, name = "reference_name_linked", "official_reference", item["chemical_identity"]
            elif candidate:
                reference = candidate.get("structure") or {}
                structure = _structure(reference.get("smiles"), "candidate_reference", source_url=reference.get("source_url"),
                    scope="Official search-index name/CAS linked to a separate PubChem candidate; full USP source/COA and standard identity are not verified.")
                identity, origin, name = "source_linked_candidate", "official_identity_candidate", candidate["name"]
            else:
                structure = _structure(None, "unavailable")
                identity, origin, name = "unresolved_source_item", "official_reference", item["designation"]
            kind = "reference_material" if any(term in item["designation"].casefold() for term in
                ("system suitability", "peak identification", "impurity standard")) else "impurity_reference"
            # Explicit named references share a chemical view, while every
            # chapter/API/tablet source occurrence remains in source_assertions.
            group_key = (origin, identity, name, structure["graph_fingerprint"]) if identity == "reference_name_linked" and structure["graph_fingerprint"] else None
            row = grouped.get(group_key) if group_key else None
            if row is None:
                row = _row("impurity-" + _id(group_key or assertion["occurrence_id"]), origin, name, identity, structure, kind=kind, candidate=candidate)
                if identity == "reference_name_linked":
                    chemical = row["genotoxicity"].get("chemical_reference")
                    if chemical:
                        row["name_ko"] = chemical.get("name_ko") or name
                if candidate:
                    row["notes"].append("공식 검색 메타데이터에 연결한 후보입니다. 약전 원문·COA의 화학적 동일성을 확인한 구조가 아닙니다.")
                rows.append(row)
                if group_key:
                    grouped[group_key] = row
            row["source_assertions"].append(assertion)
            row["raw_designations"].append(item["designation"])
            row["raw_source_records"].append({"record_id": record["record_id"], "item_index": index, "item": deepcopy(item)})
    legacy = list(report.get("legacy_local_references", []))
    legacy_keys = {(item.get("parent"), item.get("id"), item.get("name"), item.get("smiles")) for item in legacy}
    for product in products or []:
        if product.get("origin_kind") == "legacy_local_reference":
            item = product.get("known_match") if isinstance(product.get("known_match"), dict) else product
            key = (item.get("parent"), item.get("id"), item.get("name"), item.get("smiles"))
            if key not in legacy_keys:
                legacy.append(item)
                legacy_keys.add(key)
    for index, item in enumerate(legacy):
        structure = _structure(item.get("smiles"), "unverified_stored_graph", source_url=item.get("source_url"))
        conflict = _known_identity_conflict(item)
        if conflict:
            structure.update(status="withheld_identity_conflict", canonical_smiles=None, graph_fingerprint=None)
        row = _row("impurity-" + _id("legacy", item.get("parent"), item.get("id"), item.get("name"), item.get("smiles"), index),
            "legacy_local_reference", item.get("name") or "Local reference", "identity_conflict" if conflict else "legacy_unverified", structure)
        row["raw_designations"] = [item.get("id") or item.get("name") or "Local reference"]
        row["source_assertions"] = [{"occurrence_id": "legacy-" + _id(item.get("parent"), item.get("id"), index),
            "record_id": item.get("id"), "designation": row["raw_designations"][0], "title": item.get("source_name") or "Unverified local reference",
            "url": item.get("source_url"), "pharmacopoeia": None, "source_kind": "legacy_local_reference", "role": "unverified_reference",
            "scope": "Name/graph-linked local claim only; parent applicability and source content remain unverified.",
            "edition_label": "미확인", "source_checked_on": None, "parent_binding": deepcopy(item.get("parent_binding"))}]
        row["raw_source_records"] = [deepcopy(item)]
        if conflict:
            row["notes"].append("이 로컬 항목은 명칭에 bromine이 있지만 저장 그래프에는 Br 원자가 없습니다. 잘못된 동일성 연결을 피하려고 명칭의 구조·선별·문헌 연결을 보류했습니다.")
        rows.append(row)
    for index, item in enumerate(products or []):
        if item.get("origin_kind") == "legacy_local_reference":
            continue  # already represented by the complete legacy reference list
        predicted = item.get("origin_kind") == "reaction_prediction"
        structure = _structure(item.get("smiles"), "predicted_graph" if predicted else "unverified_stored_graph")
        row = _row("impurity-" + _id("reaction" if predicted else "unclassified", item.get("pathway"), item.get("smiles"), index),
            "reaction_prediction" if predicted else "unclassified_reference", item.get("name") or item.get("pathway") or "Unclassified reference",
            "predicted_graph" if predicted else "unclassified", structure, kind="reaction_hypothesis" if predicted else "unclassified_reference")
        row["raw_designations"] = [item.get("name") or item.get("pathway") or "Unclassified reference"]
        row["source_assertions"] = [{"occurrence_id": "reaction-" + _id(item.get("pathway"), item.get("smiles"), index),
            "record_id": None, "designation": row["raw_designations"][0], "title": item.get("pathway") or "Unclassified reference",
            "url": item.get("source_url"), "pharmacopoeia": None, "source_kind": row["origin_kind"], "role": "hypothesis" if predicted else "unverified_reference",
            "scope": "Implemented reaction-rule output; formation, mechanism and customer relevance are not established." if predicted else
                "Unclassified supplied reference; origin, chemical identity and customer relevance are not established.",
            "edition_label": "반응 규칙 가설" if predicted else "미확인", "source_checked_on": None}]
        row["raw_source_records"] = [deepcopy(item)]
        rows.append(row)
    payload = {"parent_context": {"input": deepcopy(report.get("input")), "parent_binding": deepcopy(binding)}, "rows": rows}
    return {"schema": SCHEMA, **payload, "inventory_fingerprint": _id(payload),
        "official_sources_bound": bound, "parent_dose_is_impurity_exposure": False,
        "customer_sample_status": "not_assessed", "completeness": "not_established",
        "limitations": ["출처 항목·미검증 참고·반응 가설의 목록이며 실제 불순물의 생성·검출이나 전체 불순물 수를 확정하지 않습니다.",
            "명시적 참고 이름·그래프가 같은 경우에만 문헌 보기용으로 묶고, 각조·제형·역할별 원출처는 모두 보존합니다.",
            "약전 문자·표준품·적합성 물질은 화학적 동일성이 확인되지 않으면 개별 구조로 추정하지 않습니다.",
            "문헌 결과와 제한된 SMARTS 일치는 별개입니다. 부모 약물 용량을 불순물 노출·허용한도로 사용하지 않습니다."]}


def impurity_inventory_text(report):
    if not isinstance(report, dict) or report.get("schema") != SCHEMA:
        return "Impurity list unavailable; no negative genotoxicity or absence conclusion."
    lines = ["Impurity structure and evidence list (not sample detection or a safety/classification assessment):"]
    for row in report["rows"]:
        lines.append(f"- {row['row_id']} | {row['name']} | {row['origin_kind']} | identity={row['identity_status']} | reference SMILES={row['structure']['canonical_smiles'] or 'not established'}")
        if row["structure"].get("source_url"):
            lines.append("  Separate reference graph source: " + row["structure"]["source_url"] + "; standard/sample identity not established.")
        for source in row["source_assertions"]:
            lines.append(f"  Source: {source['title']} | {source['designation']} | {source['scope']} | {source['url'] or 'unverified/no URL'}")
        if row["identity_candidate"]:
            candidate = row["identity_candidate"]
            lines.append(f"  Identity candidate only: {candidate['identity_source']['url']} | official search-index metadata; full source/COA not reviewed. Graph: {candidate['structure'].get('source_url')}")
        for study in row["genotoxicity"]["studies"]:
            source = study["source"]
            lines.append(f"  Reported study: {study['study_id']} | {study['assay']} | {study['reported_result']} | {study['test_system']} | {source['locator']} | {source['url']}")
            conditions = " | ".join(f"{key}={study.get(key) or 'not reported'}" for key in
                ("study_type", "species", "metabolic_activation", "route", "dose_text", "exposure_time"))
            lines.append("  Study context: " + conditions)
            lines.append(f"  Qualification: {study['reporter_qualification']} | {'; '.join(study['limitations'])}")
            lines.append(f"  Source access: {source['access_kind']}; original study independently reviewed=False; group={study['source_group_id']}.")
        lines.append("  Formation/customer presence/exposure: not established; no ICH M7 class or acceptable intake assigned.")
    return "\n".join(lines)
