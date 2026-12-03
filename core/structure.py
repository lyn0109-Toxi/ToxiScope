"""Technical molecular processing checks, never identity or toxicity validation."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from numbers import Integral
from typing import Any


STRUCTURE_AUDIT_SCHEMA = "molecular-structure-audit.v1"
RULE_ATOM_AUDIT_SCHEMA = "rule-atom-consistency.v1"
AUDIT_VERSION = "strict-smiles-processing.v1"
PARSER_POLICY_VERSION = "strict-smiles.v1"
_CHECKS = ("input_format", "strict_parse", "sanitization", "defined_atoms", "supported_bonds", "stereo_preservation", "canonical_roundtrip")
_SCOPE = "Technical processing of the supplied molecular graph only; not chemical identity, biological validity, safety or regulatory validation."


def _utf8_bytes(value):
    if not isinstance(value, str):
        return None
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError:
        return None


def _text(value):
    return isinstance(value, str) and _utf8_bytes(value) is not None


def _check(report, check_id, status, detail):
    report["checks"].append({"check_id": check_id, "status": status, "detail": detail})


def _failure(report, check_id, message, *, unavailable=False):
    _check(report, check_id, "failed", message)
    report["status"] = "unavailable" if unavailable else "failed"
    report["errors"].append(message)
    done = {item["check_id"] for item in report["checks"]}
    for pending in _CHECKS:
        if pending not in done:
            _check(report, pending, "not_performed", "Earlier processing check did not complete.")
    return None, report


def canonical_molecule_from_smiles(smiles: Any) -> tuple[Any | None, dict[str, Any]]:
    """Return a canonical-order Mol and a JSON-safe technical audit.

    Outer whitespace is permitted. Names, CX metadata, internal whitespace,
    undefined/query atoms and unsupported bond extensions are rejected rather
    than silently discarded. Explicit H, fragments, charges and isotopes remain.
    """
    encoded_input = _utf8_bytes(smiles)
    report = {
        "schema": STRUCTURE_AUDIT_SCHEMA, "audit_version": AUDIT_VERSION,
        "status": "unavailable", "scope": _SCOPE,
        "input_smiles": smiles if encoded_input is not None else None,
        "input_sha256": hashlib.sha256(encoded_input).hexdigest() if encoded_input is not None else None,
        "input_ascii_repr": ascii(smiles) if isinstance(smiles, str) and encoded_input is None else None,
        "parser_policy_version": PARSER_POLICY_VERSION,
        "canonical_smiles": None, "graph_fingerprint": None, "rdkit_version": None,
        "parser_policy": {"parseName": False, "allowCXSMILES": False, "removeHs": False,
                          "internal_whitespace": "rejected", "fragment_policy": "preserve all",
                          "charge_policy": "preserve; no neutralization"},
        "checks": [], "summary": {}, "fragments": [],
        "canonical_roundtrip": {"status": "not_performed", "canonical_smiles": None, "roundtrip_smiles": None},
        "warnings": [], "errors": [], "identity_verified": False,
        "biological_validity_established": False,
    }
    if isinstance(smiles, str) and encoded_input is None:
        return _failure(report, "input_format", "Input contains invalid Unicode that cannot be encoded as UTF-8; no hash or graph was fabricated. The raw input is retained only as an escaped ASCII representation.")
    if not isinstance(smiles, str) or not smiles.strip():
        return _failure(report, "input_format", "A nonempty SMILES string is required.")
    text = smiles.strip()
    if any(character.isspace() for character in text) or "|" in text:
        return _failure(report, "input_format", "Only a SMILES graph is supported; trailing names, internal whitespace and CX metadata must not be silently discarded.")
    _check(report, "input_format", "passed", "SMILES-only input; outer whitespace removed without changing graph content.")
    try:
        from rdkit import Chem, rdBase
        from rdkit.Chem import Descriptors, rdMolDescriptors
    except ImportError:
        return _failure(report, "strict_parse", "RDKit molecular processing is unavailable.", unavailable=True)
    report["rdkit_version"] = rdBase.rdkitVersion
    params = Chem.SmilesParserParams()
    params.parseName, params.allowCXSMILES, params.sanitize, params.removeHs = False, False, False, False
    try:
        mol = Chem.MolFromSmiles(text, params)
    except Exception:
        mol = None
    if mol is None or mol.GetNumAtoms() == 0:
        return _failure(report, "strict_parse", "SMILES parsing failed; no molecular graph was accepted.")
    _check(report, "strict_parse", "passed", "Parsed with name and CX extensions disabled; explicit hydrogen atoms retained.")
    try:
        flag = Chem.SanitizeMol(mol, catchErrors=True)
        if int(flag):
            return _failure(report, "sanitization", f"RDKit sanitization failed ({flag}); no graph was accepted.")
    except Exception:
        return _failure(report, "sanitization", "RDKit valence/aromaticity sanitization could not complete.")
    _check(report, "sanitization", "passed", "RDKit valence/aromaticity sanitization completed; this is not identity verification.")
    if any(atom.GetAtomicNum() == 0 or atom.HasQuery() for atom in mol.GetAtoms()):
        return _failure(report, "defined_atoms", "Undefined/dummy or query atoms are unsupported; specify the actual atoms.")
    _check(report, "defined_atoms", "passed", "All atoms have defined elements; no dummy or query atoms.")
    supported = {Chem.BondType.SINGLE, Chem.BondType.DOUBLE, Chem.BondType.TRIPLE, Chem.BondType.AROMATIC}
    if any(bond.GetBondType() not in supported or bond.HasQuery() for bond in mol.GetBonds()):
        return _failure(report, "supported_bonds", "This processing policy supports single, double, triple and aromatic bonds only; unsupported bond extensions were not simplified.")
    _check(report, "supported_bonds", "passed", "Bond orders retained without conversion or simplification.")
    before_tags = [atom.GetChiralTag() for atom in mol.GetAtoms()]
    before_directions = [bond.GetBondDir() for bond in mol.GetBonds()]
    try:
        Chem.SetBondStereoFromDirections(mol)
        Chem.AssignStereochemistry(mol, cleanIt=True, force=True, flagPossibleStereoCenters=True)
        lost_atom_stereo = any(before != Chem.ChiralType.CHI_UNSPECIFIED and atom.GetChiralTag() == Chem.ChiralType.CHI_UNSPECIFIED for before, atom in zip(before_tags, mol.GetAtoms()))
        lost_bond_stereo = any(before in {Chem.BondDir.ENDUPRIGHT, Chem.BondDir.ENDDOWNRIGHT} and bond.GetBondDir() == Chem.BondDir.NONE for before, bond in zip(before_directions, mol.GetBonds()))
        if lost_atom_stereo or lost_bond_stereo:
            return _failure(report, "stereo_preservation", "Specified stereochemical annotations could not be retained; unsupported or redundant stereo must be reviewed rather than silently dropped.")
        stereo = list(Chem.FindPotentialStereo(mol, cleanIt=False, flagPossible=True))
    except Exception:
        return _failure(report, "stereo_preservation", "Stereochemical processing did not complete; no configuration was inferred.")
    _check(report, "stereo_preservation", "passed", "Specified stereo annotations retained; unspecified potential stereo was not assigned.")
    try:
        canonical = Chem.MolToSmiles(mol, isomericSmiles=True)
        canonical_mol = Chem.MolFromSmiles(canonical, params)
        if canonical_mol is None or int(Chem.SanitizeMol(canonical_mol, catchErrors=True)):
            raise ValueError("Canonical reparse failed")
        Chem.SetBondStereoFromDirections(canonical_mol)
        Chem.AssignStereochemistry(canonical_mol, cleanIt=True, force=True, flagPossibleStereoCenters=True)
        roundtrip = Chem.MolToSmiles(canonical_mol, isomericSmiles=True)
        formula = rdMolDescriptors.CalcMolFormula(mol, separateIsotopes=True, abbreviateHIsotopes=False)
        canonical_formula = rdMolDescriptors.CalcMolFormula(canonical_mol, separateIsotopes=True, abbreviateHIsotopes=False)
        def atom_invariants(graph):
            return sorted((atom.GetAtomicNum(), atom.GetIsotope(), atom.GetFormalCharge(), atom.GetAtomMapNum(), atom.GetTotalNumHs(), atom.GetNumRadicalElectrons()) for atom in graph.GetAtoms())
        if canonical != roundtrip or mol.GetNumAtoms() != canonical_mol.GetNumAtoms() or mol.GetNumBonds() != canonical_mol.GetNumBonds() or formula != canonical_formula or atom_invariants(mol) != atom_invariants(canonical_mol):
            raise ValueError("Graph invariants changed")
    except Exception:
        report["canonical_roundtrip"]["status"] = "failed"
        return _failure(report, "canonical_roundtrip", "Canonical isomeric SMILES roundtrip did not preserve the supported graph.")
    report["canonical_roundtrip"] = {"status": "passed", "canonical_smiles": canonical, "roundtrip_smiles": roundtrip}
    _check(report, "canonical_roundtrip", "passed", "Canonical isomeric SMILES and graph invariants retained on reparse; fingerprints are RDKit-version-dependent processing identifiers.")
    fragments = Chem.GetMolFrags(canonical_mol)
    report["fragments"] = [{
        "canonical_smiles": Chem.MolFragmentToSmiles(canonical_mol, atomsToUse=list(indices), isomericSmiles=True),
        "formula": rdMolDescriptors.CalcMolFormula(fragment, separateIsotopes=True, abbreviateHIsotopes=False),
        "formal_charge": Chem.GetFormalCharge(fragment), "atom_count": len(indices), "atom_indices": list(indices),
    } for indices, fragment in zip(fragments, Chem.GetMolFrags(canonical_mol, asMols=True))]
    report["summary"] = {
        "atom_count": canonical_mol.GetNumAtoms(), "bond_count": canonical_mol.GetNumBonds(),
        "formula": canonical_formula, "molecular_weight": Descriptors.MolWt(canonical_mol),
        "formal_charge": Chem.GetFormalCharge(canonical_mol),
        "charged_atom_count": sum(atom.GetFormalCharge() != 0 for atom in canonical_mol.GetAtoms()),
        "fragment_count": len(fragments),
        "isotope_atom_count": sum(atom.GetIsotope() != 0 for atom in canonical_mol.GetAtoms()),
        "defined_stereo_count": sum(info.specified == Chem.StereoSpecified.Specified for info in stereo),
        "unspecified_stereo_count": sum(info.specified != Chem.StereoSpecified.Specified for info in stereo),
    }
    if len(fragments) > 1:
        report["warnings"].append("Multiple disconnected fragments are preserved; no salt stripping or parent-fragment selection was performed.")
    if report["summary"]["unspecified_stereo_count"]:
        report["warnings"].append("Potential stereochemical elements remain unspecified; no configuration was inferred.")
    if report["summary"]["isotope_atom_count"]:
        report["warnings"].append("Isotope labels are retained in the graph and formula; isotope identity is not independently verified.")
    if any(atom.GetAtomMapNum() for atom in canonical_mol.GetAtoms()):
        report["warnings"].append("Atom-map labels are preserved; canonical atom order can differ from the input order.")
    if any(atom.GetNumRadicalElectrons() for atom in canonical_mol.GetAtoms()):
        report["warnings"].append("Radical electrons are present in the supplied graph; technical parsing does not establish chemical stability.")
    report.update(status="passed", canonical_smiles=canonical, graph_fingerprint=hashlib.sha256(canonical.encode()).hexdigest())
    return canonical_mol, report


def audit_structure(smiles: Any) -> dict[str, Any]:
    return canonical_molecule_from_smiles(smiles)[1]


def _atom_matches(value, atom_count):
    if not isinstance(value, list):
        raise ValueError("Recorded atom matches are unavailable or malformed.")
    matches = []
    for match in value:
        if not isinstance(match, list) or not match or any(isinstance(index, bool) or not isinstance(index, Integral) or not 0 <= index < atom_count for index in match):
            raise ValueError("Recorded atom indices are unavailable or outside the canonical graph.")
        if len(set(match)) != len(match):
            raise ValueError("A match repeats an atom index.")
        matches.append(tuple(int(index) for index in match))
    if len(set(matches)) != len(matches):
        raise ValueError("Duplicate recorded atom matches are not a consistent snapshot.")
    return sorted(matches)


def audit_rule_atoms(result: Any) -> dict[str, Any]:
    """Re-execute only stored SMARTS as a same-method graph consistency check."""
    report = {"schema": RULE_ATOM_AUDIT_SCHEMA, "audit_version": AUDIT_VERSION,
              "scope": "Stored-rule atom/index consistency using the same RDKit method; not a second independent model or biological validation.",
              "status": "unavailable", "canonical_smiles": None, "graph_fingerprint": None,
              "rdkit_version": None,
              "trusted_highlight_atoms": None,
              "rule_count": None, "checked_rule_count": 0, "checks": [], "rules": [],
              "limitations": ["Consistency with a recorded SMARTS snapshot does not establish rule coverage, identity, mutagenicity or scientific validity."]}
    def stop(detail, status="failed"):
        report["status"] = status
        _check(report, "snapshot_binding", status if status != "unavailable" else "not_performed", detail)
        return report
    if not isinstance(result, Mapping) or not isinstance(result.get("screening_inventory"), Mapping):
        return stop("A stored execution snapshot is required; current rules were not inferred.", "unavailable")
    if not _text(result.get("status")) or result["status"] not in {"review", "alert", "error"}:
        return stop("Assessment status is missing or malformed.")
    if result["status"] == "error":
        return stop("The assessment did not complete; no atom overlay is trusted.", "unavailable")
    inventory = result["screening_inventory"]
    if not _text(inventory.get("schema")) or inventory["schema"] != "structural-rule-execution.v1":
        return stop("Stored execution schema is unsupported.", "unavailable")
    if not _text(inventory.get("execution_status")) or inventory["execution_status"] not in {"completed", "partial", "unavailable"}:
        return stop("Stored aggregate execution status is malformed.")
    stored_structure = result.get("structure_audit")
    if not isinstance(stored_structure, Mapping) or not _text(stored_structure.get("status")) or stored_structure["status"] != "passed" or not _text(stored_structure.get("parser_policy_version")) or stored_structure["parser_policy_version"] != PARSER_POLICY_VERSION:
        return stop("A current successful technical structure-processing snapshot is unavailable.", "unavailable")
    raw_input = stored_structure.get("input_smiles")
    encoded_input = _utf8_bytes(raw_input)
    if encoded_input is None or not _text(stored_structure.get("input_sha256")) or hashlib.sha256(encoded_input).hexdigest() != stored_structure["input_sha256"]:
        return stop("Stored raw SMILES and input SHA-256 are missing or inconsistent.")
    mol, structure = canonical_molecule_from_smiles(raw_input)
    report["rdkit_version"] = structure["rdkit_version"]
    if mol is None:
        return stop("The exact stored raw input did not pass the current supported parsing policy; canonical text alone cannot establish preservation.")
    report.update(canonical_smiles=structure["canonical_smiles"], graph_fingerprint=structure["graph_fingerprint"])
    if not _text(stored_structure.get("canonical_smiles")) or not _text(stored_structure.get("graph_fingerprint")) or stored_structure["canonical_smiles"] != structure["canonical_smiles"] or stored_structure["graph_fingerprint"] != structure["graph_fingerprint"]:
        return stop("Stored technical structure metadata and current canonical graph do not match.")
    if not _text(inventory.get("canonical_smiles")) or not _text(result.get("canonical_smiles")) or inventory["canonical_smiles"] != structure["canonical_smiles"] or result["canonical_smiles"] != structure["canonical_smiles"]:
        return stop("Stored execution and submitted canonical graph do not match.")
    rows = inventory.get("rules")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, Mapping) for row in rows):
        return stop("Stored rule inventory is missing or malformed.", "unavailable")
    ids = [row.get("rule_id") for row in rows]
    names = [row.get("rule_name") for row in rows]
    if any(not _text(name) or not name for name in names) or any(not _text(identifier) for identifier in ids) or len(set(ids)) != len(ids) or len(set(names)) != len(names):
        return stop("Stored rule identifiers/names are missing, duplicated or malformed.")
    if not isinstance(inventory.get("rule_count"), int) or isinstance(inventory.get("rule_count"), bool) or inventory["rule_count"] != len(rows):
        return stop("Stored rule count does not match its inventory.")
    if any(not _text(row.get("smarts")) or not row["smarts"] for row in rows):
        return stop("Stored SMARTS are missing or malformed.")
    identity = json.dumps([[row.get("rule_name"), row.get("smarts")] for row in rows], ensure_ascii=False, separators=(",", ":"))
    if not _text(inventory.get("ruleset_fingerprint")) or hashlib.sha256(identity.encode()).hexdigest() != inventory["ruleset_fingerprint"] or not _text(inventory.get("ruleset_version")) or not inventory["ruleset_version"]:
        return stop("Stored rule snapshot fingerprint/version is missing or inconsistent.")
    from rdkit import Chem
    report["rule_count"] = len(rows)
    _check(report, "snapshot_binding", "passed", "Recorded graph and rule-content fingerprint are consistent.")
    expected_alerts = {}
    failed, unavailable = False, False
    for row in rows:
        count = row.get("match_count")
        checked = {"rule_id": row["rule_id"], "rule_name": row["rule_name"], "status": "unavailable",
                   "recorded_match_count": count if type(count) is int and count >= 0 else None,
                   "recomputed_match_count": None, "errors": []}
        report["rules"].append(checked)
        identity = json.dumps([row["rule_name"], row.get("smarts")], ensure_ascii=False, separators=(",", ":"))
        if row["rule_id"] != "rule-" + hashlib.sha256(identity.encode()).hexdigest()[:16]:
            checked.update(status="failed", errors=["Rule content identifier is inconsistent."])
            failed = True
            continue
        execution = row.get("execution_status")
        if not _text(execution):
            checked.update(status="failed", errors=["Rule execution status is malformed."])
            failed = True
            continue
        if execution != "completed":
            if execution not in {"failed", "not_performed"} or row.get("match_count") is not None or row.get("matched_atoms") is not None:
                checked.update(status="failed", errors=["Incomplete rule execution metadata is inconsistent."])
                failed = True
                continue
            checked["errors"] = ["Recorded rule execution was incomplete; no zero-match conclusion is available."]
            unavailable = True
            continue
        try:
            if not isinstance(row.get("match_count"), int) or isinstance(row["match_count"], bool) or row["match_count"] < 0:
                raise ValueError("Recorded match count is malformed.")
            recorded = _atom_matches(row.get("matched_atoms"), mol.GetNumAtoms())
            if len(recorded) != row["match_count"]:
                raise ValueError("Recorded match count and atom matches differ.")
            pattern = Chem.MolFromSmarts(row.get("smarts"))
            if pattern is None:
                raise ValueError("Stored SMARTS cannot be compiled.")
            recomputed = sorted(tuple(match) for match in mol.GetSubstructMatches(pattern))
            checked["recomputed_match_count"] = len(recomputed)
            report["checked_rule_count"] += 1
            if recorded != recomputed:
                raise ValueError("Stored atom matches differ from the same-method canonical-graph re-execution.")
            checked["status"] = "passed"
            if recorded:
                expected_alerts[row["rule_name"]] = recorded
        except Exception as exc:
            checked.update(status="failed", errors=[str(exc)])
            failed = True
    alerts = result.get("expert_alerts")
    try:
        if not isinstance(alerts, list):
            raise ValueError("Expert-rule alert list is unavailable.")
        actual = {}
        for alert in alerts:
            if not isinstance(alert, Mapping) or not _text(alert.get("alert")) or alert.get("alert") in actual or not _text(alert.get("method")) or alert["method"] != "Rule-based structural alert screening":
                raise ValueError("Expert-rule alert metadata is duplicated or inconsistent.")
            actual[alert.get("alert")] = _atom_matches(alert.get("matched_atoms"), mol.GetNumAtoms())
        if not unavailable and actual != expected_alerts:
            raise ValueError("Expert-rule alerts do not agree with recorded/recomputed rule matches.")
        _check(report, "expert_alert_coherence", "not_performed" if unavailable else "passed", "Incomplete execution limits coherence checking." if unavailable else "Expert-rule alerts agree with stored atom matches.")
    except Exception as exc:
        _check(report, "expert_alert_coherence", "failed", str(exc))
        failed = True
    completed = sum(_text(row.get("execution_status")) and row["execution_status"] == "completed" for row in rows)
    if type(inventory.get("executed_rule_count")) is not int or inventory.get("executed_rule_count") != completed or inventory.get("execution_status") != ("completed" if completed == len(rows) else "partial" if completed else "unavailable"):
        return stop("Recorded aggregate execution status/count is inconsistent.")
    report["status"] = "failed" if failed else "partial" if unavailable and report["checked_rule_count"] else "unavailable" if unavailable else "passed"
    if report["status"] == "passed":
        report["trusted_highlight_atoms"] = sorted({atom for matches in expected_alerts.values() for match in matches for atom in match})
    return report
