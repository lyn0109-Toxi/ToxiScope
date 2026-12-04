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

from .i18n import t
from .structure_translations import display_text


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
    "snapshot_binding": "스냅샷 구조 연결",
    "expert_alert_coherence": "규칙 경고 일관성",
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
        return value if value.strip() else t('미기록', 'Not recorded')
    if type(value) is int:
        return str(value)
    if type(value) is float and math.isfinite(value):
        return f"{value:.10g}"
    return t('미기록', 'Not recorded')


def _indices(value: Any) -> str:
    if isinstance(value, list) and all(type(item) is int and item >= 0 for item in value):
        return json.dumps(value)
    return t('미기록', 'Not recorded')


def _checks_table(checks: Any) -> pd.DataFrame:
    rows = []
    for raw in checks if isinstance(checks, list) else []:
        check = _mapping(raw) or {}
        identifier = _text(check.get("check_id"))
        status = _text(check.get("status"))
        label = display_text(_STATUS_LABELS.get(status, t('미확인', 'Unknown'))) if status in {"passed", "failed", "not_performed"} else t('미확인', 'Unknown')
        rows.append({t('점검 항목', 'Check'): display_text(_CHECK_LABELS.get(identifier, identifier or t('미기록', 'Not recorded'))),
                     t('처리 상태', 'Processing status'): label, t('상태 코드', 'Status code'): status or t('미기록', 'Not recorded'),
                     t('기록 내용', 'Recorded detail'): display_text(_value(check.get("detail")))})
    return pd.DataFrame(rows, columns=[t('점검 항목', 'Check'), t('처리 상태', 'Processing status'), t('상태 코드', 'Status code'), t('기록 내용', 'Recorded detail')])


def _download_record(record: Mapping[str, Any], *, role: str, key_prefix: str):
    try:
        payload = json.dumps(dict(record), ensure_ascii=True, indent=2, allow_nan=False)
        encoded = payload.encode("utf-8")
    except (TypeError, ValueError, OverflowError):
        st.caption(t('원본 기록을 JSON으로 보존할 수 없어 다운로드를 만들지 않았습니다.', 'The original record cannot be preserved as JSON, so no download was created.'))
        return
    digest = hashlib.sha256(encoded).hexdigest()[:16]
    label = t('구조 처리 기록 JSON', 'Structure processing JSON') if role == "structure" else t('강조 원자 점검 JSON', 'Rule-atom check JSON')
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
            st.caption(t('오류·주의 기록의 형식을 확인해야 합니다.', 'Check the format of the error/warning records.'))
            continue
        for message in values:
            if message.strip():
                command(display_text(message))


def _render_rule_audit(record: Mapping[str, Any], *, key_prefix: str):
    st.markdown(t('**규칙 강조 원자 · 저장 기록 일관성**', '**Rule-highlight atoms · stored-record consistency**'))
    status = _text(record.get("status"))
    known = (_text(record.get("schema")) == _RULE_SCHEMA
             and status in {"passed", "failed", "partial", "unavailable"})
    if known:
        st.caption(display_text(_STATUS_LABELS[status]) + t(' · 제공된 기록의 같은 방법 비교이며 독립 검증이 아닙니다.', ' · Same-method comparison of supplied records; not independent validation.'))
        st.dataframe(pd.DataFrame([
            {t('항목', 'Item'): t('점검된 규칙 수', 'Rules checked'), t('기록값', 'Recorded value'): _value(record.get("checked_rule_count"))},
            {t('항목', 'Item'): t('기록된 규칙 수', 'Rules recorded'), t('기록값', 'Recorded value'): _value(record.get("rule_count"))},
            {t('항목', 'Item'): t('정규 SMILES 해시', 'Canonical SMILES hash'), t('기록값', 'Recorded value'): _value(record.get("graph_fingerprint"))},
        ]), hide_index=True, width="stretch", alt=t('저장된 규칙 강조 원자의 기술 일관성 점검 메타데이터', 'Technical consistency-check metadata for recorded rule-highlight atoms'))
        checks = _checks_table(record.get("checks"))
        if not checks.empty:
            st.dataframe(checks, hide_index=True, width="stretch", alt=t('규칙 강조 원자 점검의 실제 처리 상태와 상세 기록', 'Actual statuses and details of rule-highlight atom checks'))
        rules = record.get("rules")
        if isinstance(rules, list) and rules:
            rows = []
            for raw in rules:
                rule = _mapping(raw) or {}
                errors = rule.get("errors")
                rows.append({t('규칙', 'Rule'): display_text(_value(rule.get("rule_name"))),
                    t('점검 상태', 'Check status'): display_text(_STATUS_LABELS.get(_text(rule.get("status")), t('미확인', 'Unknown'))),
                    t('불일치 기록', 'Discrepancy record'): "; ".join(display_text(item) for item in errors) if isinstance(errors, list) and all(isinstance(item, str) for item in errors) else t('미기록', 'Not recorded')})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                alt=t('규칙별 강조 원자 기록의 일관성 상태와 불일치 내용', 'Per-rule atom-record consistency statuses and discrepancies'))
        for limitation in record.get("limitations", []) if isinstance(record.get("limitations"), list) else []:
            if isinstance(limitation, str):
                st.caption(display_text(limitation))
        _messages(record)
    else:
        st.info(t('강조 원자 점검 기록 미확인 · 통과로 해석하지 않습니다.', 'Rule-atom check unavailable · no passed-check conclusion.'))
    with st.expander(t('강조 원자 원본 기록', 'Original rule-atom record'), expanded=False):
        st.json(dict(record), expanded=False)
    _download_record(record, role="rules", key_prefix=key_prefix)


def render_structure_audit(audit: Any, *, rule_atom_audit: Any = None, key_prefix: str = "structure"):
    """Render actual audit fields and download unchanged source JSON records.

    An unknown schema/status remains unknown. Zero-valued metadata is displayed
    only when it is actually recorded; missing fields are never replaced by zero.
    Rule-highlight consistency is optional and stays a separate technical record.
    """
    with st.expander(t('구조 처리 점검', 'Structure processing checks'), expanded=False, icon=":material/code:"):
        st.caption(t('파싱·표현 일관성의 기술 점검 · 물질 동일성·독성·과학적 타당성의 확인 아님', 'Technical parsing/representation checks; not verification of identity, toxicity or scientific validity'))
        record = _mapping(audit)
        if not record:
            st.info(t('구조 처리 기록 미확인 · 점검을 수행한 것으로 해석하지 않습니다.', 'Structure processing record unavailable · no performed-check conclusion.'))
        else:
            status = _text(record.get("status"))
            known = (_text(record.get("schema")) == _STRUCTURE_SCHEMA
                     and status in {"passed", "failed", "unavailable"})
            scope_flags = record.get("identity_verified") is False and record.get("biological_validity_established") is False
            if known and scope_flags:
                st.markdown(t('**기술 처리 상태** · ', '**Technical processing status** · ') + display_text(_STATUS_LABELS[status]))
                summary = _mapping(record.get("summary")) or {}
                with st.container(horizontal=True, wrap=True, gap="small"):
                    st.badge("RDKit " + _value(record.get("rdkit_version")), color="gray")
                    st.badge(t("연결 성분 {count}", "Fragments {count}", count=_value(summary.get("fragment_count"))), color="gray")
                    st.badge(t("형식 전하 합 {charge}", "Net formal charge {charge}", charge=_value(summary.get("formal_charge"))), color="gray")
                checks = _checks_table(record.get("checks"))
                if checks.empty:
                    st.caption(t('개별 처리 항목은 미기록입니다.', 'Individual processing checks are not recorded.'))
                else:
                    st.dataframe(checks, hide_index=True, width="stretch",
                        alt=t('구조 파싱·정리·입체 정보·정규 SMILES 왕복의 실제 처리 상태', 'Actual statuses for parsing, sanitization, stereo and canonical SMILES roundtrip'))
                if summary:
                    st.dataframe(pd.DataFrame([{t('항목', 'Item'): display_text(label), t('기록값', 'Recorded value'): _value(summary.get(field))}
                        for field, label in _SUMMARY_LABELS]), hide_index=True, width="stretch",
                        alt=t('실제 구조 처리 기록의 원자·연결 성분·전하·동위원소·입체 정보', 'Recorded atom, fragment, charge, isotope and stereo metadata'))
                canonical = _text(record.get("canonical_smiles"))
                if canonical:
                    st.caption(t('정규 이성질체 SMILES · 처리 표현', 'Canonical isomeric SMILES · processed representation'))
                    st.code(canonical, language="text")
                fragments = record.get("fragments")
                if isinstance(fragments, list) and fragments:
                    rows = []
                    for raw in fragments:
                        fragment = _mapping(raw) or {}
                        rows.append({t('조각 SMILES', 'Fragment SMILES'): _value(fragment.get("canonical_smiles")),
                                     t('분자식', 'Molecular formula'): _value(fragment.get("formula")),
                                     t('형식 전하', 'Formal charge'): _value(fragment.get("formal_charge")),
                                     t('원자 수', 'Atom count'): _value(fragment.get("atom_count")),
                                     t('원자 인덱스', 'Atom indices'): _indices(fragment.get("atom_indices"))})
                    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                        alt=t('입력 구조의 연결 성분별 실제 표현과 원자 인덱스', 'Actual representations and atom indices for each submitted fragment'))
                    st.caption(t('연결 성분의 구분은 제형·염형 또는 물질 동일성의 확인이 아닙니다.', 'Fragment separation does not verify dosage form, salt form or chemical identity.'))
                _messages(record)
            else:
                st.info(t('구조 처리 기록 형식·범위 미확인 · 기술 점검 통과로 해석하지 않습니다.', 'Structure record format/scope unknown · no passed technical-check conclusion.'))
            with st.expander(t('버전·입력 해시·점검 범위', 'Versions, input hashes and check scope'), expanded=False):
                st.dataframe(pd.DataFrame([
                    {t('항목', 'Item'): t('기록 형식', 'Record schema'), t('기록값', 'Recorded value'): _value(record.get("schema"))},
                    {t('항목', 'Item'): t('점검 구현 버전', 'Audit implementation version'), t('기록값', 'Recorded value'): _value(record.get("audit_version"))},
                    *([{t('항목', 'Item'): t('파서 정책 버전', 'Parser policy version'), t('기록값', 'Recorded value'): _value(record.get("parser_policy_version"))}]
                      if "parser_policy_version" in record else []),
                    {t('항목', 'Item'): t('RDKit 버전', 'RDKit version'), t('기록값', 'Recorded value'): _value(record.get("rdkit_version"))},
                    {t('항목', 'Item'): t('입력 문자열 SHA-256', 'Raw input SHA-256'), t('기록값', 'Recorded value'): _value(record.get("input_sha256"))},
                    {t('항목', 'Item'): t('정규 SMILES SHA-256', 'Canonical SMILES SHA-256'), t('기록값', 'Recorded value'): _value(record.get("graph_fingerprint"))},
                ]), hide_index=True, width="stretch", alt=t('구조 처리 기록의 실제 버전과 입력·정규 구조 해시', 'Recorded versions and raw/canonical structure hashes'))
                scope = record.get("scope")
                if isinstance(scope, str):
                    st.write(display_text(scope))
                elif isinstance(scope, (dict, list)):
                    st.json(scope, expanded=False)
                else:
                    st.caption(t('점검 범위 미기록', 'Check scope not recorded'))
                st.json(dict(record), expanded=False)
            _download_record(record, role="structure", key_prefix=key_prefix)
        rule_record = _mapping(rule_atom_audit)
        if rule_record:
            _render_rule_audit(rule_record, key_prefix=key_prefix)
