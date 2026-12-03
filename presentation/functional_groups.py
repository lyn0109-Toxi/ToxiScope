"""Select recorded descriptive SMARTS groups without treating them as alerts."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

import pandas as pd
import streamlit as st


_SCHEMA = "descriptive-functional-groups.v1"
_ALL = "__all_matched_functional_groups__"
_EMPTY = {"selected_ids": [], "highlight_atoms": [], "selection_label": "확인 불가"}
_STATE_LABELS = {"completed": "실행 완료", "failed": "처리 오류", "not_performed": "미실행"}


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _utf8_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _nonempty(value: Any) -> bool:
    return _utf8_text(value) and bool(value.strip())


def _count(value: Any) -> bool:
    return type(value) is int and value >= 0


def _fingerprint(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _validate(report: Any):
    """Check recorded metadata, graph/index binding and stored query widths.

    This does not match the functional groups again or infer definitions from
    the current backend. Missing/error records never become zero-match records.
    """
    if not isinstance(report, Mapping) or _text(report.get("schema")) != _SCHEMA:
        return None, "지원되는 작용기 기록이 없습니다."
    status = _text(report.get("status"))
    if status not in {"completed", "partial", "unavailable", "error"}:
        return None, "작용기 처리 상태를 확인할 수 없습니다."
    groups = report.get("groups")
    total, executed = report.get("group_definition_count"), report.get("executed_group_count")
    if (not isinstance(groups, list) or not _count(total) or not _count(executed)
            or len(groups) != total or executed > total or not _nonempty(report.get("definition_version"))
            or not _nonempty(report.get("scope"))):
        return None, "정의 목록과 실행 개수의 기록이 일치하지 않습니다."
    limits, provenance = report.get("limits"), report.get("provenance")
    if (not isinstance(limits, list) or any(not _utf8_text(value) for value in limits)
            or not isinstance(provenance, Mapping)
            or any(not _nonempty(provenance.get(field)) for field in
                   ("definition_basis", "engine_documentation_url", "index_basis", "matching_policy"))):
        return None, "정의 범위와 원자 인덱스 기준의 기록을 확인해야 합니다."
    canonical, atom_count = report.get("canonical_smiles"), report.get("atom_count")
    molecule = None
    if status in {"completed", "partial"}:
        if (not _nonempty(canonical) or not _count(atom_count) or atom_count == 0
                or not _fingerprint(report.get("graph_fingerprint")) or not _fingerprint(report.get("input_sha256"))
                or not _nonempty(report.get("rdkit_version")) or not _nonempty(report.get("parser_policy_version"))):
            return None, "원자 강조에 필요한 구조 연결 기록이 없습니다."
        try:
            if hashlib.sha256(canonical.encode()).hexdigest() != report["graph_fingerprint"]:
                return None, "정규 구조와 기록된 해시가 일치하지 않습니다."
            from core.structure import canonical_molecule_from_smiles
            molecule, audit = canonical_molecule_from_smiles(canonical)
            if (molecule is None or audit.get("canonical_smiles") != canonical
                    or molecule.GetNumAtoms() != atom_count):
                return None, "기록된 정규 구조와 원자 수의 연결이 확인되지 않습니다."
        except Exception:
            return None, "원자 인덱스를 확인할 구조 처리 기능이 없습니다."
    elif executed:
        return None, "미완료 상태에 완료된 실행 개수가 기록되어 있습니다."
    identities, identifiers, completed = [], set(), 0
    for group in groups:
        if not isinstance(group, Mapping):
            return None, "작용기 정의 행의 형식을 확인해야 합니다."
        if any(not _nonempty(group.get(field)) for field in ("id", "label", "smarts", "description")):
            return None, "작용기 정의나 설명이 누락되어 있습니다."
        identifier = group["id"]
        if identifier == _ALL or identifier in identifiers:
            return None, "작용기 정의 식별자가 중복되거나 지원되지 않습니다."
        identifiers.add(identifier)
        identities.append([identifier, group["label"], group["smarts"], group["description"]])
        execution = _text(group.get("status"))
        matches, atoms, error = group.get("match_count"), group.get("matched_atoms"), group.get("error")
        if error is not None and not _utf8_text(error):
            return None, "작용기 처리 오류 기록의 형식이 올바르지 않습니다."
        if execution == "completed":
            if (status not in {"completed", "partial"} or error or not _count(matches)
                    or not isinstance(atoms, list) or len(atoms) != matches):
                return None, "완료된 작용기의 일치 개수와 원자 기록이 일치하지 않습니다."
            try:
                from rdkit import Chem
                query = Chem.MolFromSmarts(group["smarts"])
            except Exception:
                query = None
            if query is None or query.GetNumAtoms() == 0:
                return None, "완료된 작용기의 SMARTS 형식을 확인할 수 없습니다."
            unique = set()
            for match in atoms:
                if (not isinstance(match, list) or len(match) != query.GetNumAtoms()
                        or any(not _count(index) or index >= atom_count for index in match)
                        or len(set(match)) != len(match)):
                    return None, "강조 원자 인덱스가 구조 범위와 일치하지 않습니다."
                unique.add(tuple(sorted(match)))
            if len(unique) != matches:
                return None, "동일한 원자 일치가 중복 기록되어 있습니다."
            completed += 1
        elif execution in {"failed", "not_performed"}:
            if matches is not None or atoms is not None or (execution == "failed" and not _nonempty(error)):
                return None, "미완료 작용기의 일치 개수는 미확인 상태여야 합니다."
        else:
            return None, "작용기별 실행 상태를 확인할 수 없습니다."
    expected = "completed" if completed and completed == total else "partial" if completed else None
    if executed != completed or (expected and status != expected) or (not expected and status in {"completed", "partial"}):
        return None, "전체 실행 상태와 정의별 실행 기록이 일치하지 않습니다."
    try:
        digest = hashlib.sha256(json.dumps(identities, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    except (TypeError, ValueError, UnicodeError):
        return None, "정의 내용의 기록을 읽을 수 없습니다."
    if not _fingerprint(report.get("definition_fingerprint")) or digest != report["definition_fingerprint"]:
        return None, "저장된 정의 내용과 정의 해시가 일치하지 않습니다."
    return {"report": report, "groups": groups, "status": status,
            "matched": [group for group in groups if group["status"] == "completed" and group["match_count"] > 0]}, None


def _show_json(value: Any):
    try:
        payload = json.dumps(value, ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError, OverflowError):
        st.caption("JSON 형식으로 읽을 수 없는 기록입니다.")
        return
    st.json(payload, expanded=False)


def _render_definitions(report: Any, groups=None):
    with st.expander("작용기 정의·처리 기록", expanded=False, icon=":material/code:"):
        st.caption("제공된 SMARTS 정의의 구조 설명용 일치 · 정의 간 중복 가능 · 독성·약리·안전의 판단 아님")
        if not isinstance(report, Mapping):
            st.caption("작용기 기록 미확인")
            return
        if groups is not None:
            st.caption(f'정의 버전: {report["definition_version"]} · 실행 {report["executed_group_count"]}/{report["group_definition_count"]}개 정의')
            rows = [{"작용기": group["label"], "처리 상태": _STATE_LABELS[group["status"]],
                     "일치 수": group["match_count"] if group["status"] == "completed" else pd.NA,
                     "설명": group["description"], "SMARTS": group["smarts"], "id": group["id"]}
                    for group in groups]
            frame = pd.DataFrame(rows, columns=["작용기", "처리 상태", "일치 수", "설명", "SMARTS", "id"])
            frame["일치 수"] = pd.array(frame["일치 수"], dtype="Int64")
            st.dataframe(frame, hide_index=True, width="stretch",
                         alt="기록된 전체 작용기 SMARTS 정의, 처리 상태와 실제 일치 수")
            for limitation in report["limits"]:
                st.caption(limitation)
            _show_json({field: report.get(field) for field in
                ("schema", "scope", "definition_version", "definition_fingerprint", "rdkit_version", "parser_policy_version",
                 "canonical_smiles", "graph_fingerprint", "input_sha256", "atom_count", "provenance")})
        else:
            st.caption("형식·연결이 확인되지 않은 기록은 원자 강조나 일치 수로 해석하지 않습니다.")
        with st.expander("원본 작용기 기록", expanded=False):
            _show_json(dict(report))


def render_functional_group_selector(report: Any, *, key: str = "functional_group_selection") -> dict[str, Any]:
    """Select actual recorded matches and return canonical-order atom indices."""
    parsed, reason = _validate(report)
    st.caption("구조 설명용 작용기 · 독성 규칙 신호와 별개")
    if parsed is None:
        st.info("작용기 기록 미확인 · 원자 강조를 표시하지 않습니다.")
        st.caption(reason)
        _render_definitions(report)
        return {field: list(value) if isinstance(value, list) else value for field, value in _EMPTY.items()}
    groups, matched, status = parsed["groups"], parsed["matched"], parsed["status"]
    if status in {"unavailable", "error"}:
        st.info("작용기 처리가 완료되지 않았습니다. 일치 없음으로 해석하지 않습니다.")
        _render_definitions(report, groups)
        return {field: list(value) if isinstance(value, list) else value for field, value in _EMPTY.items()}
    if status == "partial":
        st.caption("일부 정의의 처리 미완료 · 실행 완료된 정의의 일치만 선택할 수 있습니다.")
    if not matched:
        st.info("현재 실행된 SMARTS 정의에서 일치가 기록되지 않았습니다. 모든 작용기의 부재를 뜻하지 않습니다.")
        _render_definitions(report, groups)
        return {"selected_ids": [], "highlight_atoms": [],
                "selection_label": "일치 없음" if status == "completed" else "확인된 일치 없음"}
    options = [_ALL] + [group["id"] for group in matched]
    by_id = {group["id"]: group for group in matched}
    if key in st.session_state and (not isinstance(st.session_state[key], str) or st.session_state[key] not in options):
        del st.session_state[key]
    selected = st.selectbox("작용기 선택", options,
        format_func=lambda identifier: "전체 일치 작용기" if identifier == _ALL else f'{by_id[identifier]["label"]} · {by_id[identifier]["match_count"]}회 일치',
        key=key, help="현재 기록에서 일치한 SMARTS 정의만 표시합니다. 전체 선택에는 서로 겹치는 원자가 포함될 수 있습니다.")
    selected_groups = matched if selected == _ALL else [by_id[selected]]
    with st.container(horizontal=True, wrap=True, gap="small"):
        for group in selected_groups:
            st.badge(f'{group["label"]} · {group["match_count"]}', icon=":material/hub:", color="gray", help=group["description"])
    st.caption("정의 간 일치가 겹칠 수 있으며 독립된 작용기 수나 위험 점수가 아닙니다.")
    _render_definitions(report, groups)
    atoms = sorted({index for group in selected_groups for match in group["matched_atoms"] for index in match})
    return {"selected_ids": [group["id"] for group in selected_groups], "highlight_atoms": atoms,
            "selection_label": "전체 일치 작용기" if selected == _ALL else selected_groups[0]["label"]}
