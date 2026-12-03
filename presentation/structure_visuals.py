"""Compact views of technical structure-processing records, not validation."""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from typing import Any

import pandas as pd
import streamlit as st


_STRUCTURE_SCHEMA = "molecular-structure-audit.v1"
_RULE_SCHEMA = "rule-atom-consistency.v1"
_STATUS_LABELS = {
    "passed": "기술 항목 통과",
    "failed": "기술 점검 실패",
    "partial": "일부 항목만 점검",
    "not_performed": "미수행",
    "unavailable": "점검 불가",
}
_CHECK_LABELS = {
    "input_format": "입력 형식",
    "strict_parse": "엄격 파싱",
    "sanitization": "원자가·방향족성 처리",
    "defined_atoms": "정의된 원소",
    "supported_bonds": "지원 결합 형식",
    "stereo_preservation": "입체 정보 보존",
    "canonical_roundtrip": "정규 SMILES 왕복",
}
_SUMMARY_LABELS = (
    ("atom_count", "원자 수"),
    ("bond_count", "결합 수"),
    ("formula", "분자식"),
    ("molecular_weight", "분자량 기록값"),
    ("formal_charge", "형식 전하 합"),
    ("charged_atom_count", "전하 표기 원자 수"),
    ("fragment_count", "연결 성분 수"),
    ("isotope_atom_count", "동위원소 표기 원자 수"),
    ("defined_stereo_count", "정의된 입체 요소 수"),
    ("unspecified_stereo_count", "미지정 입체 요소 수"),
)


def _mapping(value: Any) -> Mapping[str, Any] | None:
    if isinstance(value, Mapping):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    return None


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _value(value: Any) -> str:
    if isinstance(value, str):
        return value if value.strip() else "미기록"
    if type(value) is int:
        return str(value)
    if type(value) is float and math.isfinite(value):
        return f"{value:.10g}"
    return "미기록"


def _indices(value: Any) -> str:
    if isinstance(value, list) and all(type(item) is int and item >= 0 for item in value):
        return json.dumps(value)
    return "미기록"


def _checks_table(checks: Any) -> pd.DataFrame:
    rows = []
    for raw in checks if isinstance(checks, list) else []:
        check = _mapping(raw) or {}
        identifier = _text(check.get("check_id"))
        status = _text(check.get("status"))
        label = _STATUS_LABELS.get(status, "미확인") if status in {"passed", "failed", "not_performed"} else "미확인"
        rows.append({"점검 항목": _CHECK_LABELS.get(identifier, identifier or "미기록"),
                     "처리 상태": label, "상태 코드": status or "미기록",
                     "기록 내용": _value(check.get("detail"))})
    return pd.DataFrame(rows, columns=["점검 항목", "처리 상태", "상태 코드", "기록 내용"])


def _download_record(record: Mapping[str, Any], *, role: str, key_prefix: str):
    try:
        payload = json.dumps(dict(record), ensure_ascii=True, indent=2, allow_nan=False)
        encoded = payload.encode("utf-8")
    except (TypeError, ValueError, OverflowError):
        st.caption("원본 기록을 JSON으로 보존할 수 없어 다운로드를 만들지 않았습니다.")
        return
    digest = hashlib.sha256(encoded).hexdigest()[:16]
    label = "구조 처리 기록 JSON" if role == "structure" else "강조 원자 점검 JSON"
    file_name = "toxiscope-structure-audit.json" if role == "structure" else "toxiscope-rule-atom-audit.json"
    st.download_button(label, payload, file_name, "application/json",
        key=f"structure_audit_download:{key_prefix}:{role}:{digest}",
        icon=":material/download:", width="content")


def _messages(record: Mapping[str, Any]):
    for field, command in (("errors", st.error), ("warnings", st.warning)):
        values = record.get(field)
        if values is None:
            continue
        if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
            st.caption("오류·주의 기록의 형식을 확인해야 합니다.")
            continue
        for message in values:
            if message.strip():
                command(message)


def _render_rule_audit(record: Mapping[str, Any], *, key_prefix: str):
    st.markdown("**규칙 강조 원자 · 저장 기록 일관성**")
    status = _text(record.get("status"))
    known = (_text(record.get("schema")) == _RULE_SCHEMA
             and status in {"passed", "failed", "partial", "unavailable"})
    if known:
        st.caption(_STATUS_LABELS[status] + " · 제공된 기록의 같은 방법 비교이며 독립 검증이 아닙니다.")
        st.dataframe(pd.DataFrame([
            {"항목": "점검된 규칙 수", "기록값": _value(record.get("checked_rule_count"))},
            {"항목": "기록된 규칙 수", "기록값": _value(record.get("rule_count"))},
            {"항목": "정규 SMILES 해시", "기록값": _value(record.get("graph_fingerprint"))},
        ]), hide_index=True, width="stretch", alt="저장된 규칙 강조 원자의 기술 일관성 점검 메타데이터")
        checks = _checks_table(record.get("checks"))
        if not checks.empty:
            st.dataframe(checks, hide_index=True, width="stretch", alt="규칙 강조 원자 점검의 실제 처리 상태와 상세 기록")
        rules = record.get("rules")
        if isinstance(rules, list) and rules:
            rows = []
            for raw in rules:
                rule = _mapping(raw) or {}
                errors = rule.get("errors")
                rows.append({"규칙": _value(rule.get("rule_name")),
                    "점검 상태": _STATUS_LABELS.get(_text(rule.get("status")), "미확인"),
                    "불일치 기록": "; ".join(errors) if isinstance(errors, list) and all(isinstance(item, str) for item in errors) else "미기록"})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                alt="규칙별 강조 원자 기록의 일관성 상태와 불일치 내용")
        for limitation in record.get("limitations", []) if isinstance(record.get("limitations"), list) else []:
            if isinstance(limitation, str):
                st.caption(limitation)
        _messages(record)
    else:
        st.info("강조 원자 점검 기록 미확인 · 통과로 해석하지 않습니다.")
    with st.expander("강조 원자 원본 기록", expanded=False):
        st.json(dict(record), expanded=False)
    _download_record(record, role="rules", key_prefix=key_prefix)


def render_structure_audit(audit: Any, *, rule_atom_audit: Any = None, key_prefix: str = "structure"):
    """Render actual audit fields and download unchanged source JSON records.

    An unknown schema/status remains unknown. Zero-valued metadata is displayed
    only when it is actually recorded; missing fields are never replaced by zero.
    Rule-highlight consistency is optional and stays a separate technical record.
    """
    with st.expander("구조 처리 점검", expanded=False, icon=":material/code:"):
        st.caption("파싱·표현 일관성의 기술 점검 · 물질 동일성·독성·과학적 타당성의 확인 아님")
        record = _mapping(audit)
        if not record:
            st.info("구조 처리 기록 미확인 · 점검을 수행한 것으로 해석하지 않습니다.")
        else:
            status = _text(record.get("status"))
            known = (_text(record.get("schema")) == _STRUCTURE_SCHEMA
                     and status in {"passed", "failed", "unavailable"})
            scope_flags = record.get("identity_verified") is False and record.get("biological_validity_established") is False
            if known and scope_flags:
                st.markdown("**기술 처리 상태** · " + _STATUS_LABELS[status])
                summary = _mapping(record.get("summary")) or {}
                with st.container(horizontal=True, wrap=True, gap="small"):
                    st.badge("RDKit " + _value(record.get("rdkit_version")), color="gray")
                    st.badge("연결 성분 " + _value(summary.get("fragment_count")), color="gray")
                    st.badge("형식 전하 합 " + _value(summary.get("formal_charge")), color="gray")
                checks = _checks_table(record.get("checks"))
                if checks.empty:
                    st.caption("개별 처리 항목은 미기록입니다.")
                else:
                    st.dataframe(checks, hide_index=True, width="stretch",
                        alt="구조 파싱·정리·입체 정보·정규 SMILES 왕복의 실제 처리 상태")
                if summary:
                    st.dataframe(pd.DataFrame([{"항목": label, "기록값": _value(summary.get(field))}
                        for field, label in _SUMMARY_LABELS]), hide_index=True, width="stretch",
                        alt="실제 구조 처리 기록의 원자·연결 성분·전하·동위원소·입체 정보")
                canonical = _text(record.get("canonical_smiles"))
                if canonical:
                    st.caption("정규 이성질체 SMILES · 처리 표현")
                    st.code(canonical, language="text")
                fragments = record.get("fragments")
                if isinstance(fragments, list) and fragments:
                    rows = []
                    for raw in fragments:
                        fragment = _mapping(raw) or {}
                        rows.append({"조각 SMILES": _value(fragment.get("canonical_smiles")),
                                     "분자식": _value(fragment.get("formula")),
                                     "형식 전하": _value(fragment.get("formal_charge")),
                                     "원자 수": _value(fragment.get("atom_count")),
                                     "원자 인덱스": _indices(fragment.get("atom_indices"))})
                    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                        alt="입력 구조의 연결 성분별 실제 표현과 원자 인덱스")
                    st.caption("연결 성분의 구분은 제형·염형 또는 물질 동일성의 확인이 아닙니다.")
                _messages(record)
            else:
                st.info("구조 처리 기록 형식·범위 미확인 · 기술 점검 통과로 해석하지 않습니다.")
            with st.expander("버전·입력 해시·점검 범위", expanded=False):
                st.dataframe(pd.DataFrame([
                    {"항목": "기록 형식", "기록값": _value(record.get("schema"))},
                    {"항목": "점검 구현 버전", "기록값": _value(record.get("audit_version"))},
                    *([{"항목": "파서 정책 버전", "기록값": _value(record.get("parser_policy_version"))}]
                      if "parser_policy_version" in record else []),
                    {"항목": "RDKit 버전", "기록값": _value(record.get("rdkit_version"))},
                    {"항목": "입력 문자열 SHA-256", "기록값": _value(record.get("input_sha256"))},
                    {"항목": "정규 SMILES SHA-256", "기록값": _value(record.get("graph_fingerprint"))},
                ]), hide_index=True, width="stretch", alt="구조 처리 기록의 실제 버전과 입력·정규 구조 해시")
                scope = record.get("scope")
                if isinstance(scope, str):
                    st.write(scope)
                elif isinstance(scope, (dict, list)):
                    st.json(scope, expanded=False)
                else:
                    st.caption("점검 범위 미기록")
                st.json(dict(record), expanded=False)
            _download_record(record, role="structure", key_prefix=key_prefix)
        rule_record = _mapping(rule_atom_audit)
        if rule_record:
            _render_rule_audit(rule_record, key_prefix=key_prefix)
