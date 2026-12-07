"""Public product label references stay scoped to exact preserved graphs."""
from copy import deepcopy
import json
from datetime import datetime, timedelta

import pytest

from core import clinical_profiles as profiles


CAFFEINE = "Cn1c(=O)c2c(ncn2C)n(C)c1=O"
ACETAMINOPHEN = "CC(=O)Nc1ccc(O)cc1"


@pytest.mark.parametrize(("smiles", "expected_id", "name"), [
    (CAFFEINE, "caffeine-base-us-oral-tablet-label", "카페인"),
    (ACETAMINOPHEN, "acetaminophen-us-oral-gelcap-label", "아세트아미노펜"),
])
def test_profiles_have_bilingual_story_and_auditable_product_context(smiles, expected_id, name):
    profile = profiles.get_clinical_profile(smiles)
    assert profile is not None
    assert profile["schema"] == profiles.SCHEMA
    assert profile["profile_id"] == expected_id
    assert profile["canonical_smiles"] == smiles
    assert profile["name"]["ko"] == name
    assert profile["summary"]["ko"].startswith("이 성분은")
    assert profile["summary"]["en"].startswith("This ingredient")
    assert "미국 공개 제품 라벨" in profile["summary"]["ko"]
    assert "public US label" in profile["summary"]["en"]
    for field in ("uses", "warnings", "limitations"):
        assert set(profile[field]) == {"ko", "en"}
        assert all(isinstance(values, list) and all(values) for values in profile[field].values())
    assert profile["product_scope"]["route"] == "oral"
    assert profile["product_scope"]["country"] == "US"
    assert profile["product_scope"]["form"] and profile["product_scope"]["population"]
    source, = profile["sources"]
    assert source["url"].startswith("https://dailymed.nlm.nih.gov/")
    assert set(source["sections"]) >= {"Uses", "Warnings", "Directions"}
    assert source["access_kind"] == "public_product_label"
    assert source["summary_method"] == "authored_curated_bilingual_paraphrase"
    assert source["verbatim_excerpt"] is None
    assert datetime.fromisoformat(source["checked_at_utc"].replace("Z", "+00:00")).utcoffset() == timedelta(0)
    assert datetime.fromisoformat(source["label_updated_on"]).date().isoformat() == source["label_updated_on"]
    assert isinstance(source["label_version"], int)
    assert json.loads(json.dumps(profile, ensure_ascii=False, allow_nan=False)) == profile


@pytest.mark.parametrize(("original", "alternate"), [
    (CAFFEINE, "Cn1cnc2c1c(=O)n(C)c(=O)n2C"),
    (ACETAMINOPHEN, "Oc1ccc(NC(C)=O)cc1"),
])
def test_equivalent_atom_order_matches_without_name_or_parent_heuristics(original, alternate):
    assert profiles.get_clinical_profile(original) == profiles.get_clinical_profile(alternate)
    assert profiles.get_clinical_profile("  " + alternate + "  ") == profiles.get_clinical_profile(original)


@pytest.mark.parametrize("smiles", [
    None, {}, [], 1, True, "", "caffeine", "acetaminophen", "not-smiles",
    CAFFEINE + " caffeine", ACETAMINOPHEN + " |$label$|", "C*",
    CAFFEINE + ".[Cl-]", CAFFEINE + ".O", ACETAMINOPHEN + ".[Na+]",
    CAFFEINE + ".O=C(O)CC(O)(CC(=O)O)C(=O)O",  # citrate mixture is not caffeine base
    "[13CH3]n1c(=O)c2c(ncn2C)n(C)c1=O", "[13CH3]C(=O)Nc1ccc(O)cc1",
    "CC(=O)Nc1ccc([O-])cc1", "CC(=O)[NH2+]c1ccc(O)cc1",
    "Nc1ccc(O)cc1", "Cn1c(=O)c2[nH]cnc2n(C)c1=O",  # related impurities
    "CCO", "C[C@H](O)F", "C[C@@H](O)F",
    "[C@H3]C(=O)Nc1ccc(O)cc1",  # redundant invalid stereo must not be dropped
])
def test_invalid_or_nonidentical_graphs_have_no_inherited_clinical_profile(smiles):
    assert profiles.get_clinical_profile(smiles) is None


@pytest.mark.parametrize("smiles", [CAFFEINE, ACETAMINOPHEN])
def test_returned_nested_snapshot_is_detached_and_never_becomes_customer_or_study_validation(smiles):
    profile = profiles.get_clinical_profile(smiles)
    assert profile is not None
    original = deepcopy(profile)
    profile["warnings"]["ko"].clear()
    profile["sources"][0]["url"] = "https://example.org/changed"
    profile["identity_scope"]["material_identity_verified"] = True
    assert profiles.get_clinical_profile(smiles) == original
    assert original["identity_scope"]["method"] == "exact_full_graph"
    assert original["identity_scope"]["related_structure_inheritance"] is False
    assert original["identity_scope"]["material_identity_verified"] is False
    assert original["provenance"]["raw_provider_response"] is False
    assert original["provenance"]["original_clinical_studies_reviewed"] is False
    assert original["provenance"]["independent_validation_performed"] is False
    assert original["provenance"]["clinical_validation_established"] is False
    assert original["provenance"]["customer_product_verified"] is False
    assert original["provenance"]["approval_status"] == "not_assessed"
    assert original["provenance"]["live_retrieval_performed"] is False
    assert original["knowledge_gaps"] == {"synthesis": "not_assessed", "genotoxicity": "not_assessed"}
    encoded = json.dumps(original, ensure_ascii=False).lower()
    assert "fda-approved" not in encoded and "fda approved" not in encoded
    assert "임상적으로 검증" not in encoded


def test_caffeine_conditional_excess_warning_occasional_use_and_age_are_preserved():
    profile = profiles.get_clinical_profile(CAFFEINE)
    assert profile is not None
    assert profile["product_scope"]["ingredient_form"] == "caffeine base"
    assert profile["product_scope"]["strength"] == "200 mg per tablet"
    assert profile["sources"][0]["label_updated_on"] == "2026-01-28"
    assert profile["sources"][0]["label_version"] == 6
    ko, en = " ".join(profile["warnings"]["ko"]), " ".join(profile["warnings"]["en"])
    assert "과량" in ko and "때때로" in ko and "12세 미만" in ko and "수면" in ko
    assert "Excess caffeine may" in en and "sometimes" in en and "younger than 12" in en
    assert "occasional use" in " ".join(profile["uses"]["en"])
    assert "가끔" in " ".join(profile["uses"]["ko"])
    assert "common adverse" not in en.lower() and "흔한 부작용" not in ko
    assert "과민반응" not in ko and "짜증" in ko
    assert "apnea" not in json.dumps(profile).lower()


def test_acetaminophen_liver_conditions_and_separate_unquantified_skin_warning_are_preserved():
    profile = profiles.get_clinical_profile(ACETAMINOPHEN)
    assert profile is not None
    assert profile["product_scope"]["strength"] == "500 mg per gelcap"
    assert profile["sources"][0]["label_updated_on"] == "2026-09-11"
    assert profile["sources"][0]["label_version"] == 11
    ko, en = profile["warnings"]["ko"], profile["warnings"]["en"]
    assert all(term in ko[0] for term in ("과량", "중복", "사용 중 매일 술 3잔 이상", "조건부"))
    assert all(term in en[0] for term in ("excessive", "concurrent", "three or more alcoholic drinks daily during use"))
    assert "발생 빈도는 제시하지" in ko[1] and "no frequency estimate" in en[1]
    assert "즉시 진료" in ko[1] and "immediately" in en[1]
    assert "common" not in " ".join(en).lower()
    # Strength is product identity metadata, not an administration recommendation.
    narrative = json.dumps({key: profile[key] for key in ("uses", "warnings")}, ensure_ascii=False)
    assert not any(number in narrative for number in ("4,000", "4000", "24", "6 hours", "2 gelcaps"))


def test_profiles_do_not_perform_network_access(monkeypatch):
    import socket

    def unexpected_network(*_args, **_kwargs):
        raise AssertionError("Offline curated references must not make network requests")

    monkeypatch.setattr(socket, "create_connection", unexpected_network)
    assert profiles.get_clinical_profile(CAFFEINE)
    assert profiles.get_clinical_profile(ACETAMINOPHEN)


def test_rdkit_unavailable_does_not_fall_back_to_names_or_unparsed_text(monkeypatch):
    import builtins

    original_import = builtins.__import__

    def unavailable(name, *args, **kwargs):
        if name == "rdkit":
            raise ImportError("Synthetic missing RDKit")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unavailable)
    assert profiles.get_clinical_profile(CAFFEINE) is None
