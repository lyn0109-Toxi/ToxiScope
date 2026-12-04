"""Technical record rendering preserves status, scope and original provenance."""
from copy import deepcopy
import builtins
import hashlib
import json
from unittest.mock import patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.qsar import ASHBY_ALERTS, assess_mutagenicity
from core.structure import audit_structure, audit_rule_atoms


def _script():
    import streamlit as st
    from presentation.structure_visuals import render_structure_audit

    render_structure_audit(st.session_state.get("audit"),
        rule_atom_audit=st.session_state.get("rule_audit"), key_prefix="synthetic-test")


def _app(audit, rule_audit=None, downloads=None):
    app = AppTest.from_function(_script)
    app.session_state["audit"] = audit
    app.session_state["rule_audit"] = rule_audit
    original = st.download_button

    def capture(label, data, *args, **kwargs):
        if downloads is not None:
            downloads[label] = data
        return original(label, data, *args, **kwargs)

    with patch("streamlit.download_button", side_effect=capture):
        app.run(timeout=30)
    assert not app.exception
    return app


def _text(app):
    return "\n".join(str(item.value) for elements in
        (app.caption, app.markdown, app.info, app.warning, app.error, app.success)
        for item in elements)


def _metadata(app):
    rows = {}
    for frame in app.dataframe:
        if {"항목", "기록값"} <= set(frame.value.columns):
            rows.update(dict(zip(frame.value["항목"], frame.value["기록값"])))
    return rows


def test_valid_structure_has_technical_boundary_and_exact_raw_json_download():
    raw_smiles = " CCO "
    audit = audit_structure(raw_smiles)
    before = deepcopy(audit)
    downloads = {}
    app = _app(audit, downloads=downloads)
    assert audit["status"] == "passed"
    assert next(item for item in app.expander if item.label == "구조 처리 점검").proto.expanded is False
    text = _text(app)
    assert "물질 동일성·독성·과학적 타당성의 확인 아님" in text
    assert "기술 항목 통과" in text
    assert not app.success
    assert not app.get("vega_lite_chart")
    metadata = _metadata(app)
    assert metadata["RDKit 버전"] == audit["rdkit_version"]
    assert metadata["파서 정책 버전"] == audit["parser_policy_version"]
    assert metadata["점검 구현 버전"] == audit["audit_version"]
    assert metadata["입력 문자열 SHA-256"] == hashlib.sha256(raw_smiles.encode()).hexdigest()
    assert metadata["정규 SMILES SHA-256"] == hashlib.sha256(audit["canonical_smiles"].encode()).hexdigest()
    assert metadata["입력 문자열 SHA-256"] != metadata["정규 SMILES SHA-256"]
    assert metadata["형식 전하 합"] == "0"
    assert metadata["동위원소 표기 원자 수"] == "0"
    assert json.loads(downloads["구조 처리 기록 JSON"]) == audit
    assert audit == before


def test_failed_parse_does_not_invent_zero_structure_metadata():
    audit = audit_structure("not-a-smiles")
    app = _app(audit)
    assert audit["status"] == "failed"
    assert "기술 점검 실패" in _text(app)
    assert app.error
    metadata = _metadata(app)
    assert "원자 수" not in metadata
    assert "형식 전하 합" not in metadata
    checks = next(frame.value for frame in app.dataframe if "상태 코드" in frame.value.columns)
    assert {"failed", "not_performed"} <= set(checks["상태 코드"])
    assert not app.success


def test_unavailable_dependency_is_distinct_from_failed_parse():
    original = builtins.__import__

    def missing_rdkit(name, *args, **kwargs):
        if name == "rdkit" or name.startswith("rdkit."):
            raise ImportError("Synthetic unavailable RDKit")
        return original(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=missing_rdkit):
        audit = audit_structure("CCO")
    assert audit["status"] == "unavailable"
    app = _app(audit)
    assert "점검 불가" in _text(app)
    assert _metadata(app)["RDKit 버전"] == "미기록"
    assert "원자 수" not in _metadata(app)


@pytest.mark.parametrize("audit", [None, {}, "missing", {"schema": "unknown.v3", "status": "passed"},
    {"schema": "molecular-structure-audit.v1", "status": ["passed"]}])
def test_missing_or_unknown_audit_is_not_displayed_as_technical_pass(audit):
    app = _app(audit)
    assert app.info
    assert "기술 항목 통과" not in _text(app)
    assert not app.success
    assert "원자 수" not in _metadata(app)


def test_contradictory_identity_flags_are_not_promoted_by_the_component():
    audit = audit_structure("CCO")
    audit["identity_verified"] = True
    app = _app(audit)
    assert "형식·범위 미확인" in _text(app)
    assert "기술 항목 통과" not in _text(app)
    assert "원자 수" not in _metadata(app)


def test_fragments_charge_isotopes_and_stereo_warnings_are_actual_record_values():
    audit = audit_structure("[13CH3][NH2+]CC(O)C.[Cl-]")
    before = deepcopy(audit)
    assert audit["status"] == "passed"
    app = _app(audit)
    metadata = _metadata(app)
    for field, label in (("fragment_count", "연결 성분 수"), ("charged_atom_count", "전하 표기 원자 수"),
                         ("isotope_atom_count", "동위원소 표기 원자 수"),
                         ("unspecified_stereo_count", "미지정 입체 요소 수")):
        assert metadata[label] == str(audit["summary"][field])
    assert audit["summary"]["fragment_count"] == 2
    assert audit["summary"]["isotope_atom_count"] == 1
    fragments = next(frame.value for frame in app.dataframe if "조각 SMILES" in frame.value.columns)
    assert len(fragments) == len(audit["fragments"])
    assert fragments["형식 전하"].tolist() == [str(item["formal_charge"]) for item in audit["fragments"]]
    for message in (
        "연결되지 않은 모든 성분을 유지했으며 염 제거·부모 조각 선택을 하지 않았습니다.",
        "가능 입체 요소가 미지정 상태이며 배치를 추정하지 않았습니다.",
        "동위원소 표기를 그래프·분자식에 유지했으며 동위원소 동일성을 독립적으로 확인하지 않았습니다.",
    ):
        assert message in _text(app)
    assert "제형·염형 또는 물질 동일성의 확인이 아닙니다" in _text(app)
    app.session_state["ui_language"] = "en"
    app.run(timeout=30)
    assert not app.exception
    assert all(message in _text(app) for message in audit["warnings"])
    assert audit == before and app.session_state["audit"] == before


def test_unknown_individual_check_status_remains_unknown():
    audit = audit_structure("CCO")
    audit["checks"][0]["status"] = "future_state"
    app = _app(audit)
    checks = next(frame.value for frame in app.dataframe if "상태 코드" in frame.value.columns)
    row = checks.loc[checks["상태 코드"] == "future_state"].iloc[0]
    assert row["처리 상태"] == "미확인"


def test_rule_atom_audit_download_stays_separate_and_exact():
    result = assess_mutagenicity("O=[N+]([O-])c1ccccc1")
    structure = audit_structure(result["canonical_smiles"])
    rules = audit_rule_atoms(result)
    downloads = {}
    app = _app(structure, rules, downloads)
    assert rules["status"] == "passed"
    assert "독립 검증이 아닙니다" in _text(app)
    assert json.loads(downloads["구조 처리 기록 JSON"]) == structure
    assert json.loads(downloads["강조 원자 점검 JSON"]) == rules
    assert _metadata(app)["점검된 규칙 수"] == str(rules["checked_rule_count"])


def test_failed_atom_coherence_never_becomes_a_pass_or_a_displayed_match_count():
    result = assess_mutagenicity("O=[N+]([O-])c1ccccc1")
    structure = audit_structure(result["canonical_smiles"])
    result["expert_alerts"][0]["matched_atoms"] = [[0]]
    rules = audit_rule_atoms(result)
    app = _app(structure, rules)
    assert rules["status"] == "failed"
    assert "기술 점검 실패" in _text(app)
    assert "기록된 규칙 수" in _metadata(app)
    assert all("recorded_match_count" not in frame.value.columns and "recomputed_match_count" not in frame.value.columns
               for frame in app.dataframe)
    assert not app.success


def test_partial_stored_rule_execution_keeps_distinct_partial_status():
    with patch.dict(ASHBY_ALERTS["Nitro Group"], {"smarts": "["}):
        result = assess_mutagenicity("CCO")
    rules = audit_rule_atoms(result)
    assert rules["status"] == "partial"
    app = _app(audit_structure(result["canonical_smiles"]), rules)
    assert "일부 항목만 점검" in _text(app)
    assert _metadata(app)["점검된 규칙 수"] == str(rules["checked_rule_count"])


def test_unserializable_record_does_not_generate_a_synthetic_download():
    audit = {"schema": "unknown.v3", "status": "passed", "unserializable": float("nan")}
    app = _app(audit)
    assert "JSON으로 보존할 수 없어 다운로드를 만들지 않았습니다" in _text(app)
    assert not app.get("download_button")
