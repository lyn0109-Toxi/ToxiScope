"""NORA summaries keep source targets distinct from the parent assessment."""
import copy
import importlib
import json
from pathlib import Path
import re
from unittest.mock import patch

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

from nora.evidence import EvidenceAssertion, extract_document


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def _prefixed(app, widget, prefix):
    return next(item for item in getattr(app, widget) if str(item.key).startswith(prefix))


def _assess():
    app = AppTest.from_file(APP).run(timeout=45)
    assert not app.exception
    app.text_input(key="main_project_id").set_value("SYNTHETIC-NORA-DIGEST")
    app.number_input(key="main_daily_dose").set_value(500.0)
    app.selectbox(key="main_dosage_form").set_value("Injectable")
    app.text_input(key="structure_search_query").set_value("acetaminophen")
    app.button(key="sar_name_lookup").click().run(timeout=45)
    assert not app.exception
    app.button(key="structure_candidate_apply").click().run(timeout=45)
    assert not app.exception
    return app


def _downloads(monkeypatch):
    captured = {}
    module_original, bound_original = st.download_button, DeltaGenerator.download_button

    def record(data, file_name):
        if file_name and file_name.endswith((".json", ".txt")):
            captured[file_name] = data

    def module_button(label, data, file_name=None, *args, **kwargs):
        record(data, file_name)
        return module_original(label, data, file_name, *args, **kwargs)

    def bound_button(self, label, data, file_name=None, *args, **kwargs):
        record(data, file_name)
        return bound_original(self, label, data, file_name, *args, **kwargs)

    monkeypatch.setattr(st, "download_button", module_button)
    monkeypatch.setattr(DeltaGenerator, "download_button", bound_button)
    return captured


def _seed_side_work(app):
    app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
    app.number_input(key="be_simulation_runs").set_value(43)
    app.number_input(key="be_seed").set_value(271)
    app.button(key="be_calculate").click().run(timeout=45)
    assert not app.exception and app.session_state["be_result"] is not None
    saved = {
        "be_instance": app.session_state["be_result"],
        "be_result": copy.deepcopy(app.session_state["be_result"].to_dict()),
        "be_export": copy.deepcopy(app.session_state["be_export"]),
        "be_profile": app.session_state["be_profile"].copy(deep=True),
        "be_fingerprint": app.session_state["be_request_fingerprint"],
        "be_settings": copy.deepcopy(app.session_state["be_calculation_settings"]),
    }
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    app.button(key="sar_open_evidence_review").click().run(timeout=45)
    quote = '고객 원문 {preserved}: "context only" — 17.5 µg/mL'
    document = extract_document(quote.encode(), "synthetic-digest-context.txt")
    document.source_kind = "customer_evidence"
    assertion = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-NORA-DIGEST", category="AI model", field_path="ai_model.model_name",
        label_ko="고객 모델명", proposed_value="Synthetic digest context", value_type="str",
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=document.segments[0].location, source_excerpt=document.segments[0].text,
        source_segment_id=document.segments[0].segment_id, confidence=0.5,
        review_status="승인", evidence_kind="context", extracted_value="Synthetic digest context")
    app.session_state["ntr_docs"], app.session_state["ntr_assertions"] = [document], [assertion]
    app.run(timeout=45)
    _prefixed(app, "button", "ntr_evaluate:").click().run(timeout=45)
    assert not app.exception and app.session_state["ntr_review_export"]["result"] is not None
    saved.update(
        documents=[item.to_dict() for item in app.session_state["ntr_docs"]],
        assertions=[item.to_dict() for item in app.session_state["ntr_assertions"]],
        assertion_class=type(assertion),
        evaluation=copy.deepcopy(app.session_state["ntr_evaluation_state"]),
        review=copy.deepcopy(app.session_state["ntr_review_export"]),
    )
    app.radio(key="workspace").set_value("Strategy Dashboard").run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("구조 신호").run(timeout=45)
    assert not app.exception
    return saved


def _assert_side_work(app, saved):
    assert app.session_state["be_result"] is saved["be_instance"]
    assert app.session_state["be_result"].to_dict() == saved["be_result"]
    assert app.session_state["be_export"] == saved["be_export"]
    assert app.session_state["be_request_fingerprint"] == saved["be_fingerprint"]
    assert app.session_state["be_calculation_settings"] == saved["be_settings"]
    pd.testing.assert_frame_equal(app.session_state["be_profile"], saved["be_profile"])
    assert [item.to_dict() for item in app.session_state["ntr_docs"]] == saved["documents"]
    assert [item.to_dict() for item in app.session_state["ntr_assertions"]] == saved["assertions"]
    assert type(app.session_state["ntr_assertions"][0]) is saved["assertion_class"]
    assert app.session_state["ntr_evaluation_state"] == saved["evaluation"]
    assert app.session_state["ntr_review_export"] == saved["review"]


def _state(app, key, default=None):
    try:
        return app.session_state[key]
    except KeyError:
        return default


def _open_digest(app):
    button = _prefixed(app, "button", "nora_digest_open_")
    assert not button.disabled
    button.click().run(timeout=45)
    assert not app.exception
    export = app.session_state["nora_digest_export"]
    assert export["schema"] == "nora-digest-window-export.v1"
    assert export["digest"]["schema"] == "nora-evidence-digest.v1"
    assert export["digest"]["context"]["status"] == "bound"
    assert export["scope_fingerprint"] == app.session_state["nora_digest_active_context"]
    return export


def _close_digest(app):
    _prefixed(app, "button", "nora_digest_close_").click().run(timeout=45)
    assert not app.exception


def _targets(app):
    from core.substance_sources import make_source_targets
    return make_source_targets(app.text_input(key="compound_name_input").value,
        app.session_state["results"], app.session_state["impurity_inventory_export"])


def test_stale_project_name_graph_dose_or_form_excludes_active_digest_without_relabeling_the_saved_assessment():
    with patch("requests.sessions.Session.request", side_effect=AssertionError("A local digest must not query a provider")) as network:
        app = _assess()
        initial = copy.deepcopy(_open_digest(app))
        _close_digest(app)
        assessment = copy.deepcopy(app.session_state["results"])
        package = copy.deepcopy(app.session_state["evidence_package"])
        changes = (
            ("text_input", "main_project_id", "SYNTHETIC-OTHER-PROJECT"),
            ("text_input", "compound_name_input", "Different unverified display name"),
            ("text_area", "smiles", "CCO"),
            ("text_area", "smiles", "Oc1ccc(NC(C)=O)cc1"),  # Same graph, a different raw-input audit.
            ("number_input", "main_daily_dose", 250.0),
            ("selectbox", "main_dosage_form", "Oral solution"),
        )
        for widget_type, key, changed in changes:
            original = getattr(app, widget_type)(key=key).value
            getattr(app, widget_type)(key=key).set_value(changed).run(timeout=45)
            assert not app.exception
            assert _state(app, "nora_digest_export") is None
            assert _state(app, "nora_digest_active_context") is None
            stale = _prefixed(app, "button", "nora_digest_open_")
            assert stale.key == "nora_digest_open_stale" and stale.disabled
            assert not any(str(item.key).startswith("nora_digest_consent_") for item in app.checkbox)
            assert app.session_state["results"] == assessment
            assert app.session_state["evidence_package"] == package
            getattr(app, widget_type)(key=key).set_value(original).run(timeout=45)
            assert not app.exception
            restored = copy.deepcopy(_open_digest(app))
            assert restored["app_context"] == initial["app_context"]
            assert restored["scope_fingerprint"] == initial["scope_fingerprint"]
            assert restored["digest"] == initial["digest"]
            _close_digest(app)
        assert network.call_count == 0


def test_related_target_selection_and_locale_require_scoped_consent_and_preserve_parent_graph_and_cached_side_work():
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Selections must not query a provider")) as network:
        app = _assess()
        saved = _seed_side_work(app)
        app.segmented_control(key="structure_overlay_mode").set_value("작용기").run(timeout=45)
        app.selectbox(key="functional_group_selection").set_value("phenol").run(timeout=45)
        keys = ("results", "evidence_package", "structure_input_origin", "assessment_structure_origin",
                "structure_review_export", "evidence_export", "impurity_inventory_export", "pharmacopoeial_review_export")
        parent = {key: copy.deepcopy(app.session_state[key]) for key in keys}
        parent_name, parent_smiles = app.text_input(key="compound_name_input").value, app.text_area(key="smiles").value
        related = [target for target in _targets(app) if target["role"] == "related" and target["queryable"]]
        four_ap = next(target for target in related if target["canonical_smiles"] == "Nc1ccc(O)cc1")
        other = next(target for target in related if target["graph_fingerprint"] != four_ap["graph_fingerprint"])
        ui = importlib.import_module("presentation.nora_digest")
        with patch.object(ui, "lookup_substance_sources", side_effect=AssertionError("A button click is required")) as lookup:
            digest = copy.deepcopy(_open_digest(app))
            _prefixed(app, "selectbox", "nora_digest_substance_").set_value(four_ap["target_id"]).run(timeout=45)
            assert not app.exception
            assert _prefixed(app, "selectbox", "nora_digest_substance_").value == four_ap["target_id"]
            picker = _prefixed(app, "multiselect", "nora_digest_targets_")
            picker.set_value([four_ap["target_id"]]).run(timeout=45)
            assert not app.exception
            consent = _prefixed(app, "checkbox", "nora_digest_consent_")
            first_key = consent.key
            assert consent.value is False and _prefixed(app, "button", "nora_digest_fetch_").disabled
            consent.set_value(True).run(timeout=45)
            assert not app.exception and not _prefixed(app, "button", "nora_digest_fetch_").disabled
            _prefixed(app, "multiselect", "nora_digest_targets_").set_value([other["target_id"]]).run(timeout=45)
            assert not app.exception
            fresh = _prefixed(app, "checkbox", "nora_digest_consent_")
            assert fresh.key != first_key and fresh.value is False
            assert _prefixed(app, "button", "nora_digest_fetch_").disabled
            assert app.text_input(key="compound_name_input").value == parent_name
            assert app.text_area(key="smiles").value == parent_smiles
            assert app.selectbox(key="functional_group_selection").value == "phenol"
            assert {key: app.session_state[key] for key in keys} == parent
            _assert_side_work(app, saved)
            _close_digest(app)
            for locale, motion in (("en", False), ("ko", True)):
                app.radio(key="ui_language").set_value(locale)
                app.toggle(key="ui_motion_enabled").set_value(motion).run(timeout=45)
                assert not app.exception
                current = _open_digest(app)
                assert current == digest
                assert _prefixed(app, "selectbox", "nora_digest_substance_").value == four_ap["target_id"]
                assert app.selectbox(key="functional_group_selection").value == "phenol"
                assert {key: app.session_state[key] for key in keys} == parent
                _assert_side_work(app, saved)
                _close_digest(app)
            assert lookup.call_count == 0
        app.segmented_control(key="analysis_view").set_value("용출 비교").run(timeout=45)
        assert not app.exception
        _assert_side_work(app, saved)
        app.radio(key="workspace").set_value("Toxicity Evidence Review").run(timeout=45)
        assert not app.exception
        _assert_side_work(app, saved)
        assert network.call_count == 0


SOURCE_QUOTE = 'SYNTHETIC SOURCE ONLY: {preserved} "not an assay" — µg/mL'


class _Response:
    def __init__(self, url, payload):
        self.status_code, self.url = 200, url
        self.content = json.dumps(payload, ensure_ascii=False).encode()
        self.headers = {"Content-Type": "application/json", "Content-Length": str(len(self.content))}

    def iter_content(self, chunk_size):
        yield self.content

    def close(self):
        pass


class _SourceTransport:
    """Synthetic PubChem-shaped bytes passed through the real source parser."""
    def __init__(self, targets):
        cids = {"CC(=O)Nc1ccc(O)cc1": 1983, "Nc1ccc(O)cc1": 403}
        self.graphs = {cids[target["canonical_smiles"]]: target["canonical_smiles"] for target in targets}
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, "params": copy.deepcopy(kwargs.get("params")),
                           "data": copy.deepcopy(kwargs.get("data"))})
        assert url.startswith("https://pubchem.ncbi.nlm.nih.gov/")
        assert kwargs.get("allow_redirects") is False and kwargs.get("stream") is True
        if "/fastidentity/" in url:
            assert method == "POST"
            smiles = kwargs["data"]["smiles"]
            cid = next(cid for cid, graph in self.graphs.items() if graph == smiles)
            payload = {"IdentifierList": {"CID": [cid]}}
        elif "/property/" in url:
            match = re.search(r"/cid/([0-9]+)/property/", url)
            assert match is not None and method == "GET"
            cid = int(match[1])
            payload = {"PropertyTable": {"Properties": [{"CID": cid, "SMILES": self.graphs[cid],
                "IUPACName": f"SYNTHETIC identity descriptor for CID {cid}"}]}}
        else:
            match = re.search(r"/pug_view/data/compound/([0-9]+)/JSON", url)
            assert match is not None and method == "GET"
            cid, heading = int(match[1]), kwargs["params"]["heading"]
            assert cid in self.graphs
            payload = {"Record": {"RecordType": "CID", "RecordNumber": cid,
                "Reference": [{"ReferenceNumber": 1, "SourceName": "Synthetic cited source (not independently reviewed)",
                    "SourceID": f"SYNTHETIC-{cid}", "URL": "https://example.invalid/nora-synthetic-source",
                    "LicenseNote": "Synthetic fixture metadata only"}],
                "Section": [{"TOCHeading": heading, "Information": [{"Name": "Synthetic source quotation",
                    "ReferenceNumber": 1, "Value": {"StringWithMarkup": [{"String": SOURCE_QUOTE}]}}]}]}}
        return _Response(url, payload)


def _original(report, reference):
    prefix, pointer = reference.split("#/", 1)
    assert prefix == "originals"
    value = report["originals"]
    for token in pointer.split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        value = value[int(token)] if isinstance(value, list) else value[token]
    return value


def test_explicit_source_action_retrieves_only_selected_graphs_and_exports_exact_quotes_snapshots_and_source_pointers(monkeypatch):
    downloads = _downloads(monkeypatch)
    app = _assess()
    parent_package = copy.deepcopy(app.session_state["evidence_package"])
    targets = _targets(app)
    related = next(target for target in targets if target["role"] == "related" and target["canonical_smiles"] == "Nc1ccc(O)cc1")
    parent = next(target for target in targets if target["role"] == "parent")
    transport = _SourceTransport([parent, related])
    backend = importlib.import_module("core.substance_sources")
    ui = importlib.import_module("presentation.nora_digest")
    requests_per_target = 2 + len(backend._HEADINGS)
    expected_requests = requests_per_target * 2
    with patch("requests.sessions.Session.request", side_effect=transport) as http, \
            patch.object(ui, "lookup_substance_sources", wraps=backend.lookup_substance_sources) as lookup:
        _open_digest(app)
        _prefixed(app, "multiselect", "nora_digest_targets_").set_value([related["target_id"]]).run(timeout=45)
        assert not app.exception and lookup.call_count == http.call_count == 0
        consent = _prefixed(app, "checkbox", "nora_digest_consent_")
        assert consent.value is False and _prefixed(app, "button", "nora_digest_fetch_").disabled
        consent.set_value(True).run(timeout=45)
        assert not app.exception and lookup.call_count == http.call_count == 0
        downloads.clear()
        _prefixed(app, "button", "nora_digest_fetch_").click().run(timeout=45)
        assert not app.exception
        export = copy.deepcopy(app.session_state["nora_digest_export"])
        assert json.loads(downloads["nora-evidence-digest.json"]) == export
        assert lookup.call_count == 2 and http.call_count == expected_requests
        assert {call.args[0]["target_id"] for call in lookup.call_args_list} == {"parent", related["target_id"]}
        assert all(call.kwargs == {"allow_external": True} for call in lookup.call_args_list)
        assert {call["data"]["smiles"] for call in transport.calls if call["method"] == "POST"} == {
            parent["canonical_smiles"], related["canonical_smiles"]}
        assert all(call["data"] is None or set(call["data"]) == {"smiles"} for call in transport.calls)
        assert "SYNTHETIC-NORA-DIGEST" not in json.dumps(transport.calls, ensure_ascii=False)
        reports = export["source_reviews"]
        assert len(reports) == 2 and len(export["lookup_attempts"]) == 2
        for review in reports:
            target = next(target for target in targets if target["target_id"] == review["target"]["target_id"])
            assert backend.validate_source_review(review, target)
            assert review["status"] == "source_records_loaded" and review["binding"]["status"] == "matched"
            assert review["transmitted_query"] == {"type": "smiles", "value": target["canonical_smiles"]}
            assert len(review["provider_snapshots"]) == requests_per_target
            annotations = [record for record in review["records"] if record["kind"] == "pubchem_annotation"]
            assert len(annotations) == len(backend._HEADINGS)
            for record in annotations:
                assert record["value"] == SOURCE_QUOTE and record["original_source_reviewed"] is False
                assert record["scientific_validity_established"] is False
                reference = record["underlying_references"][0]
                assert reference["source_id"] == f"SYNTHETIC-{record['cid']}"
                assert reference["url"] == "https://example.invalid/nora-synthetic-source"
                assert reference["original_source_reviewed"] is False
            assert all(link["retrieval_status"] == "not_retrieved" for link in review["discovery_links"])
        digest = export["digest"]
        assert digest["originals"]["source_reviews"] == reports
        assert digest["counts"]["external_records"] == sum(len(review["records"]) for review in reports)
        assert digest["counts"]["discovery_links"] == sum(len(review["discovery_links"]) for review in reports)
        ledger = {source["id"]: source for source in digest["sources"]}
        for substance in digest["substances"]:
            story = substance["narrative"]
            assert story["lead"]["ko"].startswith("이 성분은")
            assert story["lead"]["en"].startswith("This ingredient")
            assert set(story["source_ids"]) <= ledger.keys()
            for section in story["sections"].values():
                for item in section["items"]:
                    assert set(item["source_ids"]) <= ledger.keys()
                    assert _original(digest, item["original_ref"])
        parent_story = next(row["narrative"] for row in digest["substances"] if row["id"] == "parent")
        reference_use = next(item for item in parent_story["sections"]["uses"]["items"]
                             if item["claim_scope"] == "curated_reference_label_use")
        # This fixture's project is Injectable; the oral reference label stays
        # explicitly product-scoped rather than inheriting the project route.
        assert reference_use["conditions"]["route"] == "oral"
        assert export["app_context"]["dosage_form"] == "Injectable"
        related_story = next(row["narrative"] for row in digest["substances"]
                             if row["id"] == related["target_id"])
        assert not any(item.get("claim_scope") == "curated_reference_label_use"
                       for item in related_story["sections"]["uses"]["items"])
        for source in ledger.values():
            if source["source_kind"].startswith("external_"):
                assert source["state"] == "loaded"
                assert all(_original(digest, reference) == source["record"] for reference in source["original_refs"])
        facts = [fact for substance in digest["substances"] for fact in substance["external_facts"]]
        assert facts and any(fact["value"] == SOURCE_QUOTE for fact in facts)
        for fact in facts:
            assert set(fact["source_ids"]) <= ledger.keys()
            assert _original(digest, fact["original_ref"])["value"] == fact["value"]
        assert app.session_state["evidence_package"] == parent_package
        saved_bytes = downloads["nora-evidence-digest.json"]
        _close_digest(app)
        app.radio(key="ui_language").set_value("en").run(timeout=45)
        downloads.clear()
        assert _open_digest(app) == export
        assert downloads["nora-evidence-digest.json"] == saved_bytes
        assert lookup.call_count == 2 and http.call_count == expected_requests
        # A failed explicit refresh must replace stale fetched facts, retaining
        # the failed attempt as a retrieval issue rather than a negative result.
        _prefixed(app, "multiselect", "nora_digest_targets_").set_value([related["target_id"]]).run(timeout=45)
        _prefixed(app, "checkbox", "nora_digest_consent_").set_value(True).run(timeout=45)
        lookup.side_effect = RuntimeError("SYNTHETIC provider outage")
        _prefixed(app, "button", "nora_digest_fetch_").click().run(timeout=45)
        assert not app.exception
        failed = app.session_state["nora_digest_export"]
        assert lookup.call_count == 4
        assert failed["source_reviews"] == [] and failed["digest"]["counts"]["external_records"] == 0
        assert len(failed["ui_errors"]) == 2
        assert all(attempt["status"] == "lookup_error" for attempt in failed["lookup_attempts"][-2:])
        assert failed["digest"]["counts"]["study_records"] == digest["counts"]["study_records"]
        assert app.session_state["evidence_package"] == parent_package
        assert http.call_count == expected_requests


def test_foreign_or_relabelled_cached_source_review_is_withheld_even_under_the_current_parent_cache_key():
    app = _assess()
    targets = _targets(app)
    parent = next(target for target in targets if target["role"] == "parent")
    related = next(target for target in targets if target["role"] == "related" and target["canonical_smiles"] == "Nc1ccc(O)cc1")
    backend = importlib.import_module("core.substance_sources")
    with patch("requests.sessions.Session.request", side_effect=_SourceTransport([related])):
        foreign = backend.lookup_substance_sources(related, allow_external=True)
    assert backend.validate_source_review(foreign, related)
    assert foreign["records"] and foreign["binding"]["matched_cids"] == [403]
    forged = copy.deepcopy(foreign)
    forged["target"] = copy.deepcopy(parent)
    forged["target_fingerprint"] = parent["target_fingerprint"]
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Cache validation must be offline")) as network:
        initial = copy.deepcopy(_open_digest(app))
        _close_digest(app)
        context = initial["scope_fingerprint"]
        for candidate in (foreign, forged):
            assert not backend.validate_source_review(candidate, parent)
            state = app.session_state["nora_digest_workspaces"][context]
            state["reviews"][parent["target_fingerprint"]] = copy.deepcopy(candidate)
            report = _open_digest(app)
            assert report["source_reviews"] == []
            assert report["digest"]["counts"]["external_records"] == 0
            assert report["lookup_attempts"] == []
            assert any("제외했습니다" in item.value or "was excluded" in item.value for item in app.warning)
            assert "SYNTHETIC SOURCE ONLY:" not in json.dumps(report["digest"], ensure_ascii=False)
            assert app.session_state["nora_digest_workspaces"][context]["reviews"][parent["target_fingerprint"]] == candidate
            _close_digest(app)
        assert network.call_count == 0
