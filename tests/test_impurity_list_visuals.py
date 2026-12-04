"""The impurity list keeps references, predictions and assay reports separate."""
from copy import deepcopy
import base64
import json

import pytest
from streamlit.testing.v1 import AppTest

from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from presentation.impurity_list import _depiction, _list_frame


APAP = "CC(=O)Nc1ccc(O)cc1"


def _script():
    import streamlit as st
    from presentation.impurity_list import render_impurity_inventory
    render_impurity_inventory(st.session_state.get("inventory"), key_prefix="test")


@pytest.fixture
def inventory():
    return build_impurity_inventory(build_pharmacopoeial_review("Acetaminophen", APAP))


def _start(report):
    app = AppTest.from_function(_script)
    app.session_state["inventory"] = deepcopy(report)
    app.run(timeout=30)
    assert not app.exception
    return app


def _picker(app):
    return next(item for item in app.selectbox if item.key.startswith("impurity_row:"))


def _text(app):
    return "\n".join(item.value for family in (app.markdown, app.caption, app.info, app.warning) for item in family)


def _frame(app, column):
    return next(item.value for item in app.dataframe if column in item.value.columns)


def _find(report, identity):
    return next(row for row in report["rows"] if row["identity_status"] == identity)


def test_real_inventory_has_actual_inline_structures_and_source_scope(inventory):
    app = _start(inventory)
    frame = _frame(app, "이름·출처 표기")
    assert len(frame) == len(inventory["rows"])
    known = _find(inventory, "reference_name_linked")
    position = inventory["rows"].index(known)
    uri = frame.iloc[position]["구조"]
    assert uri.startswith("data:image/svg+xml;base64,")
    svg = base64.b64decode(uri.split(",", 1)[1]).decode()
    assert "RDKit two-dimensional depiction" in svg
    assert "No atom highlights" in svg
    assert "참고 명칭 연결 · 동일성 미확인" in frame["동일성 범위"].tolist()
    assert "고객 시료 검출·생성·독성/규제 판정 아님" in _text(app)
    assert len(app.get("download_button")) == 1


def test_unresolved_letters_do_not_acquire_guessed_structures(inventory):
    row = _find(inventory, "unresolved_source_item")
    assert _depiction(row, width=280, height=150) is None
    report = {**inventory, "rows": [row]}
    app = _start(report)
    assert _frame(app, "이름·출처 표기").iloc[0]["구조"] is None
    assert not app.get("image")
    assert "구조 미확인" in _text(app)
    assert "문자·이름만으로 구조를 추정하지 않습니다" in _text(app)


def test_identity_candidate_is_not_verified_reference_standard(inventory):
    candidate = _find(inventory, "source_linked_candidate")
    app = _start({**inventory, "rows": [candidate]})
    assert len(app.get("image")) == 1
    assert "명칭·CAS 연결 후보 · 표준품 동일성 미확인" in _text(app)
    assert "공식 검색 색인 표기와 별도 참고 구조의 연결 후보" in _text(app)
    assert "official_search_index_metadata" in str(app.table[0].value)
    assert "미확인 · 색인 메타데이터 연결" in str(app.table[0].value)
    assert any(item.proto.url == candidate["identity_candidate"]["identity_source"]["url"]
               for item in app.get("link_button"))


def test_assay_results_remain_separate_with_conditions_and_source_groups(inventory):
    row = _find(inventory, "reference_name_linked")
    app = _start({**inventory, "rows": [row]})
    frame = _frame(app, "시험 구분")
    assert len(frame) == len(row["genotoxicity"]["studies"])
    assert {"보고상 양성", "보고상 음성"} <= set(frame["보고 결과"])
    assert {"시험계", "대사활성화", "용량·농도 기록", "투여 경로", "노출·채취 기록", "보고자의 조건·평가", "출처 그룹 ID"} <= set(frame.columns)
    assert "독립 검토·종합 독성 판정은 수행하지 않았습니다" in _text(app)
    assert "종합 위험" not in _text(app)
    assert "부모 용량" not in " ".join(item.label for item in app.metric)
    assert "별도 규칙 스크리닝 · 방법과 한계" in [item.label for item in app.expander]


def test_selected_study_retains_unconfirmed_qualification():
    report = build_impurity_inventory(build_pharmacopoeial_review("Caffeine", "Cn1c(=O)c2c(ncn2C)n(C)c1=O"))
    row = next(row for row in report["rows"] if row["genotoxicity"].get("chemical_reference", {})
               and row["genotoxicity"]["chemical_reference"]["chemical_id"] == "theophylline")
    app = _start({**report, "rows": [row]})
    picker = next(item for item in app.selectbox if item.key.startswith("impurity_study:"))
    picker.select("th-ntp-mouse-marrow-sce").run()
    assert not app.exception
    assert "unconfirmed; not_repeated" in str(app.table[0].value)
    assert "반복되지 않아 미확인" in _text(app)


def test_new_caffeine_context_prefers_available_study_without_reordering():
    report = build_impurity_inventory(build_pharmacopoeial_review("Caffeine", "Cn1c(=O)c2c(ncn2C)n(C)c1=O"))
    assert report["rows"][0]["genotoxicity"]["coverage_status"] == "not_loaded"
    app = _start(report)
    chosen = next(row for row in report["rows"] if row["row_id"] == _picker(app).value)
    assert chosen["genotoxicity"]["coverage_status"] == "source_records_loaded"
    assert _picker(app).options[0] == "01 · " + report["rows"][0]["name"]
    assert "독성·위험의 순위가 아닙니다" in _picker(app).help


def test_unbound_official_scope_does_not_promote_local_rows(inventory):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    row.update(origin_kind="legacy_local_reference", identity_status="legacy_unverified")
    row["structure"]["status"] = "unverified_stored_graph"
    app = _start({**inventory, "rows": [row], "official_sources_bound": False})
    assert "입력과 연결된 약전 공개 항목 미확인" in _text(app)
    assert "로컬 기록 · 동일성 미검증" in _text(app)


def test_rule_results_with_wrong_graph_are_withheld(inventory):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    row["rule_assessment"]["rule_atom_audit"]["graph_fingerprint"] = "wrong"
    app = _start({**inventory, "rows": [row]})
    assert "규칙 결과 표시 보류" in _text(app)
    assert not any("규칙 설명" in item.value.columns for item in app.dataframe)


@pytest.mark.parametrize("coverage,phrase", [
    ("not_loaded", "시험 자료 미적재 · 음성 의미 아님"),
    ("structure_unavailable", "구조·시험 연결 미확인"),
    ("identity_conflict", "동일성 충돌로 시험 연결 보류"),
    ("unknown", "시험 자료 범위 미확인"),
])
def test_missing_and_withheld_studies_are_not_negative(inventory, coverage, phrase):
    row = deepcopy(inventory["rows"][0])
    row["genotoxicity"] = {"coverage_status": coverage, "studies": []}
    app = _start({**inventory, "rows": [row]})
    assert phrase in _text(app)
    assert "자료 공백을 음성 또는 안전으로 해석하지 않습니다" in _text(app)
    assert not any("시험 구분" in item.value.columns for item in app.dataframe)


def test_withheld_conflict_never_draws_nested_audit_or_links_studies(inventory):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    assert row["structure"]["audit"]["canonical_smiles"]
    row["identity_status"] = "identity_conflict"
    row["structure"].update(status="withheld_identity_conflict", canonical_smiles=None, graph_fingerprint=None)
    app = _start({**inventory, "rows": [row]})
    assert not app.get("image")
    assert _frame(app, "이름·출처 표기").iloc[0]["구조"] is None
    assert "동일성 충돌로 시험 연결 보류" in _text(app)
    assert not any("시험 구분" in item.value.columns for item in app.dataframe)


@pytest.mark.parametrize("change", ["fingerprint", "audit", "canonical", "identity", "status"])
def test_malformed_graph_binding_suppresses_depiction_and_assay_promotion(inventory, change):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    if change == "fingerprint":
        row["structure"]["graph_fingerprint"] = "wrong"
    elif change == "audit":
        row["structure"]["audit"] = None
    elif change == "canonical":
        row["structure"]["canonical_smiles"] = "CCO"
    elif change == "identity":
        row["identity_status"] = "unresolved_source_item"
    else:
        row["structure"]["status"] = ["available_reference"]
    app = _start({**inventory, "rows": [row]})
    assert not app.get("image")
    assert not any("시험 구분" in item.value.columns for item in app.dataframe)
    assert "유효한 출처 시험 요약 미확인" in _text(app)


def test_wrong_graph_literature_is_not_presented_as_linked(inventory):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    row["genotoxicity"]["canonical_smiles"] = "CCO"
    app = _start({**inventory, "rows": [row]})
    assert "유효한 출처 시험 요약 미확인" in _text(app)
    assert not any("시험 구분" in item.value.columns for item in app.dataframe)


@pytest.mark.parametrize("field", ["chemical_id", "cas"])
def test_other_chemical_study_leaf_is_withheld(inventory, field):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    if field == "chemical_id":
        row["genotoxicity"]["studies"][0]["chemical_id"] = "salicylic-acid"
    else:
        row["genotoxicity"]["studies"][0]["test_article"]["cas"] = "69-72-7"
    app = _start({**inventory, "rows": [row]})
    shown = _frame(app, "시험 구분")
    assert len(shown) == len(row["genotoxicity"]["studies"]) - 1
    assert row["genotoxicity"]["studies"][0]["study_id"] not in shown["시험 기록 ID"].tolist()
    assert "일부 시험 항목은 출처·형식·동일성 연결을 확인하지 못해" in _text(app)


@pytest.mark.parametrize("field", ["chemical_id", "cas", "smiles"])
def test_missing_or_other_graph_chemical_reference_withholds_assays(inventory, field):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    row["genotoxicity"]["chemical_reference"][field] = "CCO" if field == "smiles" else None
    app = _start({**inventory, "rows": [row]})
    assert "유효한 출처 시험 요약 미확인" in _text(app)
    assert not any("시험 구분" in item.value.columns for item in app.dataframe)


def test_filter_keys_and_scope_picker_are_stable_until_options_change(inventory):
    app = _start(inventory)
    initial = _picker(app).key
    app.run()
    assert _picker(app).key == initial
    app.text_input(key="impurity_name_query").set_value("4-Aminophenol").run()
    assert not app.exception
    filtered = _picker(app).key
    assert filtered != initial
    assert len(_frame(app, "이름·출처 표기")) == 1
    app.run()
    assert _picker(app).key == filtered
    modified = deepcopy(inventory)
    modified["parent_context"]["input"]["name"] = "Renamed parent"
    app.session_state["inventory"] = modified
    app.run()
    assert _picker(app).key != filtered


def test_changing_same_row_title_remounts_native_picker(inventory):
    app = _start(inventory)
    original = _picker(app).key
    changed = deepcopy(inventory)
    changed["rows"][0]["name"] = "Changed name"
    changed["rows"][0]["name_ko"] = "바뀐 이름"
    app.session_state["inventory"] = changed
    app.run()
    assert not app.exception
    assert _picker(app).key != original


def test_list_selection_preserves_parent_and_other_workspace_state(inventory):
    app = AppTest.from_function(_script)
    sentinels = {"input_smiles": APAP, "input_name": "Acetaminophen", "results": {"ttc": 1.5},
        "ntr_documents": [{"id": "keep"}], "ntr_assertions": [{"status": "pending"}],
        "be_result": {"f2": 55}, "evidence_package": {"parent": "keep"}}
    app.session_state["inventory"] = deepcopy(inventory)
    for key, value in sentinels.items():
        app.session_state[key] = deepcopy(value)
    app.run()
    _picker(app).select(inventory["rows"][-1]["row_id"]).run()
    assert not app.exception
    for key, value in sentinels.items():
        assert app.session_state[key] == value
    assert app.session_state["inventory"] == inventory


def test_no_external_calls_or_unsafe_links(inventory, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: pytest.fail("renderer attempted external fetch"))
    row = deepcopy(_find(inventory, "reference_name_linked"))
    row["structure"]["source_url"] = "javascript:alert(1)"
    row["source_assertions"][0]["url"] = "https://user:password@example.org"
    row["genotoxicity"]["studies"][0]["source"]["url"] = "https://bad host.example/study"
    app = _start({**inventory, "rows": [row]})
    assert all(item.proto.url.startswith("https://") and "user:password" not in item.proto.url
               and "bad host" not in item.proto.url for item in app.get("link_button"))
    assert len(_frame(app, "시험 구분")) == len(row["genotoxicity"]["studies"]) - 1


@pytest.mark.parametrize("report", [None, {}, {"schema": "future", "rows": []},
    {"schema": "impurity-evidence-inventory.v1", "rows": [{}]},
    {"schema": "impurity-evidence-inventory.v1", "rows": "unknown"}])
def test_unknown_report_has_no_fake_empty_negative_result(report):
    app = _start(report)
    assert "형식·범위를 확인하지 못했습니다" in _text(app)
    assert not app.dataframe
    assert not app.get("image")


def test_empty_and_no_filter_matches_retain_download_without_absence_claim(inventory):
    app = _start({**inventory, "rows": []})
    assert "불순물 부재나 유전독성 음성을 뜻하지 않습니다" in _text(app)
    assert len(app.get("download_button")) == 1
    app = _start(inventory)
    app.text_input(key="impurity_name_query").set_value("no such item").run()
    assert not app.exception
    assert "해당하는 항목이 없습니다" in _text(app)
    assert not app.dataframe
    assert len(app.get("download_button")) == 1


def test_unknown_origin_is_not_promoted_to_reaction_prediction(inventory):
    row = deepcopy(_find(inventory, "reference_name_linked"))
    row.update(origin_kind="unclassified_reference", identity_status="unclassified")
    row["structure"]["status"] = "unverified_stored_graph"
    frame = _list_frame([row])
    assert frame.iloc[0]["자료 구분"] == "출처 항목 · 동일성 미확정"
    assert frame.iloc[0]["구조 범위"] == "미검증 로컬 저장 구조"
    assert "반응" not in frame.iloc[0]["자료 구분"]


def test_download_preserves_study_and_source_provenance(inventory, monkeypatch):
    import streamlit as st
    captured = []
    real_download = st.download_button
    def capture(label, data, **kwargs):
        captured.append(json.loads(data))
        return real_download(label, data, **kwargs)
    monkeypatch.setattr(st, "download_button", capture)
    _start(inventory)
    assert captured == [inventory]
    row = _find(captured[0], "reference_name_linked")
    assert len(row["source_assertions"]) > 1
    assert all(study["source"]["locator"] for study in row["genotoxicity"]["studies"])
    assert row["impurity_exposure"] is None
