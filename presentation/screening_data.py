"""Pure display tables for recorded rule execution and descriptive structure.

No current rule definitions are consulted, no prediction model is run, and no
record bucket or structural count establishes toxicity, validation or safety.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from typing import Any

import pandas as pd


_RULE_COLUMNS = ["규칙", "실행 상태", "일치 수", "rule_id", "SMARTS", "matched_atoms"]
_FEATURE_COLUMNS = ["구조 특징", "개수", "정의", "feature_id", "matched_atoms"]
_COMPOSITION_COLUMNS = ["근거 구분", "기록 수", "bucket_id"]
_INVENTORY_SCHEMA = "structural-rule-execution.v1"
_RULE_METHODS = {"Rule-based structural alert screening", "Expert Rule-based"}
_RULE_RECORD_TYPES = {"structural rule match", "structural screening observation"}
_LOCAL_RECORD_TYPES = {"unverified local assay assertion", "unverified local historical assertion"}
_BUCKETS = (
    ("rule_screen", "규칙 스크리닝 기록"),
    ("unverified_local", "미검증 로컬 기록"),
    ("other", "기타 기록"),
)


def _mapping(value: Any) -> Mapping[str, Any] | None:
    if isinstance(value, Mapping):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    return None


def _string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _integer(value: Any) -> bool:
    return type(value) is int and value >= 0


def _empty(columns: list[str], reason: str) -> pd.DataFrame:
    table = pd.DataFrame(columns=columns)
    table.attrs.update(availability="unavailable", reason=reason)
    return table


def _canonical_molecule(source: Any):
    """Return a new molecule parsed in canonical SMILES order, never mutate input."""
    try:
        from rdkit import Chem
    except ImportError:
        return None, None, "RDKit unavailable; no structural counts were calculated."
    try:
        from core.structure import canonical_molecule_from_smiles

        if isinstance(source, str):
            text = source
        elif isinstance(source, Chem.Mol):
            if source.GetStereoGroups():
                return None, None, "Enhanced stereo metadata is unsupported; no annotations were silently removed."
            text = Chem.MolToSmiles(source, isomericSmiles=True)
        else:
            return None, None, "A valid molecule or nonempty SMILES is required."
        molecule, audit = canonical_molecule_from_smiles(text)
        if molecule is None:
            return None, None, "; ".join(audit["errors"])
        return molecule, audit["canonical_smiles"], None
    except Exception:
        return None, None, "Molecule parsing was unavailable; no structural counts were calculated."


def executed_rule_coverage(result: Any) -> pd.DataFrame:
    """Display only an internally consistent, molecule-linked execution snapshot.

    A missing/legacy/malformed snapshot stays unavailable. Successful unmatched
    rows may contain zero; failed or unperformed rows retain unknown counts.
    Snapshot consistency checks do not authenticate or scientifically validate it.
    """
    result = _mapping(result)
    if result is None:
        return _empty(_RULE_COLUMNS, "Assessment result unavailable.")
    inventory = _mapping(result.get("screening_inventory"))
    if inventory is None:
        return _empty(_RULE_COLUMNS, "Stored rule execution snapshot unavailable; current rules were not inferred.")
    if _text(inventory.get("schema")) != _INVENTORY_SCHEMA:
        return _empty(_RULE_COLUMNS, "Rule execution snapshot schema unavailable or unsupported.")
    status = inventory.get("execution_status")
    result_status = result.get("status")
    if (_text(status) not in {"completed", "partial", "unavailable"}
            or _text(result_status) not in {"review", "alert", "error"}):
        return _empty(_RULE_COLUMNS, "Recorded execution or assessment status is unsupported.")
    if result_status == "error" and status != "unavailable":
        return _empty(_RULE_COLUMNS, "Assessment error conflicts with the recorded execution status.")
    rules = inventory.get("rules")
    count, executed = inventory.get("rule_count"), inventory.get("executed_rule_count")
    if (not isinstance(rules, list) or not _integer(count) or not _integer(executed)
            or len(rules) != count or executed > count or not _string(inventory.get("ruleset_version"))):
        return _empty(_RULE_COLUMNS, "Rule execution snapshot counts or metadata are malformed.")
    if not isinstance(inventory.get("limitations"), list) or any(not isinstance(item, str) for item in inventory["limitations"]):
        return _empty(_RULE_COLUMNS, "Rule execution snapshot limitations are malformed.")
    canonical = inventory.get("canonical_smiles")
    assessment_canonical = result.get("canonical_smiles")
    if ((canonical is not None and not _string(canonical))
            or (assessment_canonical is not None and not _string(assessment_canonical))):
        return _empty(_RULE_COLUMNS, "Recorded canonical structure is malformed.")
    if canonical != assessment_canonical or (executed and not _string(canonical)):
        return _empty(_RULE_COLUMNS, "Rule execution snapshot is not linked to the assessed canonical structure.")
    if canonical is not None and not _string(canonical):
        return _empty(_RULE_COLUMNS, "Recorded canonical structure is malformed.")
    atom_count = None
    if canonical is not None:
        molecule, parsed_canonical, error = _canonical_molecule(canonical)
        if error or parsed_canonical != canonical:
            return _empty(_RULE_COLUMNS, "Recorded canonical structure could not be checked; execution counts remain unavailable.")
        atom_count = molecule.GetNumAtoms()
    rows, identifiers, identities = [], set(), []
    completed = 0
    for rule in rules:
        if not isinstance(rule, Mapping):
            return _empty(_RULE_COLUMNS, "Stored rule execution row is malformed.")
        name, smarts, identifier = rule.get("rule_name"), rule.get("smarts"), rule.get("rule_id")
        if not _string(name) or not _string(smarts) or not _string(identifier) or identifier in identifiers:
            return _empty(_RULE_COLUMNS, "Stored rule identity is missing, duplicated or malformed.")
        identity = json.dumps([name, smarts], ensure_ascii=False, separators=(",", ":"))
        if identifier != "rule-" + hashlib.sha256(identity.encode()).hexdigest()[:16]:
            return _empty(_RULE_COLUMNS, "Recorded rule identifier does not match its stored name and SMARTS.")
        identifiers.add(identifier)
        identities.append([name, smarts])
        execution = _text(rule.get("execution_status"))
        matches, atoms, error = rule.get("match_count"), rule.get("matched_atoms"), rule.get("error")
        if error is not None and not isinstance(error, str):
            return _empty(_RULE_COLUMNS, "Recorded rule error metadata is malformed.")
        if execution == "completed":
            if error or not _integer(matches) or not isinstance(atoms, list) or len(atoms) != matches:
                return _empty(_RULE_COLUMNS, "Completed rule counts and atom matches are inconsistent.")
            try:
                from rdkit import Chem

                query = Chem.MolFromSmarts(smarts)
            except Exception:
                query = None
            if query is None or query.GetNumAtoms() == 0:
                return _empty(_RULE_COLUMNS, "Completed rule has an unavailable stored SMARTS query.")
            query_width = query.GetNumAtoms()
            unique_matches = set()
            for match in atoms:
                if (not isinstance(match, list) or len(match) != query_width or any(not _integer(index) for index in match)
                        or len(set(match)) != len(match) or atom_count is None or any(index >= atom_count for index in match)):
                    return _empty(_RULE_COLUMNS, "Recorded atom matches are malformed or outside the canonical molecule.")
                unique_matches.add(tuple(sorted(match)))
            if len(unique_matches) != matches:
                return _empty(_RULE_COLUMNS, "Recorded atom matches are duplicated.")
            completed += 1
        elif execution in {"failed", "not_performed"}:
            if matches is not None or atoms is not None or (execution == "failed" and not _string(error)):
                return _empty(_RULE_COLUMNS, "Uncompleted rule must retain an unknown count and atom mapping.")
        else:
            return _empty(_RULE_COLUMNS, "Recorded per-rule execution status is unsupported.")
        rows.append({"규칙": name, "실행 상태": execution, "일치 수": matches if execution == "completed" else pd.NA,
                     "rule_id": identifier, "SMARTS": smarts, "matched_atoms": deepcopy(atoms)})
    expected_status = "completed" if completed and completed == count else "partial" if completed else "unavailable"
    fingerprint = hashlib.sha256(json.dumps(identities, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    if (executed != completed or status != expected_status
            or not isinstance(inventory.get("ruleset_fingerprint"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", inventory["ruleset_fingerprint"])
            or inventory["ruleset_fingerprint"] != fingerprint):
        return _empty(_RULE_COLUMNS, "Recorded rule totals, execution status or ruleset fingerprint are inconsistent.")
    table = pd.DataFrame(rows, columns=_RULE_COLUMNS)
    table["일치 수"] = pd.array(table["일치 수"], dtype="Int64")
    table.attrs.update(
        availability="available" if completed else "unavailable",
        reason="Recorded execution snapshot only; not validated mutagenicity coverage." if completed else "No rule execution was completed; counts remain unknown.",
        execution_status=status, rule_count=count, executed_rule_count=executed,
        ruleset_version=inventory["ruleset_version"], ruleset_fingerprint=fingerprint,
        canonical_smiles=canonical, limitations=deepcopy(inventory["limitations"]),
        rule_labels={r["rule_id"]: deepcopy(r["label"]) for r in rules
                     if isinstance(r.get("label"), dict)
                     and all(isinstance(r["label"].get(lang), str) and r["label"][lang].strip()
                             for lang in ("ko", "en"))},
    )
    return table


def structural_feature_counts(smiles_or_mol: Any) -> pd.DataFrame:
    """Count explicit RDKit structural descriptors on a new canonical molecule.

    Aromatic rings follow RDKit's ring basis and aromatic bond flags. Amide
    counts are unique carbonyl-C–N single bonds (urea can count twice); neutral
    OH counts include alcohol, phenol and carboxylic-acid OH. These are solely
    structural descriptions, without pharmacology or toxicology conclusions.
    """
    molecule, canonical, error = _canonical_molecule(smiles_or_mol)
    if error:
        return _empty(_FEATURE_COLUMNS, error)
    from rdkit import Chem

    aromatic = [list(atoms) for atoms, bonds in zip(molecule.GetRingInfo().AtomRings(), molecule.GetRingInfo().BondRings())
                if all(molecule.GetBondWithIdx(index).GetIsAromatic() for index in bonds)]
    amide_query = Chem.MolFromSmarts("[CX3](=[OX1])-[N,n]")
    hydroxyl_query = Chem.MolFromSmarts("[O;X2;H1;+0]")
    if amide_query is None or hydroxyl_query is None:
        return _empty(_FEATURE_COLUMNS, "Descriptive substructure query unavailable; no counts were calculated.")
    amide = []
    seen = set()
    for match in molecule.GetSubstructMatches(amide_query):
        bond = (match[0], match[2])
        if bond not in seen:
            seen.add(bond)
            amide.append(list(match))
    hydroxyl = [list(match) for match in molecule.GetSubstructMatches(hydroxyl_query)]
    rows = [
        {"구조 특징": "방향족 고리", "개수": len(aromatic), "정의": "RDKit 고리 기저에서 모든 결합이 방향족인 고리 수", "feature_id": "aromatic_rings", "matched_atoms": aromatic},
        {"구조 특징": "아미드 결합", "개수": len(amide), "정의": "C(=O)–N 단일 결합 수; 요소·다중 아미드는 결합별 계산", "feature_id": "amide", "matched_atoms": amide},
        {"구조 특징": "OH기", "개수": len(hydroxyl), "정의": "중성 2가 O에 H가 하나인 기; 알코올·페놀·카복실산 OH 포함", "feature_id": "hydroxyl", "matched_atoms": hydroxyl},
    ]
    table = pd.DataFrame(rows, columns=_FEATURE_COLUMNS)
    table["개수"] = pd.array(table["개수"], dtype="Int64")
    table.attrs.update(availability="available", canonical_smiles=canonical,
                       meaning="Descriptive structural counts only; not toxicity, pharmacology, model features or screening conclusions.")
    return table


def _evidence_bucket(record: Any) -> str:
    record = _mapping(record)
    if record is None:
        return "other"
    details = _mapping(record.get("details")) or {}
    local_type = _text(record.get("evidence_type")) in _LOCAL_RECORD_TYPES
    local_method = _text(record.get("method")) == "Unverified local dossier" or _text(details.get("method")) == "Unverified local dossier"
    local_origin = _text(record.get("record_origin")) == "local_dossier" or _text(details.get("record_origin")) == "local_dossier"
    unverified = (_text(record.get("verification_status")) == "unverified" or _text(details.get("verification_status")) == "unverified"
                  or record.get("source_verified") is False or details.get("source_verified") is False)
    if local_type or local_method or (local_origin and unverified):
        return "unverified_local"
    if _text(record.get("evidence_type")) in _RULE_RECORD_TYPES or _text(record.get("method")) in _RULE_METHODS:
        return "rule_screen"
    return "other"


def evidence_record_composition(result_or_records: Any) -> pd.DataFrame:
    """Count every supplied record slot; unknown/malformed items stay 'other'.

    Names, confidence labels and claimed experimental tiers do not establish
    verified observations. Buckets neither establish independence nor validation.
    """
    result = _mapping(result_or_records)
    if result is not None:
        if "evidence_objects" not in result:
            return _empty(_COMPOSITION_COLUMNS, "Evidence record inventory unavailable.")
        records = result["evidence_objects"]
    else:
        records = result_or_records
    if not isinstance(records, Iterable) or isinstance(records, (str, bytes, Mapping, pd.DataFrame)):
        return _empty(_COMPOSITION_COLUMNS, "Evidence record inventory unavailable or malformed.")
    try:
        records = list(records)
    except (TypeError, ValueError):
        return _empty(_COMPOSITION_COLUMNS, "Evidence record inventory could not be read as a sequence.")
    counts = Counter(_evidence_bucket(record) for record in records)
    table = pd.DataFrame([{"근거 구분": label, "기록 수": counts[bucket], "bucket_id": bucket}
                          for bucket, label in _BUCKETS if counts[bucket]], columns=_COMPOSITION_COLUMNS)
    table["기록 수"] = pd.array(table["기록 수"], dtype="Int64")
    table.attrs.update(availability="available", total_records=len(records),
        malformed_records=sum(_mapping(record) is None for record in records),
        count_basis="All supplied record slots, not independent sources, verified observations, scientific quality or toxicity.")
    return table
