"""Descriptive group selections expose real matches without becoming alerts."""
from copy import deepcopy
import hashlib
import json
from unittest.mock import patch

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from core.functional_groups import FUNCTIONAL_GROUP_DEFINITIONS, describe_functional_groups


ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"


def _script():
    import streamlit as st
    from presentation.functional_groups import render_functional_group_selector

    st.session_state["selection"] = render_functional_group_selector(
        st.session_state.get("report"), key="test-functional-groups")


def _app(report):
    app = AppTest.from_function(_script)
    app.session_state["report"] = report
    app.session_state["foreign_analysis"] = {"keep": "existing independent workspace"}
    app.run(timeout=30)
    assert not app.exception
    return app


def _text(app):
    return "\n".join(str(item.value) for elements in
        (app.caption, app.markdown, app.info, app.warning, app.error, app.success)
        for item in elements)


def _inventory(app):
    return next(frame.value for frame in app.dataframe if "SMARTS" in frame.value.columns)


def _rehash(report):
    definitions = [[group[field] for field in ("id", "label", "smarts", "description")] for group in report["groups"]]
    report["definition_fingerprint"] = hashlib.sha256(json.dumps(definitions, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def test_acetaminophen_selector_has_only_actual_matched_groups_and_all():
    report = describe_functional_groups(ACETAMINOPHEN)
    before = deepcopy(report)
    app = _app(report)
    selection = app.session_state["selection"]
    matched = [group for group in report["groups"] if group["match_count"]]
    assert selection["selected_ids"] == [group["id"] for group in matched] == ["phenol", "amide"]
    assert selection["highlight_atoms"] == sorted({atom for group in matched for match in group["matched_atoms"] for atom in match})
    assert selection["selection_label"] == "전체 일치 작용기"
    selector = app.selectbox(key="test-functional-groups")
    assert len(selector.options) == 3
    assert any("페놀" in option and "1회" in option for option in selector.options)
    assert any("아마이드" in option and "1회" in option for option in selector.options)
    assert not any("알코올" in option or "중성 아민" in option for option in selector.options)
    assert len(_inventory(app)) == report["group_definition_count"] == len(report["groups"])
    assert next(item for item in app.expander if item.label == "작용기 정의·처리 기록").proto.expanded is False
    assert "독성 규칙 신호와 별개" in _text(app)
    assert "위험 점수가 아닙니다" in _text(app)
    assert not app.success
    assert report == before
    assert app.session_state["foreign_analysis"] == {"keep": "existing independent workspace"}


def test_selecting_one_group_returns_only_its_actual_atom_indices():
    report = describe_functional_groups(ACETAMINOPHEN)
    app = _app(report)
    app.selectbox(key="test-functional-groups").set_value("phenol").run(timeout=30)
    assert not app.exception
    phenol = next(group for group in report["groups"] if group["id"] == "phenol")
    assert app.session_state["selection"] == {"selected_ids": ["phenol"],
        "highlight_atoms": sorted({atom for match in phenol["matched_atoms"] for atom in match}), "selection_label": "페놀"}
    app.selectbox(key="test-functional-groups").set_value("amide").run(timeout=30)
    assert not app.exception
    amide = next(group for group in report["groups"] if group["id"] == "amide")
    assert app.session_state["selection"]["highlight_atoms"] == sorted({atom for match in amide["matched_atoms"] for atom in match})


def test_partial_query_failure_preserves_known_matches_and_unknown_counts():
    definition = next(group for group in FUNCTIONAL_GROUP_DEFINITIONS if group["id"] == "amide")
    with patch.dict(definition, {"smarts": "["}):
        report = describe_functional_groups(ACETAMINOPHEN)
    assert report["status"] == "partial"
    app = _app(report)
    assert app.session_state["selection"]["selected_ids"] == ["phenol"]
    assert "일부 정의의 처리 미완료" in _text(app)
    inventory = _inventory(app)
    amide = inventory.loc[inventory["id"] == "amide"].iloc[0]
    assert amide["처리 상태"] == "처리 오류"
    assert pd.isna(amide["일치 수"])
    assert not any("아마이드" in option for option in app.selectbox(key="test-functional-groups").options)


def test_completed_zero_matches_and_unavailable_are_not_conflated():
    complete = _app(describe_functional_groups("CCC"))
    assert complete.session_state["selection"] == {"selected_ids": [], "highlight_atoms": [], "selection_label": "일치 없음"}
    assert not complete.selectbox
    assert set(_inventory(complete)["일치 수"]) == {0}
    assert "모든 작용기의 부재를 뜻하지 않습니다" in _text(complete)
    failed = _app(describe_functional_groups("not-a-smiles"))
    assert failed.session_state["selection"] == {"selected_ids": [], "highlight_atoms": [], "selection_label": "확인 불가"}
    assert not failed.selectbox
    assert _inventory(failed)["일치 수"].isna().all()
    assert "일치 없음으로 해석하지 않습니다" in _text(failed)


def test_old_selector_state_cannot_leak_atoms_after_report_or_molecule_changes():
    app = _app(describe_functional_groups(ACETAMINOPHEN))
    app.selectbox(key="test-functional-groups").set_value("amide").run(timeout=30)
    assert app.session_state["selection"]["selected_ids"] == ["amide"]
    app.session_state["report"] = describe_functional_groups("CCO")
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["selection"]["selected_ids"] == ["alcohol"]
    assert app.session_state["selection"]["selection_label"] == "전체 일치 작용기"
    app.session_state["report"] = None
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["selection"]["highlight_atoms"] == []


@pytest.mark.parametrize("mutate", [
    lambda report: report.update(schema="legacy-functional-groups.v0"),
    lambda report: report.update(status=["completed"]),
    lambda report: report.update(status="partial"),
    lambda report: report.update(atom_count=None),
    lambda report: report.update(atom_count=True),
    lambda report: report.update(atom_count=999),
    lambda report: report.update(canonical_smiles="CC"),
    lambda report: report.update(graph_fingerprint="0" * 64),
    lambda report: report.update(input_sha256=None),
    lambda report: report.update(rdkit_version=None),
    lambda report: report.update(scope=None),
    lambda report: report.update(groups=None),
    lambda report: report.update(group_definition_count=False),
    lambda report: report.update(executed_group_count=0),
    lambda report: report.update(definition_fingerprint="0" * 64),
    lambda report: report.update(provenance={}),
    lambda report: report["groups"][0].update(match_count=None),
    lambda report: report["groups"][0].update(match_count=True),
    lambda report: report["groups"][0].update(matched_atoms=[[999]]),
    lambda report: report["groups"][0].update(matched_atoms=[[True]]),
    lambda report: report["groups"][0].update(matched_atoms=[[-1]]),
    lambda report: report["groups"][0].update(matched_atoms=[[0, 0]]),
    lambda report: report["groups"][0].update(match_count=2, matched_atoms=[[0], [0]]),
    lambda report: report["groups"][0].update(status="failed", match_count=0, matched_atoms=None, error="failure"),
    lambda report: report["groups"][0].update(status=[]),
])
def test_malformed_reports_produce_no_selection_or_highlight(mutate):
    report = describe_functional_groups(ACETAMINOPHEN)
    mutate(report)
    app = _app(report)
    assert app.session_state["selection"] == {"selected_ids": [], "highlight_atoms": [], "selection_label": "확인 불가"}
    assert not app.selectbox
    assert "작용기 기록 미확인" in _text(app)


def test_duplicate_ids_or_invalid_stored_smarts_remain_unknown_even_with_consistent_hashes():
    report = describe_functional_groups(ACETAMINOPHEN)
    report["groups"][1]["id"] = report["groups"][0]["id"]
    _rehash(report)
    assert _app(report).session_state["selection"]["highlight_atoms"] == []
    report = describe_functional_groups(ACETAMINOPHEN)
    report["groups"][0]["smarts"] = "["
    _rehash(report)
    assert _app(report).session_state["selection"]["highlight_atoms"] == []


def test_definition_version_scope_and_index_provenance_remain_accessible():
    report = describe_functional_groups(ACETAMINOPHEN)
    app = _app(report)
    raw_json = "\n".join(item.value for item in app.json)
    assert report["definition_version"] in raw_json
    assert report["scope"] in raw_json
    assert report["definition_fingerprint"] in raw_json
    assert report["graph_fingerprint"] in raw_json
    assert report["provenance"]["index_basis"] in raw_json
    inventory = _inventory(app)
    assert inventory["SMARTS"].tolist() == [group["smarts"] for group in report["groups"]]
    assert inventory["설명"].tolist() == [group["description"] for group in report["groups"]]


def test_malformed_unicode_or_non_json_records_do_not_crash_unknown_state():
    report = describe_functional_groups(ACETAMINOPHEN)
    report["definition_version"] = "broken-\ud800"
    app = _app(report)
    assert app.session_state["selection"]["highlight_atoms"] == []
    assert "작용기 기록 미확인" in _text(app)
    app = _app({"schema": "unsupported", "raw": object()})
    assert app.session_state["selection"]["highlight_atoms"] == []
    assert "JSON 형식으로 읽을 수 없는 기록" in _text(app)
