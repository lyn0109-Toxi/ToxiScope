"""Select recorded descriptive SMARTS groups without treating them as alerts."""
from __future__ import annotations

from presentation.i18n import selectbox as localized_selectbox
import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

import pandas as pd
import streamlit as st

from .i18n import t
from .structure_translations import display_text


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
        return None, t('지원되는 작용기 기록이 없습니다.', 'No supported functional-group record is available.')
    status = _text(report.get("status"))
    if status not in {"completed", "partial", "unavailable", "error"}:
        return None, t('작용기 처리 상태를 확인할 수 없습니다.', 'The functional-group processing status is unknown.')
    groups = report.get("groups")
    total, executed = report.get("group_definition_count"), report.get("executed_group_count")
    if (not isinstance(groups, list) or not _count(total) or not _count(executed)
            or len(groups) != total or executed > total or not _nonempty(report.get("definition_version"))
            or not _nonempty(report.get("scope"))):
        return None, t('정의 목록과 실행 개수의 기록이 일치하지 않습니다.', 'The definition inventory and recorded execution count do not match.')
    limits, provenance = report.get("limits"), report.get("provenance")
    if (not isinstance(limits, list) or any(not _utf8_text(value) for value in limits)
            or not isinstance(provenance, Mapping)
            or any(not _nonempty(provenance.get(field)) for field in
                   ("definition_basis", "engine_documentation_url", "index_basis", "matching_policy"))):
        return None, t('정의 범위와 원자 인덱스 기준의 기록을 확인해야 합니다.', 'Check the recorded definition scope and atom-index basis.')
    canonical, atom_count = report.get("canonical_smiles"), report.get("atom_count")
    molecule = None
    if status in {"completed", "partial"}:
        if (not _nonempty(canonical) or not _count(atom_count) or atom_count == 0
                or not _fingerprint(report.get("graph_fingerprint")) or not _fingerprint(report.get("input_sha256"))
                or not _nonempty(report.get("rdkit_version")) or not _nonempty(report.get("parser_policy_version"))):
            return None, t('원자 강조에 필요한 구조 연결 기록이 없습니다.', 'Structure-binding metadata required for atom highlighting is missing.')
        try:
            if hashlib.sha256(canonical.encode()).hexdigest() != report["graph_fingerprint"]:
                return None, t('정규 구조와 기록된 해시가 일치하지 않습니다.', 'The canonical structure does not match the recorded hash.')
            from core.structure import canonical_molecule_from_smiles
            molecule, audit = canonical_molecule_from_smiles(canonical)
            if (molecule is None or audit.get("canonical_smiles") != canonical
                    or molecule.GetNumAtoms() != atom_count):
                return None, t('기록된 정규 구조와 원자 수의 연결이 확인되지 않습니다.', 'The recorded canonical structure and atom count are not consistently linked.')
        except Exception:
            return None, t('원자 인덱스를 확인할 구조 처리 기능이 없습니다.', 'Structure processing needed to check atom indices is unavailable.')
    elif executed:
        return None, t('미완료 상태에 완료된 실행 개수가 기록되어 있습니다.', 'An incomplete status contains completed-execution counts.')
    identities, identifiers, completed = [], set(), 0
    for group in groups:
        if not isinstance(group, Mapping):
            return None, t('작용기 정의 행의 형식을 확인해야 합니다.', 'Check the format of the functional-group definition row.')
        if any(not _nonempty(group.get(field)) for field in ("id", "label", "smarts", "description")):
            return None, t('작용기 정의나 설명이 누락되어 있습니다.', 'A functional-group definition or description is missing.')
        identifier = group["id"]
        if identifier == _ALL or identifier in identifiers:
            return None, t('작용기 정의 식별자가 중복되거나 지원되지 않습니다.', 'Functional-group identifiers are duplicated or unsupported.')
        identifiers.add(identifier)
        identities.append([identifier, group["label"], group["smarts"], group["description"]])
        execution = _text(group.get("status"))
        matches, atoms, error = group.get("match_count"), group.get("matched_atoms"), group.get("error")
        if error is not None and not _utf8_text(error):
            return None, t('작용기 처리 오류 기록의 형식이 올바르지 않습니다.', 'The functional-group error record has an invalid format.')
        if execution == "completed":
            if (status not in {"completed", "partial"} or error or not _count(matches)
                    or not isinstance(atoms, list) or len(atoms) != matches):
                return None, t('완료된 작용기의 일치 개수와 원자 기록이 일치하지 않습니다.', 'A completed group has inconsistent match-count and atom records.')
            try:
                from rdkit import Chem
                query = Chem.MolFromSmarts(group["smarts"])
            except Exception:
                query = None
            if query is None or query.GetNumAtoms() == 0:
                return None, t('완료된 작용기의 SMARTS 형식을 확인할 수 없습니다.', 'The SMARTS of a completed group cannot be verified.')
            unique = set()
            for match in atoms:
                if (not isinstance(match, list) or len(match) != query.GetNumAtoms()
                        or any(not _count(index) or index >= atom_count for index in match)
                        or len(set(match)) != len(match)):
                    return None, t('강조 원자 인덱스가 구조 범위와 일치하지 않습니다.', 'Highlighted atom indices are outside the recorded structure scope.')
                unique.add(tuple(sorted(match)))
            if len(unique) != matches:
                return None, t('동일한 원자 일치가 중복 기록되어 있습니다.', 'The same atom match was recorded more than once.')
            completed += 1
        elif execution in {"failed", "not_performed"}:
            if matches is not None or atoms is not None or (execution == "failed" and not _nonempty(error)):
                return None, t('미완료 작용기의 일치 개수는 미확인 상태여야 합니다.', 'Match counts for incomplete groups must remain unknown.')
        else:
            return None, t('작용기별 실행 상태를 확인할 수 없습니다.', 'A per-group execution status is unknown.')
    expected = "completed" if completed and completed == total else "partial" if completed else None
    if executed != completed or (expected and status != expected) or (not expected and status in {"completed", "partial"}):
        return None, t('전체 실행 상태와 정의별 실행 기록이 일치하지 않습니다.', 'The aggregate execution status and per-definition records do not match.')
    try:
        digest = hashlib.sha256(json.dumps(identities, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    except (TypeError, ValueError, UnicodeError):
        return None, t('정의 내용의 기록을 읽을 수 없습니다.', 'The recorded definition content cannot be read.')
    if not _fingerprint(report.get("definition_fingerprint")) or digest != report["definition_fingerprint"]:
        return None, t('저장된 정의 내용과 정의 해시가 일치하지 않습니다.', 'The stored definitions do not match their fingerprint.')
    return {"report": report, "groups": groups, "status": status,
            "matched": [group for group in groups if group["status"] == "completed" and group["match_count"] > 0]}, None


def _show_json(value: Any):
    try:
        payload = json.dumps(value, ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError, OverflowError):
        st.caption(t('JSON 형식으로 읽을 수 없는 기록입니다.', 'This record cannot be read as JSON.'))
        return
    st.json(payload, expanded=False)


def _render_definitions(report: Any, groups=None):
    with st.expander(t('작용기 정의·처리 기록', 'Functional-group definitions and processing record'), expanded=False, icon=":material/code:"):
        st.caption(t('제공된 SMARTS 정의의 구조 설명용 일치 · 정의 간 중복 가능 · 독성·약리·안전의 판단 아님', 'Descriptive matches to supplied SMARTS definitions; overlap is possible; no toxicity, pharmacology or safety conclusion'))
        if not isinstance(report, Mapping):
            st.caption(t('작용기 기록 미확인', 'Functional-group record unavailable'))
            return
        if groups is not None:
            st.caption(t("정의 버전: {version} · 실행 {executed}/{total}개 정의",
                         "Definition version: {version} · {executed}/{total} definitions executed",
                         version=report["definition_version"], executed=report["executed_group_count"], total=report["group_definition_count"]))
            rows = [{t('작용기', 'Functional group'): display_text(group["label"]), t('처리 상태', 'Processing status'): display_text(_STATE_LABELS[group["status"]]),
                     t('일치 수', 'Match count'): group["match_count"] if group["status"] == "completed" else pd.NA,
                     t('설명', 'Description'): display_text(group["description"]), "SMARTS": group["smarts"], "id": group["id"]}
                    for group in groups]
            frame = pd.DataFrame(rows, columns=[t('작용기', 'Functional group'), t('처리 상태', 'Processing status'), t('일치 수', 'Match count'), t('설명', 'Description'), "SMARTS", "id"])
            frame[t('일치 수', 'Match count')] = pd.array(frame[t('일치 수', 'Match count')], dtype="Int64")
            st.dataframe(frame, hide_index=True, width="stretch",
                         alt=t('기록된 전체 작용기 SMARTS 정의, 처리 상태와 실제 일치 수', 'All recorded functional-group SMARTS definitions, processing statuses and actual match counts'))
            for limitation in report["limits"]:
                st.caption(display_text(limitation))
            _show_json({field: report.get(field) for field in
                ("schema", "scope", "definition_version", "definition_fingerprint", "rdkit_version", "parser_policy_version",
                 "canonical_smiles", "graph_fingerprint", "input_sha256", "atom_count", "provenance")})
        else:
            st.caption(t('형식·연결이 확인되지 않은 기록은 원자 강조나 일치 수로 해석하지 않습니다.', 'Records with unconfirmed format or binding are not interpreted as atom highlights or match counts.'))
        with st.expander(t('원본 작용기 기록', 'Original functional-group record'), expanded=False):
            _show_json(dict(report))


def render_functional_group_selector(report: Any, *, key: str = "functional_group_selection") -> dict[str, Any]:
    """Select actual recorded matches and return canonical-order atom indices."""
    parsed, reason = _validate(report)
    st.caption(t('구조 설명용 작용기 · 독성 규칙 신호와 별개', 'Descriptive functional groups · separate from toxicity-rule signals'))
    if parsed is None:
        st.info(t('작용기 기록 미확인 · 원자 강조를 표시하지 않습니다.', 'Functional-group record unavailable · atom highlighting is withheld.'))
        st.caption(reason)
        _render_definitions(report)
        return {field: list(value) if isinstance(value, list) else value for field, value in _EMPTY.items()}
    groups, matched, status = parsed["groups"], parsed["matched"], parsed["status"]
    if status in {"unavailable", "error"}:
        st.info(t('작용기 처리가 완료되지 않았습니다. 일치 없음으로 해석하지 않습니다.', 'Functional-group processing is incomplete. This does not mean no matches.'))
        _render_definitions(report, groups)
        return {field: list(value) if isinstance(value, list) else value for field, value in _EMPTY.items()}
    if status == "partial":
        st.caption(t('일부 정의의 처리 미완료 · 실행 완료된 정의의 일치만 선택할 수 있습니다.', 'Some definitions did not complete; only matches from completed definitions can be selected.'))
    if not matched:
        st.info(t('현재 실행된 SMARTS 정의에서 일치가 기록되지 않았습니다. 모든 작용기의 부재를 뜻하지 않습니다.', 'No matches were recorded for the executed SMARTS definitions. This does not establish the absence of all functional groups.'))
        _render_definitions(report, groups)
        return {"selected_ids": [], "highlight_atoms": [],
                "selection_label": "일치 없음" if status == "completed" else "확인된 일치 없음"}
    options = [_ALL] + [group["id"] for group in matched]
    by_id = {group["id"]: group for group in matched}
    if key in st.session_state and (not isinstance(st.session_state[key], str) or st.session_state[key] not in options):
        del st.session_state[key]
    option_labels = {_ALL: t('전체 일치 작용기', 'All matched functional groups')}
    option_labels.update({group["id"]: t(
        "{label} · {count}회 일치", "{label} · {count} match" if group["match_count"] == 1 else "{label} · {count} matches",
        label=display_text(group["label"]), count=group["match_count"]) for group in matched})
    selected = localized_selectbox(t('작용기 선택', 'Select functional groups'), options,
        format_func=option_labels.__getitem__,
        key=key, help=t('현재 기록에서 일치한 SMARTS 정의만 표시합니다. 전체 선택에는 서로 겹치는 원자가 포함될 수 있습니다.', 'Only matched SMARTS definitions in this record are shown. Selecting all may include overlapping atoms.'))
    selected_groups = matched if selected == _ALL else [by_id[selected]]
    with st.container(horizontal=True, wrap=True, gap="small"):
        for group in selected_groups:
            st.badge(t("{label} · {count}", "{label} · {count}", label=display_text(group["label"]), count=group["match_count"]),
                     icon=":material/hub:", color="gray", help=display_text(group["description"]))
    st.caption(t('정의 간 일치가 겹칠 수 있으며 독립된 작용기 수나 위험 점수가 아닙니다.', 'Matches may overlap across definitions; they are not independent group counts or risk scores.'))
    _render_definitions(report, groups)
    atoms = sorted({index for group in selected_groups for match in group["matched_atoms"] for index in match})
    return {"selected_ids": [group["id"] for group in selected_groups], "highlight_atoms": atoms,
            "selection_label": "전체 일치 작용기" if selected == _ALL else selected_groups[0]["label"]}
