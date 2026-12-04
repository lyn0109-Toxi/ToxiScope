"""Regression boundaries for traced assay results, not inferred safety."""
from collections import Counter
from copy import deepcopy
import importlib
import json
import socket
import urllib.request
from urllib.parse import urlparse

import pytest
import requests

from core import genotoxicity_sources as sources
from core.structure import canonical_molecule_from_smiles


def study(study_id):
    return next(row for row in sources.STUDY_RECORDS if row["study_id"] == study_id)


def chemical(chemical_id):
    return next(row for row in sources.CHEMICAL_REFERENCES if row["chemical_id"] == chemical_id)


@pytest.mark.parametrize("chemical_id,cas,cid,formula", [
    ("4-aminophenol", "123-30-8", 403, "C6H7NO"),
    ("salicylic-acid", "69-72-7", 338, "C7H6O3"),
    ("theophylline", "58-55-9", 2153, "C7H8N4O2"),
])
def test_reference_graphs_are_supported_name_linked_compounds_without_identity_verification(chemical_id, cas, cid, formula):
    reference = chemical(chemical_id)
    assert reference["cas"] == cas and reference["pubchem_cid"] == cid
    assert reference["structure_source_url"] == f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}"
    assert reference["identity_verified"] is False
    _, graph = canonical_molecule_from_smiles(reference["smiles"])
    assert graph["status"] == "passed" and graph["summary"]["formula"] == formula
    assert graph["summary"]["fragment_count"] == 1


def test_snapshot_contains_sixteen_distinct_assay_rows_for_three_references():
    assert isinstance(sources.CHEMICAL_REFERENCES, tuple)
    assert isinstance(sources.STUDY_RECORDS, tuple)
    assert Counter(row["chemical_id"] for row in sources.STUDY_RECORDS) == {
        "4-aminophenol": 5, "salicylic-acid": 5, "theophylline": 6,
    }
    assert len({row["study_id"] for row in sources.STUDY_RECORDS}) == 16
    assert len({row["chemical_id"] for row in sources.CHEMICAL_REFERENCES}) == 3


def test_every_result_has_actual_official_source_scope_and_unreviewed_original_study_status():
    official_hosts = {"dra4.nihs.go.jp", "ec.europa.eu", "health.ec.europa.eu", "ntp.niehs.nih.gov"}
    for row in sources.STUDY_RECORDS:
        assert row["test_article"]["cas"] == chemical(row["chemical_id"])["cas"]
        assert row["study_type"] in {"in_vitro", "in_vivo"}
        assert row["reported_result"] in {"positive", "negative", "equivocal"}
        assert row["source_group_id"] and row["study_reference"]
        source = row["source"]
        assert urlparse(source["url"]).hostname in official_hosts
        assert source["url"].startswith("https://")
        assert source["source_id"] and source["publisher"] and source["title"] and source["locator"]
        assert source["access_kind"] in {
            "public_government_study_summary", "public_full_authority_opinion",
            "public_official_report_abstract_and_summary",
        }
        assert source["original_study_reviewed"] is False
        assert row["source_checked_on"] == sources.SOURCE_CHECKED_ON == "2026-12-04"
        assert row["limitations"]


def test_authority_dates_are_not_fabricated_execution_dates():
    assert study("4ap-nihs-bacterial")["source"]["date"] is None
    assert study("4ap-nihs-bacterial")["study_date"] is None
    japan = study("sa-japan-2000-bacterial")
    assert japan["source"]["date"] == "2018-12-21"
    assert japan["study_date"] is None
    assert "2000" in japan["study_reference"]
    assert "2019" in japan["source"]["version_note"]
    ntp = study("th-ntp-bacterial")
    assert ntp["source"]["date"] == "1998-08" and ntp["study_date"] is None


def test_results_do_not_embed_a_safety_class_risk_score_or_customer_detection():
    forbidden = {"safe", "risk", "risk_score", "confidence", "ich_class", "class",
                 "acceptable_intake", "probability", "overall_result", "clinical_compliance",
                 "detected_in_customer_sample"}

    def inspect(value):
        if isinstance(value, dict):
            assert not forbidden.intersection(value)
            for child in value.values():
                inspect(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                inspect(child)

    inspect(sources.CHEMICAL_REFERENCES)
    inspect(sources.STUDY_RECORDS)
    assert all(row["customer_impurity_presence_established"] is False for row in sources.STUDY_RECORDS)


def test_4ap_bacterial_negative_does_not_erase_chromosomal_positive_or_activation_uncertainty():
    bacterial = study("4ap-nihs-bacterial")
    chromosome = study("4ap-nihs-chl-aberration")
    assert bacterial["reported_result"] == "negative"
    assert bacterial["endpoint"] == "bacterial_reverse_mutation"
    assert chromosome["reported_result"] == "positive"
    assert chromosome["endpoint"] == "chromosomal_aberration"
    assert bacterial["metabolic_activation"] == chromosome["metabolic_activation"] == "with_and_without_S9"
    assert "−S9" in chromosome["result_summary"] and "+S9" in chromosome["result_summary"]
    assert "불명확" in chromosome["result_summary"]
    assert any("용량 의존성" in item for item in chromosome["limitations"])
    assert bacterial["source_group_id"] == chromosome["source_group_id"]


def test_4ap_tk_endpoint_is_not_treated_as_unqualified_point_mutagenicity():
    row = study("4ap-sccs-tk-1995")
    assert row["endpoint"] == "mammalian_tk_mutation" and row["reported_result"] == "positive"
    assert row["metabolic_activation"] == "without_S9"
    assert "작은 집락" in row["result_summary"] and "염색체" in row["result_summary"]
    assert "제한적" in row["reporter_qualification"]
    assert any("양성대조" in item and "비GLP" in item for item in row["limitations"])
    assert "pp.19–20" in row["source"]["locator"] and "Ref.83" in row["source"]["locator"]


def test_mouse_and_rat_4ap_micronucleus_results_keep_species_and_regimen_differences():
    mouse, rat = study("4ap-sccs-mouse-micronucleus"), study("4ap-sccs-rat-micronucleus")
    assert mouse["endpoint"] == rat["endpoint"] == "erythrocyte_micronucleus"
    assert (mouse["species"], mouse["reported_result"]) == ("Mouse", "positive")
    assert (rat["species"], rat["reported_result"]) == ("Rat", "negative")
    assert mouse["route"] == "single_oral_dose" and rat["route"] == "oral_gavage"
    assert "24/48 h" in mouse["exposure_time"] and "13주" in rat["exposure_time"]
    assert mouse["source_group_id"] != rat["source_group_id"]
    assert any("48 h" in item and "세포독성" in item for item in mouse["limitations"])
    assert any("낮은 반복 용량" in item for item in rat["limitations"])


def test_salicylic_rec_response_is_a_qualified_dna_damage_endpoint_with_unknown_activation():
    rec = study("sa-kuboyama-fujii-1992-rec")
    ames = study("sa-japan-2000-bacterial")
    assert rec["reported_result"] == "positive" and ames["reported_result"] == "negative"
    assert rec["endpoint"] == "bacterial_rec_response" and ames["endpoint"] == "bacterial_reverse_mutation"
    assert rec["metabolic_activation"] is None
    assert "1–5 mg/disc" == rec["dose_text"]
    assert any("비GLP" in item and "OECD" in item for item in rec["limitations"])
    assert "Table 16" in rec["source"]["locator"]
    assert any("GLP" in item and "불명확" in item for item in ames["limitations"])


def test_salicylic_tk_overall_negative_retains_cytotoxic_trend_and_shared_study_identity():
    row = study("sa-rcc-2008-tk")
    assert row["endpoint"] == "mammalian_tk_mutation" and row["reported_result"] == "negative"
    assert row["source_group_id"] == "sa-rcc-1167700-2008"
    assert "1167700" in row["study_reference"]
    assert "SCCS/1601/18" in row["source"]["locator"]
    assert "새 반복시험이 아님" in row["reporter_qualification"]
    assert any("10% 미만" in item and "재현되지" in item for item in row["limitations"])
    assert "±S9 4 h" in row["exposure_time"] and "−S9 24 h" in row["exposure_time"]


def test_applicant_only_salicylic_chromosome_positive_is_not_promoted_to_authority_verified_study():
    row = study("sa-ishidate-1983-aberration")
    assert row["reported_result"] == "positive" and row["endpoint"] == "chromosomal_aberration"
    assert "applicant_reported" in row["reporter_qualification"]
    assert "original_not_supplied" in row["reporter_qualification"]
    assert row["source"]["original_study_reviewed"] is False
    assert "신청자" in row["result_summary"]
    assert any("원논문" in item and "제출되지" in item for item in row["limitations"])
    assert row["dose_text"] == "1 및 1.25 mg/mL" and row["exposure_time"] == "48 h"


def test_salicylic_in_vivo_summary_keeps_free_acid_separate_from_salts_and_missing_conditions():
    row = study("sa-giri-1996-mouse-ca-sce")
    assert row["reported_result"] == "negative"
    assert row["endpoint"] == "chromosomal_aberration_and_sce"
    assert row["species"] == "Mouse"
    assert row["test_article"]["cas"] == "69-72-7" and row["test_article"]["form"] == "free acid"
    assert row["route"] is None and row["dose_text"] is None
    assert any("염·유도체" in item for item in row["limitations"])


def test_theophylline_in_vitro_sce_and_chromosome_endpoints_remain_distinct():
    sce = study("th-ntp-cho-sce")
    chromosome = study("th-ntp-cho-aberration")
    assert sce["test_system"] == chromosome["test_system"]
    assert sce["endpoint"] == "sister_chromatid_exchange" and sce["reported_result"] == "positive"
    assert chromosome["endpoint"] == "chromosomal_aberration" and chromosome["reported_result"] == "negative"
    assert sce["reporter_qualification"] == "positive_only_without_S9"
    assert chromosome["metabolic_activation"] == "with_and_without_S9"


def test_theophylline_mouse_sce_positive_stays_explicitly_unconfirmed():
    row = study("th-ntp-mouse-marrow-sce")
    assert row["reported_result"] == "positive" and row["study_type"] == "in_vivo"
    assert row["endpoint"] == "sister_chromatid_exchange"
    assert row["exposure_time"] == "23 h 채취"
    assert "unconfirmed" in row["reporter_qualification"] and "not_repeated" in row["reporter_qualification"]
    assert "미확인" in row["result_summary"]


def test_theophylline_multi_protocol_negatives_preserve_summary_scope():
    chromosome = study("th-ntp-mouse-marrow-aberration")
    micronucleus = study("th-ntp-peripheral-micronucleus")
    assert chromosome["reported_result"] == micronucleus["reported_result"] == "negative"
    assert chromosome["reporter_qualification"] == "standard_and_extended_protocols"
    assert micronucleus["route"] == "feed_and_oral_gavage" and micronucleus["exposure_time"] == "14주 투여"
    assert "multiple_feed_and_gavage_variants" in micronucleus["reporter_qualification"]
    assert "소핵" in micronucleus["result_summary"]
    assert len([row for row in sources.STUDY_RECORDS if row["chemical_id"] == "theophylline" and row["endpoint"] == "erythrocyte_micronucleus"]) == 1


def test_theophylline_unknown_genotoxicity_conditions_are_not_borrowed_from_carcinogenesis_studies():
    rows = [row for row in sources.STUDY_RECORDS if row["chemical_id"] == "theophylline"]
    assert all(row["dose_text"] is None for row in rows)
    assert all("B6C3F1" not in row["test_system"] for row in rows)
    assert all(row["route"] is None for row in rows if row["endpoint"] != "erythrocyte_micronucleus")
    assert all(row["source"]["access_kind"] == "public_official_report_abstract_and_summary" for row in rows)
    assert len({row["source_group_id"] for row in rows}) == 1
    assert len({row["source"]["source_id"] for row in rows}) == 1


def test_data_sources_and_limitations_have_no_accidental_mutable_aliases_between_rows():
    rows = sources.STUDY_RECORDS
    assert len({id(row["source"]) for row in rows}) == len(rows)
    assert len({id(row["test_article"]) for row in rows}) == len(rows)
    assert len({id(row["limitations"]) for row in rows}) == len(rows)
    before = deepcopy(rows)
    exported = deepcopy(rows)
    exported[0]["source"]["title"] = "Changed title"
    exported[0]["limitations"].append("Changed limit")
    exported[0]["test_article"]["cas"] = "Changed CAS"
    assert rows == before


def test_offline_import_and_json_export_are_deterministic_without_network(monkeypatch):
    def unexpected_network(*args, **kwargs):
        pytest.fail("Curated data import must not contact an external service")

    monkeypatch.setattr(requests.sessions.Session, "request", unexpected_network)
    monkeypatch.setattr(urllib.request, "urlopen", unexpected_network)
    monkeypatch.setattr(socket.socket, "connect", unexpected_network)
    before = json.dumps([sources.CHEMICAL_REFERENCES, sources.STUDY_RECORDS], ensure_ascii=False, allow_nan=False, sort_keys=True)
    importlib.reload(sources)
    after = json.dumps([sources.CHEMICAL_REFERENCES, sources.STUDY_RECORDS], ensure_ascii=False, allow_nan=False, sort_keys=True)
    assert before == after
    decoded = json.loads(after)
    assert len(decoded[0]) == 3 and len(decoded[1]) == 16
    assert sources.DATASET_VERSION == "curated-genotoxicity-studies.v1"
