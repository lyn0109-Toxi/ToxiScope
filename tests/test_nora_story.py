"""A reading guide must never invent a medical claim from a graph or name."""
from copy import deepcopy
import json
from typing import Any
from unittest.mock import patch

import pytest

from core import substance_sources
from core.genotoxicity import get_genotoxicity_evidence
from core.nora_story import build_substance_story
from core.structure import canonical_molecule_from_smiles


def target(smiles="CCO", *, name="Synthetic reference", kind="parent", identifier="parent"):
    audit = canonical_molecule_from_smiles(smiles)[1]
    return {"id": identifier, "target_id": identifier, "target_fingerprint": "target-" + identifier,
        "name": name, "origin_kind": kind, "source_ids": [], "studies": [],
        "structure": {"status": "available", "canonical_smiles": audit["canonical_smiles"],
            "graph_fingerprint": audit["graph_fingerprint"]}}


def provider_source(substance, heading, quote="Synthetic source wording; restricted population only.", *, field=None,
                    status="source_records_loaded", truncated=False):
    record = substance_sources._record(substance, 1, "pubchem_annotation", heading, field or heading.split(" / ")[-1],
        quote, None, "https://pubchem.ncbi.nlm.nih.gov/compound/1", "2026-12-07T00:00:00Z",
        [{"source_name": "Synthetic source", "title": "Synthetic original", "url": "https://example.invalid/source"}],
        requested_heading=heading.split(" / ")[-1], source_section_path=heading.split(" / "),
        value_truncated=truncated, original_value_length=len(quote) + (20 if truncated else 0))
    identifier = "src-" + record["record_id"]
    substance["source_ids"].append(identifier)
    return {"id": identifier, "source_kind": "external_pubchem_annotation", "state": "loaded", "loaded": True,
        "record": record, "original_refs": ["originals#/source_reviews/0/records/0"],
        "source_review_status": status, "source_review_truncation": {"text_values": truncated},
        "source_review_limitations": ["Synthetic bounded provider snapshot."]}


def test_missing_sources_are_explicit_gaps_without_inference_from_the_drug_name():
    substance = target(name="Caffeine")  # Name deliberately disagrees with ethanol graph.
    before = deepcopy(substance)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Story must be offline")):
        story = build_substance_story(substance, [])
    assert substance == before
    assert story["lead"]["ko"].startswith("이 성분은")
    assert story["lead"]["en"].startswith("This ingredient")
    assert "principal uses remain undetermined" in story["lead"]["en"]
    assert len(story["gaps"]) == 4
    assert all(section["status"] == "not_loaded" for section in story["sections"].values())
    assert "ordinary or unusual" in story["sections"]["synthesis"]["text"]["en"]
    assert "not negative findings" in story["sections"]["genotoxicity"]["text"]["en"]
    assert not story["external_language_model_used"] and not story["medical_free_text_translated"]


def test_reported_use_keeps_original_untranslated_qualifiers_and_never_becomes_approved():
    substance = target()
    quote = "Historical off-label use, for a different salt and age group only; not an approval assertion."
    source = provider_source(substance, "Drug and Medication Information / Drug Indication", quote)
    story = build_substance_story(substance, [source])
    uses = story["sections"]["uses"]
    assert uses["status"] == "source_linked"
    item = uses["items"][0]
    assert item["quote"] == quote and item["quote_language"] == "original_provider_text"
    assert item["claim_scope"] == "provider_reported_use"
    assert "Approval status" in item["text"]["en"]
    assert item["original_ref"] == source["original_refs"][0]
    assert item["underlying_references"] == source["record"]["underlying_references"]
    assert "off-label" not in item["text"]["ko"]  # No automatic medical translation.
    assert "approved_indication" not in json.dumps(story)


@pytest.mark.parametrize("heading,field", [
    ("Pharmacology and Biochemistry / Pharmacodynamics", "Drug Indication"),
    ("Pharmacology and Biochemistry / Mechanism of Action", "Therapeutic Uses"),
    ("Toxicity / Toxicological Information / Toxicity Summary", "Drug Warnings"),
    ("Toxicity / Toxicological Information / Adverse Effects", "Adverse Effects"),
    ("Toxicity / Toxicological Information / Acute Toxicity", "LD50"),
    ("Safety and Hazards / GHS Classification", "Drug Warnings"),
    ("Untrusted Section / Drug Indication", "Drug Indication"),
])
def test_pharmacology_ghs_ld50_overdose_and_generic_adverse_effects_are_not_clinical_claims(heading, field):
    substance = target()
    source = provider_source(substance, heading, "May cause harm at overdose. Synthetic text.", field=field)
    story = build_substance_story(substance, [source])
    assert not story["sections"]["uses"]["items"]
    assert not story["sections"]["adverse_effects"]["items"]


def test_drug_warning_is_not_a_rate_or_proof_of_adverse_reaction():
    substance = target()
    source = provider_source(substance, "Drug and Medication Information / Drug Warnings")
    item = build_substance_story(substance, [source])["sections"]["adverse_effects"]["items"][0]
    assert item["claim_scope"] == "provider_reported_drug_warning"
    assert "does not establish an adverse event, its frequency or causality" in item["text"]["en"]


@pytest.mark.parametrize("mutation", ["foreign_target", "tampered_quote", "unlinked", "discovery", "missing_pointer"])
def test_foreign_changed_unloaded_or_untraceable_records_never_become_narrative(mutation):
    substance = target()
    source = provider_source(substance, "Drug and Medication Information / Therapeutic Uses")
    if mutation == "foreign_target":
        other = target(identifier="other")
        source = provider_source(other, "Drug and Medication Information / Therapeutic Uses")
        substance["source_ids"] = [source["id"]]
    elif mutation == "tampered_quote":
        source["record"]["value"] = "Changed unsupported safe and approved assertion."
    elif mutation == "unlinked":
        substance["source_ids"] = []
    elif mutation == "discovery":
        source.update(state="discovery_link", loaded=False)
    else:
        source["original_refs"] = []
    assert not build_substance_story(substance, [source])["sections"]["uses"]["items"]


def test_partial_truncated_manufacturing_is_preserved_without_novelty_or_formation_inference():
    substance = target()
    source = provider_source(substance, "Use and Manufacturing / Methods of Manufacturing",
        "Synthetic historical process quotation ending mid-condition…", status="partial", truncated=True)
    story = build_substance_story(substance, [source])
    item = story["sections"]["synthesis"]["items"][0]
    assert item["quote"] == source["record"]["value"]
    assert item["value_truncated"] and item["source_review_status"] == "partial"
    assert item["original_value_length"] == source["record"]["original_value_length"]
    assert item["source_review_truncation"]["text_values"]
    assert any("partial" in qualification["en"] for qualification in item["qualifications"])
    assert "actual impurity formation have not been established" in item["text"]["en"]


def test_parent_clinical_records_never_leak_into_predicted_or_other_related_targets():
    parent = target(name="Synthetic parent")
    source = provider_source(parent, "Drug and Medication Information / Therapeutic Uses")
    predicted = target(name="Synthetic candidate", kind="reaction_prediction", identifier="candidate")
    predicted["source_ids"] = list(parent["source_ids"])  # Accidental linkage must still fail target binding.
    story = build_substance_story(predicted, [source])
    assert not story["sections"]["uses"]["items"]
    assert "predicted graph" in story["lead"]["en"]
    assert "indications, dose and impurity presence are not inherited" in story["lead"]["en"]
    assert "not a negative" not in story["lead"]["en"]  # No invented result or dose in lead.


@pytest.mark.parametrize("smiles,qualification", [("Nc1ccc(O)cc1", "without_S9"),
    ("Cn1c(=O)c2[nH]cnc2n(C)c1=O", "unconfirmed; not_repeated")])
def test_genotoxicity_keeps_endpoint_s9_repeat_status_and_quotations_without_overall_risk(smiles, qualification):
    substance = target(smiles)
    evidence = get_genotoxicity_evidence(smiles)
    # Theophylline spelling is taken from the exact source catalogue if needed.
    if not evidence["studies"]:
        from core.genotoxicity_sources import CHEMICAL_REFERENCES
        smiles = next(item["smiles"] for item in CHEMICAL_REFERENCES if item["chemical_id"] == "theophylline")
        substance = target(smiles)
        evidence = get_genotoxicity_evidence(smiles)
    substance["studies"] = evidence["studies"]
    ledger: list[dict[str, Any]] = []
    for index, study in enumerate(evidence["studies"]):
        identifier = "study-" + study["study_id"]
        substance["source_ids"].append(identifier)
        ledger.append({"id": identifier, "source_kind": "reported_study_summary", "loaded": True, "state": "loaded",
            "record": deepcopy(study), "original_refs": [f"originals#/parent_genotoxicity/studies/{index}"]})
    story = build_substance_story(substance, ledger)
    items = story["sections"]["genotoxicity"]["items"]
    assert len(items) == len(evidence["studies"])
    assert "no overall high-risk or safety verdict" in story["sections"]["genotoxicity"]["text"]["en"]
    assert [item["quote"] for item in items] == [study["result_summary"] for study in evidence["studies"]]
    assert all(item["conditions"] and item["limitations"] for item in items)
    assert qualification in json.dumps(items, ensure_ascii=False)
    changed = deepcopy(ledger)
    changed[0]["record"]["reported_result"] = "safe"
    assert len(build_substance_story(substance, changed)["sections"]["genotoxicity"]["items"]) == len(items) - 1


def test_all_source_linked_records_survive_and_outputs_are_deterministic_and_detached():
    substance = target()
    ledger = [provider_source(substance, "Drug and Medication Information / Therapeutic Uses", f"Synthetic source quote {index}.")
              for index in range(10)]
    before = deepcopy((substance, ledger))
    story = build_substance_story(substance, ledger)
    assert len(story["sections"]["uses"]["items"]) == 10
    assert story == build_substance_story(substance, ledger)
    assert (substance, ledger) == before
    json.dumps(story, ensure_ascii=False, allow_nan=False)
    story["sections"]["uses"]["items"][0]["underlying_references"][0]["title"] = "Changed export"
    assert ledger == before[1]


@pytest.mark.parametrize("mutation", ["none", "tampered_profile", "foreign_graph", "withheld_graph"])
def test_authored_profile_is_only_used_with_preserved_exact_reference_and_product_scope(mutation):
    from core.clinical_profiles import get_clinical_profile
    substance = target("Cn1c(=O)c2c(ncn2C)n(C)c1=O", name="Unverified user display name")
    profile = get_clinical_profile(substance["structure"]["canonical_smiles"])
    assert profile is not None
    source = {"id": "curated-profile", "source_kind": "curated_public_label_profile", "state": "loaded", "loaded": True,
        "record": profile, "original_refs": ["originals#/curated_clinical_profiles/parent"]}
    substance["source_ids"] = [source["id"]]
    if mutation == "tampered_profile":
        profile["uses"]["en"][0] = "Unsupported approved safe use."
    elif mutation == "foreign_graph":
        substance["structure"] = target()["structure"]
    elif mutation == "withheld_graph":
        substance["structure"]["status"] = "withheld"
    story = build_substance_story(substance, [source])
    if mutation != "none":
        assert not story["sections"]["uses"]["items"]
        return
    assert "alertness during fatigue or drowsiness" in story["lead"]["en"]
    assert "Excess caffeine" in story["lead"]["en"]
    assert "user-supplied display label" in story["lead"]["en"]
    assert "same submitted product or dosage form" in story["lead"]["en"]
    item = story["sections"]["uses"]["items"][0]
    assert item["quote"] == "" and item["quote_language"] == "authored_curated_bilingual_paraphrase"
    assert item["conditions"]["strength"] == "200 mg per tablet"
    assert item["underlying_references"][0]["url"].startswith("https://dailymed.nlm.nih.gov/")
    assert story["reference_profile_name"] == {"ko": "카페인", "en": "Caffeine"}
    assert not story["sections"]["synthesis"]["items"] and not story["sections"]["genotoxicity"]["items"]
