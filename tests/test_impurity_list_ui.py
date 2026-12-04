"""Impurity views retain source occurrences, study scope and parent state."""
import base64
from collections import Counter
import copy
from html.parser import HTMLParser
import importlib
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pandas as pd
import pytest
from rdkit import Chem
from rdkit.Chem import rdMolDescriptors
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.impurities import SCHEMA
from nora.evidence import EvidenceAssertion, extract_document


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
APAP = "CC(=O)Nc1ccc(O)cc1"
ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
CAFFEINE = "Cn1c(=O)c2c(ncn2C)n(C)c1=O"
TELMISARTAN = "CCCc1nc2c(C)cc(-c3nc4ccccc4n3C)cc2n1Cc1ccc(-c2ccccc2C(=O)O)cc1"


class _VisualMarkup(HTMLParser):
    def __init__(self, payloads):
        super().__init__(convert_charrefs=True)
        self.nodes: list[dict[str, Any]] = []
        self.stack: list[dict[str, Any]] = []
        for payload in payloads:
            self.feed(payload)
            self.stack.clear()

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "text": [], "images": [], "descendants": []}
        self.nodes.append(node)
        for ancestor in self.stack:
            ancestor["descendants"].append(node)
            if tag == "img":
                ancestor["images"].append(node["attrs"])
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        for node in self.stack:
            node["text"].append(data)


def _nodes(app, class_name):
    markup = _VisualMarkup([item.proto.body for item in app.get("html")])
    return [node for node in markup.nodes if class_name in (node["attrs"].get("class") or "").split()]


def _node_text(node):
    return " ".join(" ".join(node["text"]).split())


def _cards(app):
    nodes = _nodes(app, "tg-impurity-card")
    identifiers = [node["attrs"].get("data-row-id") for node in nodes]
    assert all(isinstance(identifier, str) and identifier for identifier in identifiers)
    assert len(identifiers) == len(set(identifiers))
    return dict(zip(identifiers, nodes))


def _assay_cards(app):
    nodes = _nodes(app, "tg-assay-card")
    identifiers = [node["attrs"].get("data-study-id") for node in nodes]
    assert all(isinstance(identifier, str) and identifier for identifier in identifiers)
    assert len(identifiers) == len(set(identifiers))
    return dict(zip(identifiers, nodes))


def _molecular_images(card):
    return [image for image in card["images"] if image.get("data-structure-depiction") == "true"]


def _card_number(card):
    return _node_text(next(node for node in card["descendants"]
                           if "tg-card-number" in (node["attrs"].get("class") or "").split()))


def _assess(name="acetaminophen", smiles=APAP, *, app=None):
    app = AppTest.from_file(APP).run(timeout=45) if app is None else app
    assert not app.exception
    next(item for item in app.text_input if item.label == "Project ID").set_value("SYNTHETIC-IMPURITY-LIST")
    next(item for item in app.number_input if item.label == "Daily Dose (mg/day)").set_value(500.0)
    next(item for item in app.selectbox if item.label == "Dosage Form").set_value("Injectable")
    app.text_input(key="compound_name_input").set_value(name)
    app.text_area(key="smiles").set_value(smiles)
    next(button for button in app.button if button.label == "구조 신호 분석").click().run(timeout=45)
    assert not app.exception
    return app


def _inventory(app):
    report = app.session_state["impurity_inventory_export"]
    assert report["schema"] == SCHEMA
    return report


def _picker(app, prefix="impurity_row:"):
    return next(item for item in app.selectbox if str(item.key).startswith(prefix))


def _select(app, row):
    if app.selectbox(key="impurity_origin_filter").value != "__all_impurity_origins__":
        app.selectbox(key="impurity_origin_filter").set_value("__all_impurity_origins__").run(timeout=45)
    if app.text_input(key="impurity_name_query").value:
        app.text_input(key="impurity_name_query").set_value("").run(timeout=45)
    _picker(app).set_value(row["row_id"]).run(timeout=45)
    assert not app.exception and _picker(app).value == row["row_id"]
    assert [identifier for identifier, card in _cards(app).items()
            if card["attrs"].get("data-selected") == "true"] == [row["row_id"]]


def _frame(app):
    return next(item.value for item in app.dataframe if "이름·출처 표기" in item.value.columns)


def _study_frame(app):
    return next(item.value for item in app.dataframe if "시험 기록 ID" in item.value.columns)


def _text(app):
    native = "\n".join(str(item.value) for group in
                       (app.markdown, app.caption, app.warning, app.info, app.error) for item in group)
    return native + "\n" + "\n".join(_node_text(node) for name in
        ("tg-impurity-card", "tg-assay-card", "tg-evidence-facts") for node in _nodes(app, name))


def _download(download, key):
    return next(call.args[1] for call in reversed(download.call_args_list) if call.kwargs.get("key") == key)


def _svg_description(svg):
    description = ET.fromstring(svg).find("{http://www.w3.org/2000/svg}desc")
    assert description is not None and description.text is not None
    return description.text


def _detail_svg(app, row):
    component = importlib.import_module("presentation.impurity_list")
    real = component._depiction
    captured = []

    def capture(record, **kwargs):
        svg = real(record, **kwargs)
        captured.append((record["row_id"], svg))
        return svg

    with patch.object(component, "_depiction", side_effect=capture):
        _select(app, row)
    return next(svg for identifier, svg in reversed(captured) if identifier == row["row_id"])


def _unknown(row):
    assert row["structure"]["canonical_smiles"] is None
    assert row["rule_assessment"] is None and row["genotoxicity"]["studies"] == []
    assert row["genotoxicity"]["overall_genotoxicity_conclusion"] is None
    assert row["genotoxicity"]["ich_m7_class"] is None
    assert row["customer_sample_status"] == "not_assessed" and row["impurity_exposure"] is None


def _saved_side_work(app):
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
    next(button for button in app.button if button.label == "Calculate f2 and simulation").click().run(timeout=45)
    assert not app.exception
    be = app.session_state["be_result"]
    saved = {"be": be, "be_payload": copy.deepcopy(be.to_dict()), "be_export": copy.deepcopy(app.session_state["be_export"])}
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    app.button(key="sar_open_evidence_review").click().run(timeout=45)
    document = extract_document(b"Synthetic impurity-view model context.", "synthetic-impurity-view.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-IMPURITY-VIEW", category="AI model", field_path="ai_model.model_name",
        label_ko="Synthetic model context", proposed_value="Synthetic model context", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5,
        review_status="승인", evidence_kind="context", extracted_value="Synthetic model context",
    )
    app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
    app.run(timeout=45)
    next(button for button in app.button if button.label == "Review evidence gaps").click().run(timeout=45)
    assert not app.exception and app.session_state["ntr_review_export"]["result"] is not None
    saved.update(documents=[item.to_dict() for item in app.session_state["ntr_docs"]],
                 assertions=[item.to_dict() for item in app.session_state["ntr_assertions"]],
                 evaluation=copy.deepcopy(app.session_state["ntr_evaluation_state"]),
                 review=copy.deepcopy(app.session_state["ntr_review_export"]))
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    assert not app.exception
    return saved


def test_apap_list_preserves_every_source_occurrence_while_grouping_only_explicit_named_reference_graphs():
    app = _assess()
    report = _inventory(app)
    rows = report["rows"]
    official = [row for row in rows if row["origin_kind"] in {"official_reference", "official_identity_candidate"}]
    source_records = app.session_state["pharmacopoeial_review_export"]["records"]
    expected = Counter((record["record_id"], index, item["designation"])
                       for record in source_records for index, item in enumerate(record["impurities"]))
    actual = Counter((raw["record_id"], raw["item_index"], raw["item"]["designation"])
                     for row in official for raw in row["raw_source_records"])
    assert actual == expected
    four_ap = next(row for row in rows if row["name"] == "4-Aminophenol")
    assert four_ap["identity_status"] == "reference_name_linked"
    assert {source["record_id"] for source in four_ap["source_assertions"]} == {
        "usp-apap-227", "usp-apap-api", "usp-apap-tablets"}
    assert len({source["occurrence_id"] for source in four_ap["source_assertions"]}) == 3
    assert {source["scope"]["material"] for source in four_ap["source_assertions"]} == {"drug_substance", "drug_product"}
    assert len({row["row_id"] for row in rows}) == len(rows)
    cards = _cards(app)
    assert set(cards) == {row["row_id"] for row in rows}
    assert len(_frame(app)) == len(rows)  # The collapsed provenance audit remains complete.
    assert any(item.label == "목록 전체 표 · 출처·구조 범위" and not item.proto.expanded for item in app.expander)
    for row in rows:
        card = cards[row["row_id"]]
        assert card["attrs"]["data-identity-status"] == row["identity_status"]
        assert card["attrs"]["data-structure-status"] == row["structure"]["status"]
        assert row["name"] in _node_text(card)
        images = _molecular_images(card)
        if row["structure"]["canonical_smiles"]:
            assert len(images) == 1 and images[0].get("alt")
            image = images[0]["src"]
            assert image.startswith("data:image/svg+xml;base64,")
            svg = base64.b64decode(image.split(",", 1)[1], validate=True).decode()
            assert "Isomeric SMILES: " + row["structure"]["canonical_smiles"] + "." in _svg_description(svg)
        else:
            assert images == []
    assert report["completeness"] == "not_established" and report["customer_sample_status"] == "not_assessed"
    assert "동일 물질·독립 연구의 수를 뜻하지 않음" in _text(app)


def test_bp_and_edqm_k_remain_distinct_unknown_items_and_usp_j_is_only_an_exact_source_identity_candidate():
    app = _assess()
    rows = _inventory(app)["rows"]
    ep_k = next(row for row in rows if any(source["record_id"] == "edqm-apap-k" for source in row["source_assertions"]))
    bp_k = next(row for row in rows if any(source["record_id"] == "bp-apap-tablets-example" for source in row["source_assertions"]))
    assert ep_k["row_id"] != bp_k["row_id"]
    for row in (ep_k, bp_k):
        _unknown(row)
        assert _detail_svg(app, row) is None
        assert _molecular_images(_cards(app)[row["row_id"]]) == []
        assert "구조 미표시" in _node_text(_cards(app)[row["row_id"]])
        assert not any(str(item.key).startswith("impurity_study:") for item in app.selectbox)
        assert "문자·이름만으로 구조를 추정하지 않습니다" in _text(app)
        assert "자료 공백을 음성 또는 안전으로 해석하지 않습니다" in _text(app)
    usp_j = next(row for row in rows if "USP Acetaminophen Related Compound J RS" in row["raw_designations"])
    ep_j = next(row for row in rows if any(source["record_id"] == "edqm-apap-j" for source in row["source_assertions"]))
    assert usp_j["row_id"] != ep_j["row_id"] and usp_j["identity_status"] == "source_linked_candidate"
    assert usp_j["structure"]["status"] == "candidate_reference"
    candidate = usp_j["identity_candidate"]
    assert candidate["identity_verified"] is False and candidate["identity_source"]["full_source_accessed"] is False
    assert candidate["identity_source"]["access_scope"] == "official_search_index_metadata"
    assert usp_j["raw_source_records"][0]["item"]["chemical_identity"] is None
    _unknown(ep_j)
    _select(app, usp_j)
    assert "공식 검색 색인 표기와 별도 참고 구조의 연결 후보" in _text(app)
    assert any(item.proto.url == candidate["identity_source"]["url"] for item in app.get("link_button"))


@pytest.mark.parametrize("parent,smiles,chemical", [
    ("acetaminophen", APAP, "4-aminophenol"),
    ("aspirin", ASPIRIN, "salicylic-acid"),
    ("caffeine", CAFFEINE, "theophylline"),
])
def test_named_reference_graphs_show_individual_external_studies_separately_from_rules_without_an_overall_verdict(parent, smiles, chemical):
    app = _assess(parent, smiles)
    before = copy.deepcopy(app.session_state["results"])
    row = next(row for row in _inventory(app)["rows"]
               if (row["genotoxicity"].get("chemical_reference") or {}).get("chemical_id") == chemical)
    svg = _detail_svg(app, row)
    assert "Isomeric SMILES: " + row["structure"]["canonical_smiles"] + "." in _svg_description(svg)
    assert row["structure"]["canonical_smiles"] != before["canonical_smiles"]
    evidence = row["genotoxicity"]
    assert evidence["coverage_status"] == "source_records_loaded"
    assert evidence["canonical_smiles"] == row["structure"]["canonical_smiles"]
    assert evidence["graph_fingerprint"] == row["structure"]["graph_fingerprint"]
    assert {study["reported_result"] for study in evidence["studies"]} >= {"positive", "negative"}
    frame = _study_frame(app)
    columns = list(frame.columns)
    result_index = columns.index("보고 결과")
    assert columns[result_index + 1:result_index + 3] == ["보고 요약", "보고자의 조건·평가"]
    assert set(frame["시험 기록 ID"]) == {study["study_id"] for study in evidence["studies"]}
    assert set(frame["보고 결과"]) >= {"보고상 양성", "보고상 음성"}
    tiles = _assay_cards(app)
    assert set(tiles) == {study["study_id"] for study in evidence["studies"]}
    assert any(item.label == "시험 기록 전체 표 · 조건·원문 위치" and not item.proto.expanded for item in app.expander)
    for study in evidence["studies"]:
        tile = tiles[study["study_id"]]
        assert tile["attrs"]["data-reported-result"] == study["reported_result"]
        assert tile["attrs"]["data-source-group-id"] == study["source_group_id"]
        assert tile["attrs"]["data-endpoint"] == study["endpoint"]
        assert tile["attrs"]["data-reporter-qualification"] == (study["reporter_qualification"] or "")
        tile_text = _node_text(tile)
        assert {"positive": "보고상 양성", "negative": "보고상 음성", "equivocal": "보고상 불명확"}[study["reported_result"]] in tile_text
        assert study["assay"] in tile_text and study["result_summary"] in tile_text
        assert study["test_system"] in tile_text
        if study["dose_text"]:
            assert study["dose_text"] in tile_text
        if study["exposure_time"]:
            assert study["exposure_time"] in tile_text
        if study["reporter_qualification"]:
            assert "보고자의 조건·평가" in tile_text
        displayed = frame.loc[frame["시험 기록 ID"] == study["study_id"]].iloc[0]
        assert displayed["시험계"] == study["test_system"]
        assert displayed["원문 위치"] == study["source"]["locator"]
        assert displayed["보고 요약"] == study["result_summary"]
        assert displayed["보고자의 조건·평가"] == (study["reporter_qualification"] or "미기록")
        _picker(app, "impurity_study:").set_value(study["study_id"]).run(timeout=45)
        assert not app.exception
        assert any(item.proto.url == study["source"]["url"] for item in app.get("link_button"))
        assert study["source"]["original_study_reviewed"] is False
        assert study["test_article"]["cas"] == evidence["chemical_reference"]["cas"]
    assert evidence["overall_genotoxicity_conclusion"] is evidence["ich_m7_class"] is evidence["acceptable_intake"] is None
    assert evidence["customer_sample_observation"] == "not_assessed"
    assert all(str(item.value).casefold() not in {"safe", "low risk", "ich m7 class 5", "안전", "안전 확인"} for item in app.metric)
    rule = row["rule_assessment"]
    assert rule["canonical_smiles"] == row["structure"]["canonical_smiles"]
    assert rule["class"] == "Not assigned (expert review required)" and rule["impurity_exposure"] is None
    assert "ttc_info" not in rule and rule["rule_atom_audit"]["status"] == "passed"
    assert any("별도 규칙 스크리닝" in item.label for item in app.expander)
    assert app.session_state["results"] == before
    assert not app.success


def test_caffeine_dimethyl_isomers_do_not_borrow_theophylline_studies():
    app = _assess("caffeine", CAFFEINE)
    rows = _inventory(app)["rows"]
    theophylline = next(row for row in rows if (row["genotoxicity"].get("chemical_reference") or {}).get("chemical_id") == "theophylline")
    candidate = next(row for row in rows if "USP Caffeine Related Compound D RS" in row["raw_designations"])
    left, right = (row["structure"]["canonical_smiles"] for row in (theophylline, candidate))
    assert left != right
    assert rdMolDescriptors.CalcMolFormula(Chem.MolFromSmiles(left)) == rdMolDescriptors.CalcMolFormula(Chem.MolFromSmiles(right))
    assert theophylline["row_id"] != candidate["row_id"]
    assert candidate["identity_status"] == "source_linked_candidate"
    assert candidate["genotoxicity"]["coverage_status"] == "not_loaded"
    assert candidate["genotoxicity"]["chemical_reference"] is None and candidate["genotoxicity"]["studies"] == []
    _select(app, candidate)
    assert not any(str(item.key).startswith("impurity_study:") for item in app.selectbox)
    assert "음성 의미 아님" in _text(app)


def test_telmisartan_codes_and_reference_materials_do_not_invent_structures_or_study_results():
    app = _assess("telmisartan", TELMISARTAN)
    rows = _inventory(app)["rows"]
    assert rows
    official = [row for row in rows if row["origin_kind"] == "official_reference"]
    materials = [row for row in official if row["record_kind"] == "reference_material"]
    assert materials
    for row in official:
        _unknown(row)
        assert _molecular_images(_cards(app)[row["row_id"]]) == []
    assert all(pd.isna(displayed["구조"]) for row, (_, displayed) in zip(rows, _frame(app).iterrows())
               if row["origin_kind"] == "official_reference")
    for row in rows:
        if row["origin_kind"] == "legacy_local_reference" and row["structure"]["canonical_smiles"]:
            assert row["identity_status"] == "legacy_unverified"
            assert row["structure"]["status"] == "unverified_stored_graph"
            assert row["genotoxicity"]["studies"] == []
    assert _detail_svg(app, materials[0]) is None
    assert "불순물 구조의 규칙 스크리닝 기록 미확인" in _text(app)


def test_mismatched_parent_withholds_official_impurity_rows_without_claiming_absence():
    app = _assess("acetaminophen", "CCO")
    report = _inventory(app)
    assert report["official_sources_bound"] is False and report["rows"] == []
    assert report["parent_context"]["parent_binding"]["status"] == "mismatch"
    assert app.session_state["pharmacopoeial_review_export"]["name_candidate_records"]
    assert not any(str(item.key).startswith("impurity_row:") for item in app.selectbox)
    assert "불순물 부재나 유전독성 음성을 뜻하지 않습니다" in _text(app)


def test_known_legacy_bromine_name_graph_conflict_is_quarantined_with_the_raw_assertion_preserved():
    app = _assess("Brivaracetam", "CCCC1CN(C(=O)C1)C(C(N)=O)CC")
    row = next(row for row in _inventory(app)["rows"] if row["name"] == "2-Bromobutyryl chloride")
    assert row["identity_status"] == "identity_conflict"
    assert row["structure"]["status"] == "withheld_identity_conflict"
    _unknown(row)
    assert row["genotoxicity"]["coverage_status"] == "identity_conflict"
    assert row["raw_source_records"][0]["smiles"] == "CCCC(=O)Cl"
    assert _detail_svg(app, row) is None
    assert "명칭에 bromine이 있지만 저장 그래프에는 Br 원자가 없습니다" in _text(app)


def test_visual_cards_withhold_a_misbound_graph_and_its_assay_tiles_without_rewriting_raw_evidence():
    parent = _assess()
    report = copy.deepcopy(_inventory(parent))
    row = next(row for row in report["rows"] if row["name"] == "4-Aminophenol")
    assert row["genotoxicity"]["studies"]
    row["structure"]["graph_fingerprint"] = parent.session_state["results"]["structure_audit"]["graph_fingerprint"]
    assert row["structure"]["graph_fingerprint"] != row["structure"]["audit"]["graph_fingerprint"]
    original = copy.deepcopy(report)
    component = AppTest.from_string("""
import streamlit as st
from presentation.impurity_list import render_impurity_inventory
render_impurity_inventory(st.session_state['inventory'])
""")
    component.session_state["inventory"] = report
    with patch("streamlit.download_button", wraps=st.download_button) as download:
        component.run(timeout=45)
        _select(component, row)
    card = _cards(component)[row["row_id"]]
    assert _molecular_images(card) == []
    assert "구조 미표시" in _node_text(card) and "연결 미확인" in _node_text(card)
    assert _assay_cards(component) == {}
    assert not any(str(item.key).startswith("impurity_study:") for item in component.selectbox)
    assert component.session_state["inventory"] == original
    assert json.loads(_download(download, "impurities_inventory_download")) == original


def test_prediction_rows_remain_unobserved_hypotheses_without_parent_dose_or_ttc_as_impurity_exposure():
    app = _assess("Synthetic ester runtime fixture", "CC(=O)OCC")
    report = _inventory(app)
    predictions = [row for row in report["rows"] if row["origin_kind"] == "reaction_prediction"]
    assert predictions and report["parent_dose_is_impurity_exposure"] is False
    assert len(_picker(app).options) == len(set(_picker(app).options))
    assert _frame(app)["번호"].is_unique
    cards = _cards(app)
    numbers = [_card_number(cards[row["row_id"]]) for row in predictions]
    assert len(numbers) == len(set(numbers))
    assert numbers == [label.split(" · ", 1)[0] for label in _picker(app).options]
    for row in predictions:
        assert row["formation_status"] == "not_established" and row["customer_sample_status"] == "not_assessed"
        assert row["impurity_exposure"] is None
        assert row["source_assertions"][0]["role"] == "hypothesis"
        assert row["raw_source_records"][0]["is_observed_evidence"] is False
        assert row["rule_assessment"]["impurity_exposure"] is None and "ttc_info" not in row["rule_assessment"]
    assert app.session_state["results"]["ttc_info"]["daily_dose_mg"] == 500.0
    svg = _detail_svg(app, predictions[0])
    assert "Isomeric SMILES: " + predictions[0]["structure"]["canonical_smiles"] + "." in _svg_description(svg)
    assert "고객 시료의 불순물 존재·생성·노출량" in _text(app)


def test_parent_switch_changes_row_and_study_selectors_and_never_reuses_the_previous_chemical_studies():
    app = _assess()
    four_ap = next(row for row in _inventory(app)["rows"] if row["name"] == "4-Aminophenol")
    _select(app, four_ap)
    old_row_key, old_study_key = _picker(app).key, _picker(app, "impurity_study:").key
    _assess("aspirin", ASPIRIN, app=app)
    sa = next(row for row in _inventory(app)["rows"] if row["name"] == "Salicylic Acid")
    _select(app, sa)
    assert _picker(app).key != old_row_key and _picker(app, "impurity_study:").key != old_study_key
    assert set(_study_frame(app)["시험 기록 ID"]) == {study["study_id"] for study in sa["genotoxicity"]["studies"]}
    assert all(study["test_article"]["cas"] == "69-72-7" for study in sa["genotoxicity"]["studies"])


def test_individual_impurity_and_study_selection_preserves_parent_sar_groups_approved_ntr_and_numeric_be_work():
    app = _assess()
    saved = _saved_side_work(app)
    assessment = copy.deepcopy(app.session_state["results"])
    package = copy.deepcopy(app.session_state["evidence_package"])
    groups = copy.deepcopy(app.session_state["structure_review_export"]["functional_groups"])
    report = copy.deepcopy(_inventory(app))
    four_ap = next(row for row in report["rows"] if row["name"] == "4-Aminophenol")
    unresolved = next(row for row in report["rows"] if row["identity_status"] == "unresolved_source_item")
    candidate = next(row for row in report["rows"] if row["identity_status"] == "source_linked_candidate")
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Viewing rows must not transmit project data")) as network:
        for row in (unresolved, candidate, four_ap):
            _select(app, row)
        _picker(app, "impurity_study:").set_value(four_ap["genotoxicity"]["studies"][-1]["study_id"]).run(timeout=45)
        app.selectbox(key="impurity_origin_filter").set_value("official_identity_candidate").run(timeout=45)
        app.text_input(key="impurity_name_query").set_value("hydroxyphenyl").run(timeout=45)
        _select(app, four_ap)
        assert network.call_count == 0
    assert app.text_area(key="smiles").value == APAP
    assert app.text_input(key="compound_name_input").value == "acetaminophen"
    assert next(item for item in app.number_input if item.label == "Daily Dose (mg/day)").value == 500.0
    assert app.session_state["results"] == assessment and app.session_state["evidence_package"] == package
    assert app.session_state["structure_review_export"]["functional_groups"] == groups
    assert _inventory(app) == report
    assert app.session_state["be_result"] is saved["be"] and saved["be"].to_dict() == saved["be_payload"]
    assert app.session_state["be_export"] == saved["be_export"]
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == saved["documents"]
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == saved["assertions"]
    assert app.session_state["ntr_evaluation_state"] == saved["evaluation"]
    app.button(key="sar_open_evidence_review").click().run(timeout=45)
    assert not app.exception and app.session_state["ntr_review_export"] == saved["review"]


def test_json_and_narrative_exports_keep_all_row_provenance_and_parent_scope_while_regenerating_cached_claims():
    app = _assess()
    stored = copy.deepcopy(app.session_state["evidence_package"])
    stored["impurity_inventory"]["rows"][0]["formation_status"] = "UNSUPPORTED_STORED_CLAIM"
    app.session_state["evidence_package"] = copy.deepcopy(stored)
    with patch("streamlit.download_button", wraps=st.download_button) as download:
        app.run(timeout=45)
    assert not app.exception
    report = _inventory(app)
    assert json.loads(_download(download, "impurities_inventory_download")) == report
    review = json.loads(_download(download, "structure_review_download"))
    assert review["impurity_inventory"] == report and review["context"]["daily_dose_mg"] == 500.0
    assert report["parent_context"]["input"]["dosage_form"] == "Injectable"
    exported = app.session_state["evidence_export"]
    assert exported["impurity_inventory"] == report
    assert exported["stored_impurity_inventory"] == stored["impurity_inventory"]
    assert app.session_state["evidence_package"] == stored
    assert all(row["formation_status"] == "not_established" for row in report["rows"])
    narrative = next(item.value for item in app.text_area if item.label == "Narrative Preview")
    assert narrative == exported["narrative"]
    assert all(row["row_id"] in narrative for row in report["rows"])
    assert all(source["url"] in narrative for row in report["rows"] for source in row["source_assertions"] if source["url"])
    assert all(study["source"]["url"] in narrative for row in report["rows"] for study in row["genotoxicity"]["studies"])
