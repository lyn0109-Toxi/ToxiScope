"""Source-policy updates cannot reuse unsafe session/search snapshots."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def assess(name="Integrity fixture", smiles="CCO"):
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    app.text_input(key="compound_name_input").set_value(name)
    app.text_area(key="smiles").set_value(smiles)
    app.button(key="sar_run_assessment").click().run(timeout=30)
    assert not app.exception
    return app


@pytest.mark.parametrize("name,smiles", [("Aniline", "Nc1ccccc1"), ("Atorvastatin", "CCO")])
def test_identified_source_errors_are_visible_and_not_reported_as_assay_findings(name, smiles):
    with patch("streamlit.download_button", wraps=st.download_button) as downloads:
        app = assess(name, smiles)
    package = app.session_state["evidence_package"]
    assert package["source_quality_issues"]
    assert any("물질·출처 연결 오류가 확인된 로컬 기록" in row.value for row in app.warning)
    assert "Quarantined reference: " + name in package["narrative"]
    assert all(row["evidence_type"] != "unverified local assay assertion" for row in package["assessment"]["evidence_objects"])
    exports = {call.args[2]: call.args[1] for call in downloads.call_args_list if len(call.args) >= 3}
    text = exports["toxiguard-review.txt"]
    exported = json.loads(exports["toxiguard-evidence.json"])
    preview = next(item.value for item in app.text_area if str(item.key).startswith("narrative_preview:"))
    assert text == exported["narrative"] == preview == app.session_state["evidence_export"]["narrative"]
    assert "Quarantined reference: " + name in text
    assert "No known quarantined record is linked" not in text
    assert "Decarboxylation: quarantined" in text
    assert "Chemical prediction validated: No" in text
    assert exported["source_quality_issues"] == package["source_quality_issues"]


@pytest.mark.parametrize("policy", ["reference_review_version", "degradation_review_version", "lookup_review_version", "genotox_review_version", "ruleset_version", "adapter_version"])
def test_previous_reference_or_reaction_policy_clears_only_the_active_structural_snapshot(policy):
    app = assess()
    old = deepcopy(app.session_state["evidence_package"])
    if policy in {"reference_review_version", "genotox_review_version"}:
        old["assessment"].pop(policy)
        app.session_state["results"] = old["assessment"]
    elif policy in {"ruleset_version", "adapter_version"}:
        field = "screening_inventory" if policy == "ruleset_version" else "statistical_model"
        old["assessment"][field].pop(policy)
        app.session_state["results"] = old["assessment"]
    else:
        old.pop(policy)
    app.session_state["evidence_package"] = old
    app.session_state["ntr_docs"] = ["Independent evidence workspace retained"]
    app.run(timeout=30)
    assert not app.exception
    assert app.session_state["results"] is None
    assert app.session_state["evidence_package"] is None
    assert app.session_state["legacy_source_package"] == old
    assert app.session_state["ntr_docs"] == ["Independent evidence workspace retained"]


def test_older_search_policy_cannot_offer_an_apply_action():
    app = AppTest.from_file(APP).run(timeout=30)
    app.text_input(key="structure_search_query").set_value("caffeine")
    app.button(key="sar_name_lookup").click().run(timeout=30)
    assert not app.exception
    old = deepcopy(app.session_state["structure_search_report"])
    assert old["candidates"]
    old.pop("lookup_review_version")
    app.session_state["structure_search_report"] = old
    app.run(timeout=30)
    assert not app.exception
    assert not any(button.key == "structure_candidate_apply" for button in app.button)
    assert any("후보 정책이 갱신되어" in row.value for row in app.warning)
