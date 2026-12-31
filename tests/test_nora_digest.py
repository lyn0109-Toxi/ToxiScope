"""Traceable compression keeps source scope, uncertainty and original records."""
from copy import deepcopy
import hashlib
import json
from unittest.mock import patch

import pytest

from core import nora_digest as digest, substance_sources
from core.impurities import build_impurity_inventory
from core.pharmacopoeia import build_pharmacopoeial_review
from core.qsar import assess_mutagenicity
from core.substance_sources import make_source_targets


APAP = "CC(=O)Nc1ccc(O)cc1"
CAFFEINE = "Cn1c(=O)c2c(ncn2C)n(C)c1=O"


def inputs(name="Acetaminophen", smiles=APAP, products=None):
    assessment = assess_mutagenicity(smiles, compound_name=name, daily_dose_mg=500)
    review = build_pharmacopoeial_review(name, smiles, dosage_form="Injectable")
    return assessment, build_impurity_inventory(review, products)


def rehash(inventory):
    payload = {"parent_context": inventory["parent_context"], "rows": inventory["rows"]}
    inventory["inventory_fingerprint"] = hashlib.sha256(json.dumps((payload,), ensure_ascii=True,
        sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()[:24]


def substance(report, name):
    return next(item for item in report["substances"] if item["name"] == name)


def facts(report):
    return [*report["summary_points"], *report["review_queue"],
        *(fact for row in report["substances"] for fact in [*row["summary_points"], *row["external_facts"]])]


def original(report, pointer):
    assert pointer.startswith("originals#/")
    value = report["originals"]
    for part in pointer.split("#/", 1)[1].split("/"):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def test_apap_digest_is_deterministic_detached_bilingual_and_resolves_every_fact_and_source():
    assessment, inventory = inputs()
    before = deepcopy((assessment, inventory))
    with patch("requests.sessions.Session.request", side_effect=AssertionError("A digest must stay offline")) as network:
        report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
        assert report == digest.build_nora_digest("Acetaminophen", assessment, inventory)
        assert network.call_count == 0
    assert (assessment, inventory) == before
    assert report["schema"] == "nora-evidence-digest.v1"
    assert report["context"]["inventory_status"] == "bound"
    assert report["context"]["material_identity_verified"] is False
    assert report["method"]["trained_model_used"] is False
    assert report["method"]["external_language_model_used"] is False
    assert report["method"]["scientific_validation_established"] is False
    assert report["counts"]["substances_displayed"] == 9
    assert report["counts"]["study_records"] == 5
    ledger = {entry["id"]: entry for entry in report["sources"]}
    for fact in facts(report):
        assert set(fact["text"]) == {"ko", "en"}
        assert fact["source_ids"] and all(identifier in ledger for identifier in fact["source_ids"])
        if fact["original_ref"]:
            original(report, fact["original_ref"])
    for entry in report["sources"]:
        for pointer in entry["original_refs"]:
            if pointer.startswith("originals#/"):
                original(report, pointer)
    report["originals"]["inventory"]["rows"][0]["name"] = "mutated export"
    assert inventory == before[1]


def test_qualified_positive_negative_endpoints_survive_without_a_vote_or_formal_conflict():
    assessment, inventory = inputs()
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    row = substance(report, "4-Aminophenol")
    studies = {study["study_id"]: study for study in row["studies"]}
    assert len(studies) == 5 and {study["reported_result"] for study in studies.values()} == {"positive", "negative"}
    compressed = next(fact for fact in row["summary_points"] if fact.get("endpoint") == "chromosomal_aberration")
    assert "without S9" in compressed["text"]["en"] and "unclear" in compressed["text"]["en"]
    assert compressed["quoted_summary"] == studies["4ap-nihs-chl-aberration"]["result_summary"]
    assert compressed["conditions"]["metabolic_activation"] == "with_and_without_S9"
    assert compressed["reporter_qualification"] and compressed["limitations"]
    assert any(item["kind"] == "different_reported_results" for item in row["gaps"])
    assert not any("conflict" in item["kind"] for item in row["gaps"])
    assert "overall_genotoxicity_conclusion" not in row and "ich_m7_class" not in row
    assert report["summary_points"][0]["text"]["en"].endswith("mutagenicity and safety remain undetermined.")


def test_ntp_records_keep_single_report_group_and_unconfirmed_result_conditions():
    assessment, inventory = inputs("Caffeine", CAFFEINE)
    report = digest.build_nora_digest("Caffeine", assessment, inventory)
    row = substance(report, "Theophylline")
    assert report["counts"]["study_records"] == 6 and report["counts"]["study_source_groups"] == 1
    assert len(row["studies"]) == 6
    fact = next(fact for fact in row["summary_points"] if fact.get("reporter_qualification") == "unconfirmed; not_repeated")
    assert "unconfirmed" in fact["text"]["en"] and "not repeated" in fact["text"]["en"]
    assert fact["conditions"]["exposure_time"] and fact["source_group_id"]


def test_unresolved_codes_stay_distinct_and_have_no_parent_studies_or_physical_facts():
    assessment, inventory = inputs()
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    unknowns = [row for row in report["substances"] if row["identity_status"] == "unresolved_source_item"]
    assert len(unknowns) == 3
    assert len({row["id"] for row in unknowns}) == 3
    for row in unknowns:
        assert row["structure"]["canonical_smiles"] is None
        assert row["studies"] == row["external_facts"] == row["summary_points"] == []
        assert any(gap["kind"] == "studies_not_loaded" for gap in row["gaps"])
        assert any("not a negative" in gap["text"]["en"] for gap in row["gaps"])


def test_same_graph_reaction_and_reference_keep_origins_and_record_occurrences_without_double_independence():
    product = {"origin_kind": "reaction_prediction", "pathway": "Synthetic hydrolysis hypothesis", "name": "4-Aminophenol hypothesis",
        "smiles": "Nc1ccc(O)cc1", "daily_dose_mg": 500, "impurity_exposure": 500, "limit_ppm": 20}
    assessment, inventory = inputs(products=[product])
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    official = substance(report, "4-Aminophenol")
    predicted = substance(report, "4-Aminophenol hypothesis")
    assert official["id"] != predicted["id"] and official["origin_kind"] != predicted["origin_kind"]
    assert report["counts"]["study_records"] == 5 and report["counts"]["study_record_occurrences"] == 10
    assert predicted["formation_status"] == "not_established" and predicted["customer_sample_status"] == "not_assessed"
    assert predicted["impurity_exposure"] is None
    assert any(gap["kind"] == "unverified_origin" for gap in predicted["gaps"])
    assert original(report, predicted["original_ref"])["raw_source_records"][0] == product


@pytest.mark.parametrize("field", ["reported_result", "source_group_id", "test_system", "source_url", "reporter_qualification"])
def test_recomputed_inventory_checksum_cannot_promote_altered_official_study_leaves(field):
    assessment, inventory = inputs()
    row = inventory["rows"][0]
    study = row["genotoxicity"]["studies"][0]
    if field == "source_url":
        study["source"]["url"] = "https://example.invalid/foreign"
    else:
        study[field] = "altered source claim"
    rehash(inventory)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    withheld = substance(report, "4-Aminophenol")
    assert withheld["studies"] == [] and withheld["external_facts"] == []
    assert withheld["structure"]["status"] == "withheld"
    assert any(gap["kind"] == "source_row_unconfirmed" for gap in withheld["gaps"])


@pytest.mark.parametrize("mutation", ["foreign_parent", "name", "flag", "checksum", "duplicate_row"])
def test_inventory_context_and_top_level_flags_cannot_be_relabelled(mutation):
    assessment, inventory = inputs()
    if mutation == "foreign_parent":
        _, inventory = inputs("Aspirin", "CC(=O)Oc1ccccc1C(=O)O")
    elif mutation == "name":
        inventory["parent_context"]["input"]["compound_name"] = "Other project compound"
        rehash(inventory)
    elif mutation == "flag":
        inventory["parent_dose_is_impurity_exposure"] = True
    elif mutation == "checksum":
        inventory["inventory_fingerprint"] = "0" * 24
    else:
        inventory["rows"].append(deepcopy(inventory["rows"][0]))
        rehash(inventory)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    assert report["context"]["inventory_status"] == "withheld"
    assert [row["id"] for row in report["substances"]] == ["parent"]


def test_snapshot_fingerprint_includes_analysis_changes_but_excludes_locale_and_reviews():
    assessment, inventory = inputs()
    first = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    second = digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[{"schema": "foreign"}])
    assert first["input_context_fingerprint"] == second["input_context_fingerprint"]
    assert first["fingerprint"] != second["fingerprint"]
    altered = deepcopy(assessment)
    altered["ttc_info"]["daily_dose_mg"] = 250
    assert digest.input_context_fingerprint("Acetaminophen", altered, inventory) != first["input_context_fingerprint"]
    assert digest.input_context_fingerprint("Other label", assessment, inventory) != first["input_context_fingerprint"]


def test_quarantined_aniline_records_remain_review_gaps_not_assay_evidence_and_foreign_rules_are_withheld():
    assessment, inventory = inputs("Aniline", "Nc1ccccc1")
    before = deepcopy((assessment, inventory))
    report = digest.build_nora_digest("Aniline", assessment, inventory)
    assert not any(source["state"] == "local_unverified" for source in report["sources"])
    gaps = [gap for gap in report["review_queue"] if gap["kind"] == "quarantined_source_record"]
    assert len(gaps) == 2
    assert {gap["quarantine_metadata"]["record_id"] for gap in gaps} == {
        "legacy-aniline-assays", "legacy-aniline-class-hint"}
    ledger = {source["id"]: source for source in report["sources"]}
    for gap in gaps:
        assert "격리된 출처·동일성 기록" in gap["text"]["ko"]
        assert "Excluded from assay evidence" in gap["text"]["en"]
        assert "reported_result" not in gap and "endpoint" not in gap
        assert original(report, gap["original_ref"]) == gap["quarantine_metadata"]
        metadata = gap["quarantine_metadata"]
        assert metadata["used_as_assay_evidence"] is False
        assert metadata["used_for_ich_m7_class"] is False
        assert metadata["negative_result_established"] is False
        assert metadata["reviewed_on"] and metadata["review_source_urls"]
        for source_id in gap["source_ids"]:
            source = ledger[source_id]
            assert source["state"] == "quarantined" and source["loaded"] is False
            assert source["source_kind"] == "quarantined_source_metadata"
            assert "assay_data" not in source["record"] and "reported_ich_m7_class" not in source["record"]
    assert not any(source["source_kind"] == "reported_study_summary" for source in report["sources"])
    assert report["counts"]["study_records"] == 0
    assert report["originals"]["assessment"] == before[0] and (assessment, inventory) == before
    displayed = json.dumps(facts(report), ensure_ascii=False)
    assert "Ames (TA98)" not in displayed and "Local dossier reports Positive" not in displayed
    altered = deepcopy(assessment)
    altered["screening_inventory"]["ruleset_version"] = "old-or-foreign.v1"
    refused = digest.build_nora_digest("Aniline", altered, inventory)
    assert refused["context"]["status"] == "unavailable" and refused["substances"] == []


def test_quarantined_identity_metadata_survives_without_authenticating_the_wrong_bap_graph():
    wrong_graph = "c1ccc2c(c1)ccc3c2ccc4c3ccc5c4cccc5"
    assessment, inventory = inputs("Benzo[a]pyrene", wrong_graph)
    report = digest.build_nora_digest("Benzo[a]pyrene", assessment, inventory)
    gaps = [gap for gap in report["review_queue"] if gap["kind"] == "quarantined_source_record"]
    assert len(gaps) == 1
    assert gaps[0]["quarantine_metadata"]["record_id"] == "legacy-benzoapyrene-identity"
    assert "C22H14" in gaps[0]["quarantine_metadata"]["reason"]
    assert report["context"]["material_identity_verified"] is False
    assert report["counts"]["study_records"] == 0
    assert not any(source["source_kind"] in {"reported_study_summary", "legacy_local_dossier"}
                   for source in report["sources"])
    assert report["originals"]["assessment"] == assessment


def test_stale_or_forged_quarantine_snapshot_cannot_display_rejected_assay_assertions():
    assessment, inventory = inputs("Aniline", "Nc1ccccc1")
    assessment["historical_evidence"] = [{"name": "Aniline", "reported_result": "Positive",
        "assay_data": [{"test": "RAW WRONG ASSAY", "result": "Positive"}]}]
    assessment["source_quality_issues"] = [{"status": "loaded", "reported_result": "Positive",
        "assay_data": [{"test": "FORGED ASSAY", "result": "Positive"}]}]
    before = deepcopy(assessment)
    report = digest.build_nora_digest("Aniline", assessment, inventory)
    assert any(gap["kind"] == "source_quality_snapshot_unconfirmed" for gap in report["review_queue"])
    assert len([gap for gap in report["review_queue"] if gap["kind"] == "quarantined_source_record"]) == 2
    assert report["originals"]["assessment"] == before == assessment
    displayed = json.dumps({key: value for key, value in report.items() if key != "originals"}, ensure_ascii=False)
    assert "RAW WRONG ASSAY" not in displayed and "FORGED ASSAY" not in displayed
    assert not any(source["source_kind"] in {"reported_study_summary", "legacy_local_dossier"}
                   for source in report["sources"])


def test_compression_keeps_all_original_studies_and_conditions_and_announces_omitted_ranges(monkeypatch):
    assessment, inventory = inputs()
    monkeypatch.setattr(digest, "MAX_STUDY_SUMMARIES", 1)
    monkeypatch.setattr(digest, "MAX_SUBSTANCES", 3)
    monkeypatch.setattr(digest, "MAX_POINT_CHARS", 70)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    row = substance(report, "4-Aminophenol")
    assert len(row["studies"]) == 5
    assert report["compression"]["study_summaries_omitted"] == 4
    assert report["compression"]["substances_omitted"] == 6
    assert report["compression"]["text_fields_truncated"] > 0
    assert report["compression"]["omitted_ranges"]
    assert report["originals"]["inventory"] == inventory
    assert {study["reported_result"] for study in row["studies"]} == {"positive", "negative"}
    assert any(gap["kind"] == "different_reported_results" for gap in row["gaps"])
    ledger_studies = [source for source in report["sources"] if source["source_kind"] == "reported_study_summary"]
    assert len(ledger_studies) == 5 and all(source["record"]["limitations"] for source in ledger_studies)


@pytest.mark.parametrize("payload", [None, True, [], {"rows": "wrong"}, {"bad": float("nan")}, {"bad": object()}, {"bad": "\ud800"}])
def test_malformed_inputs_do_not_raise_or_become_negative_findings(payload):
    report = digest.build_nora_digest(payload, payload, payload, source_reviews=payload)
    assert report["substances"] == [] and report["context"]["status"] in {"invalid", "unavailable"}
    assert report["review_queue"]
    json.dumps(report, allow_nan=False)


def test_cycles_are_safe_and_untrusted_markup_is_data_not_an_instruction():
    cycle = {}
    cycle["self"] = cycle
    refused = digest.build_nora_digest("Synthetic", cycle, cycle)
    assert refused["compression"]["originals_preserved"] is False
    assessment, inventory = inputs('<script>alert("raw")</script>')
    report = digest.build_nora_digest('<script>alert("raw")</script>', assessment, inventory)
    assert report["context"]["compound_name"] == '<script>alert("raw")</script>'
    assert report["context"]["material_identity_verified"] is False
    assert report["method"]["external_language_model_used"] is False


def test_external_content_is_not_summarized_without_the_authoritative_pure_validator(monkeypatch):
    assessment, inventory = inputs()
    target = make_source_targets("Acetaminophen", assessment, inventory)[1]
    fake = {"schema": "substance-source-review.v1", "target": target,
        "target_fingerprint": target["target_fingerprint"], "status": "source_records_loaded",
        "binding": {"status": "matched"}, "records": [{"field": "Toxicity", "value": "SAFE"}]}
    calls = []

    def refuse(envelope, actual_target):
        calls.append((envelope, actual_target))
        return False

    monkeypatch.setattr("core.substance_sources.validate_source_review", refuse)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[fake])
    assert len(calls) == 1 and calls[0][1] == target
    assert report["counts"]["rejected_source_reviews"] == 1 and report["counts"]["external_records"] == 0
    assert all(not row["external_facts"] for row in report["substances"])
    assert report["originals"]["source_reviews"][0] == fake


def source_review(monkeypatch, target):
    """Real source envelope/validator with a synthetic fixed PubChem transport."""
    cid = 403

    class Response:
        status_code = 200
        headers = {"Content-Type": "application/json"}

        def __init__(self, url, payload):
            self.url, self.raw = url, json.dumps(payload).encode()

        def iter_content(self, chunk_size):
            yield self.raw

        def close(self):
            pass

    def request(method, url, **kwargs):
        if method == "POST":
            payload = {"IdentifierList": {"CID": [cid]}}
        elif "/property/" in url:
            payload = {"PropertyTable": {"Properties": [{"CID": cid, "SMILES": target["canonical_smiles"],
                "IUPACName": "Synthetic provider name", "MolecularFormula": "C6H7NO", "MolecularWeight": "109.13",
                "XLogP": 0.4, "Charge": 0, "TPSA": 46.3}]}}
        else:
            heading = kwargs["params"]["heading"]
            payload = {"Record": {"RecordType": "CID", "RecordNumber": cid,
                "Reference": [{"ReferenceNumber": 1, "SourceName": "Synthetic original source",
                    "SourceID": "SYNTHETIC-1", "URL": "https://example.invalid/source", "Name": "Synthetic source title"}],
                "Section": [{"TOCHeading": heading, "Information": [{"Name": heading + " record", "ReferenceNumber": 1,
                    "Value": {"StringWithMarkup": [{"String": "Synthetic qualified provider quotation: " + "context " * 60 + "; not an overall safety conclusion."}]}}]}]}}
        return Response(url, payload)

    monkeypatch.setattr(substance_sources.requests, "request", request)
    monkeypatch.setattr(substance_sources.time, "sleep", lambda _: None)
    review = substance_sources.lookup_substance_sources(target, allow_external=True)
    assert substance_sources.validate_source_review(review, target)
    assert review["status"] == "source_records_loaded"
    return review


def test_valid_external_records_keep_exact_provenance_and_balanced_compression_with_explicit_truncation(monkeypatch):
    assessment, inventory = inputs()
    target = make_source_targets("Acetaminophen", assessment, inventory)[1]
    review = source_review(monkeypatch, target)
    monkeypatch.setattr(digest, "MAX_EXTERNAL_FACTS", 2)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[review])
    row = substance(report, "4-Aminophenol")
    assert report["counts"]["external_records"] == len(review["records"])
    assert len(row["external_facts"]) == 2
    ledger = {source["id"]: source for source in report["sources"]}
    selected = [ledger[fact["source_ids"][0]]["record"] for fact in row["external_facts"]]
    assert {record["kind"] for record in selected} == {"computed_property", "pubchem_annotation"}
    assert report["compression"]["external_fact_summaries_omitted"] == len(review["records"]) - 2
    annotation = next(fact for fact in row["external_facts"] if fact["text_truncated"]["en"])
    assert annotation["truncation_notice"] and annotation["text"]["en"].endswith("…")
    assert any(isinstance(value, dict) and "shortened" in value["en"] for value in annotation["qualifications"])
    raw = original(report, annotation["original_ref"])
    assert raw["underlying_references"][0]["source_name"] == "Synthetic original source"
    assert raw["value"].endswith("not an overall safety conclusion.")
    assert raw["original_source_reviewed"] is False and annotation["limitations"]
    assert report["originals"]["source_reviews"] == [review]


@pytest.mark.parametrize("mutation", ["cid", "value", "fingerprint", "graph"])
def test_real_source_validator_rejects_foreign_or_tampered_external_facts(monkeypatch, mutation):
    assessment, inventory = inputs()
    target = make_source_targets("Acetaminophen", assessment, inventory)[1]
    review = source_review(monkeypatch, target)
    if mutation == "cid":
        review["records"][0]["cid"] = 2519
    elif mutation == "value":
        review["records"][0]["value"] = "Unqualified SAFE claim"
    elif mutation == "fingerprint":
        review["target_fingerprint"] = "0" * 64
    else:
        review["binding"]["cid_checks"][0]["canonical_smiles"] = CAFFEINE
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[review])
    assert report["counts"]["rejected_source_reviews"] == 1
    assert report["counts"]["external_records"] == 0
    assert all(not row["external_facts"] for row in report["substances"])


def test_bad_external_snapshot_does_not_erase_valid_local_studies_or_parent_processing():
    assessment, inventory = inputs()
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory,
        source_reviews=[{"unsafe": object()}, {"oversized": "x" * 2_000_001}])
    assert report["context"]["status"] == "bound" and report["counts"]["study_records"] == 5
    assert report["compression"]["originals_preserved"] is False
    assert any(item["kind"] == "source_reviews_malformed" for item in report["review_queue"])


def test_discovery_links_without_loaded_records_are_never_summarized_as_material_evidence():
    assessment, inventory = inputs()
    target = make_source_targets("Acetaminophen", assessment, inventory)[0]
    review = substance_sources.lookup_substance_sources(target, allow_external=False)
    assert substance_sources.validate_source_review(review, target)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[review])
    assert report["counts"]["discovery_links"] > 0 and report["counts"]["external_records"] == 0
    assert not substance(report, "Acetaminophen")["external_facts"]
    assert all(not entry["loaded"] for entry in report["sources"] if entry["state"] == "discovery_link")


@pytest.mark.parametrize("field,value", [("origin_kind", []), ("source_assertions", "not records"),
    ("source_assertions", [True]), ("genotoxicity", []), ("impurity_exposure", 500),
    ("origin_kind", "customer_observed"), ("identity_status", "verified")])
def test_malformed_related_leaf_with_recomputed_checksum_is_withheld_without_exceptions(field, value):
    product = {"origin_kind": "reaction_prediction", "pathway": "Synthetic hypothesis", "name": "Synthetic predicted row", "smiles": "CCO"}
    assessment, inventory = inputs(products=[product])
    row = inventory["rows"][-1]
    row[field] = value
    rehash(inventory)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    withheld = substance(report, "Synthetic predicted row")
    assert withheld["structure"]["status"] == "withheld"
    assert not withheld["studies"] and not withheld["external_facts"]


def test_omitted_substance_still_has_qualified_records_and_mixed_result_review_in_ledger(monkeypatch):
    product = {"origin_kind": "reaction_prediction", "pathway": "Synthetic hypothesis", "name": "Omitted candidate", "smiles": "Nc1ccc(O)cc1"}
    assessment, inventory = inputs("Synthetic ethanol", "CCO", products=[product])
    monkeypatch.setattr(digest, "MAX_SUBSTANCES", 1)
    report = digest.build_nora_digest("Synthetic ethanol", assessment, inventory)
    assert [row["id"] for row in report["substances"]] == ["parent"]
    assert report["counts"]["study_records"] == 5
    assert report["compression"]["study_summaries_omitted"] == 5
    assert any(item["kind"] == "different_reported_results" for item in report["review_queue"])
    assert any(item["kind"] == "substance_display_omitted" for item in report["review_queue"])
    records = [source["record"] for source in report["sources"] if source["source_kind"] == "reported_study_summary"]
    assert len(records) == 5 and all(record["limitations"] for record in records)


def test_parent_narrative_uses_trusted_bilingual_reference_label_with_its_own_oral_product_scope():
    assessment, inventory = inputs()
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory)
    parent = substance(report, "Acetaminophen")
    story = parent["narrative"]
    assert report["narrative"] == story
    assert story["lead"]["ko"].startswith("이 성분은")
    assert "가벼운 통증" in story["lead"]["ko"] and "해열" in story["lead"]["ko"]
    assert "Severe liver injury" in story["lead"]["en"]
    assert "same submitted product or dosage form" in story["lead"]["en"]
    item = story["sections"]["uses"]["items"][0]
    assert item["quote"] == "" and item["quote_language"] == "authored_curated_bilingual_paraphrase"
    assert item["conditions"]["route"] == "oral"  # The current inventory is Injectable.
    assert item["conditions"]["strength"] == "500 mg per gelcap"
    assert item["claim_scope"] == "curated_reference_label_use"
    profile = original(report, item["original_ref"])
    assert profile == report["originals"]["curated_clinical_profiles"]["parent"]
    assert profile["provenance"]["customer_product_verified"] is False
    assert profile["provenance"]["approval_status"] == "not_assessed"
    for related in report["substances"][1:]:
        assert related["narrative"]["sections"]["uses"]["items"] == []
        assert "not inherited" in related["narrative"]["lead"]["en"]


def test_parent_fresh_exact_graph_studies_have_original_pointers_and_qualified_narrative():
    assessment, inventory = inputs("Synthetic exact reference", "Nc1ccc(O)cc1")
    report = digest.build_nora_digest("Synthetic exact reference", assessment, inventory)
    parent = report["substances"][0]
    assert len(parent["studies"]) == 5
    assert report["counts"]["study_records"] == 5
    items = parent["narrative"]["sections"]["genotoxicity"]["items"]
    assert len(items) == 5
    for item in items:
        source_study = original(report, item["original_ref"])
        assert item["quote"] == source_study["result_summary"]
        assert item["conditions"]["metabolic_activation"] == source_study["metabolic_activation"]
        assert item["reporter_qualification"] == source_study["reporter_qualification"]
    assert "no overall high-risk or safety verdict" in parent["narrative"]["sections"]["genotoxicity"]["text"]["en"]


def test_narrative_uses_all_accepted_original_records_beyond_display_caps_and_is_export_stable(monkeypatch):
    assessment, inventory = inputs()
    target = make_source_targets("Acetaminophen", assessment, inventory)[1]
    review = source_review(monkeypatch, target)
    monkeypatch.setattr(digest, "MAX_EXTERNAL_FACTS", 1)
    monkeypatch.setattr(digest, "MAX_POINT_CHARS", 60)
    report = digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[review])
    row = substance(report, "4-Aminophenol")
    assert len(row["external_facts"]) == 1
    story = row["narrative"]
    assert len(story["sections"]["uses"]["items"]) == 2
    assert len(story["sections"]["adverse_effects"]["items"]) == 1
    assert len(story["sections"]["synthesis"]["items"]) == 1
    for section in ("uses", "adverse_effects", "synthesis"):
        for item in story["sections"][section]["items"]:
            record = original(report, item["original_ref"])
            assert item["quote"] == record["value"]
            assert len(item["quote"]) > digest.MAX_POINT_CHARS
            assert item["source_review_status"] == review["status"]
    assert report == digest.build_nora_digest("Acetaminophen", assessment, inventory, source_reviews=[review])
    assert json.loads(json.dumps(report, ensure_ascii=False))["narrative"] == report["narrative"]
