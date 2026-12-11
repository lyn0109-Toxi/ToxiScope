"""Curated material facts with form, grade and claim-level source boundaries."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

SCHEMA = "excipient-material-profiles.v1"
PROFILE_FILES = (
    "excipient_profiles_small.json",
    "excipient_profiles_polysaccharides.json",
    "excipient_profiles_polymers.json",
)
FACTORS = ("moisture", "heat", "light", "oxidation", "ph", "mechanical")
STATUSES = ("sensitive", "conditional", "not_established")

# Public reference graphs illustrate the parent glycosidic linkage. They are
# deliberately not used as a complete polymer graph or to calculate its mass.
_CELLOBIOSE = "C([C@@H]1[C@H]([C@@H]([C@H]([C@@H](O1)O[C@@H]2[C@H](O[C@H]([C@@H]([C@H]2O)O)O)CO)O)O)O)O"
_MALTOSE = "C([C@@H]1[C@H]([C@@H]([C@H]([C@H](O1)O[C@@H]2[C@H](O[C@H]([C@@H]([C@H]2O)O)O)CO)O)O)O)O"
_CELLULOSE_IDS = {"microcrystalline-cellulose", "croscarmellose-sodium",
                  "hydroxypropyl-methylcellulose", "methylcellulose"}
_STARCH_IDS = {"starch", "pregelatinized-starch", "sodium-starch-glycolate"}


def _add_illustration(identifier: str, profile: dict) -> None:
    structure = profile["structure"]
    if structure.get("illustration"):
        return
    if structure["kind"] != "polymer":
        return
    if identifier in _CELLULOSE_IDS | _STARCH_IDS:
        cellulose = identifier in _CELLULOSE_IDS
        cid = 10712 if cellulose else 6255
        source_id = f"structure-pubchem-{cid}"
        source = {"id": source_id, "title": "PubChem: beta-cellobiose" if cellulose else "PubChem: beta-maltose",
                  "url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
                  "accessed": "2026-12-11", "source_type": "database"}
        if not any(item["id"] == source_id for item in profile["sources"]):
            profile["sources"].append(source)
        structure["illustration"] = {
            "smiles": _CELLOBIOSE if cellulose else _MALTOSE,
            "scope": "parent_backbone_fragment",
            "title": {"ko": "β(1→4) 셀룰로오스 골격 예시" if cellulose else "α(1→4) 전분 골격 예시",
                      "en": "Illustrative beta(1→4) cellulose backbone" if cellulose else "Illustrative alpha(1→4) starch backbone"},
            "caption": {
                "ko": ("셀로비오스의 두 당 단위로 부모 골격의 결합을 보여줍니다. " if cellulose else
                       "말토스의 두 당 단위로 부모 골격의 결합을 보여줍니다. ") +
                      "실제 고분자의 사슬 길이·분지·치환기·가교는 표시하지 않습니다. 아래 치환 설명과 함께 확인하세요.",
                "en": ("Two sugar units in cellobiose illustrate the parent linkage. " if cellulose else
                       "Two sugar units in maltose illustrate the parent linkage. ") +
                      "Actual chain length, branching, substituents and crosslinks are omitted; read the substitution notes below.",
            }, "source_ids": [source_id, *structure.get("source_ids", [])],
        }
    elif identifier in {"polyvinylpyrrolidone", "crospovidone", "polyethylene-glycol-4000-6000"}:
        pvp = identifier in {"polyvinylpyrrolidone", "crospovidone"}
        crosslinked = identifier == "crospovidone"
        structure["illustration"] = {
            "smiles": "*CC(*)N1CCCC1=O" if pvp else "*CCO*",
            "scope": "repeat_unit_schematic",
            "title": {"ko": "PVP 반복 골격 모식도" if pvp else "PEG 반복단위 모식도",
                      "en": "PVP repeat-backbone schematic" if pvp else "PEG repeat-unit schematic"},
            "caption": {
                "ko": "별표(*)는 인접 반복단위로 이어지는 연결점입니다. 사슬 길이와 말단기는 생략했습니다." +
                      (" 크로스포비돈의 가교 구조는 표시하지 않은 부모 PVP 골격 예시입니다." if crosslinked else ""),
                "en": "Stars (*) mark connections to adjacent repeat units. Chain length and end groups are omitted." +
                      (" This parent PVP backbone omits crospovidone crosslinks." if crosslinked else ""),
            }, "source_ids": list(structure.get("source_ids", [])),
        }


def load_material_profiles() -> dict[str, dict]:
    profiles = {}
    data_dir = Path(__file__).parent / "data"
    files = [data_dir / filename for filename in PROFILE_FILES]
    files.extend(sorted(data_dir.glob("excipient_profiles_expansion_*.json")))
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema") != SCHEMA:
            raise ValueError(f"Unsupported material-profile schema: {path.name}")
        for identifier, data in payload["profiles"].items():
            if identifier in profiles:
                raise ValueError(f"Duplicate material profile: {identifier}")
            profile = deepcopy(data)
            _add_illustration(identifier, profile)
            profiles[identifier] = profile
    return profiles


def profile_fingerprint(profile: dict) -> str:
    return hashlib.sha256(json.dumps(profile, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def structure_view(profile: dict, variant_index: int = 0) -> dict:
    """Return a labelled graph; illustrative polymer graphs never supply mass."""
    variants = profile["identity_variants"]
    if not 0 <= variant_index < len(variants):
        raise ValueError("unknown_material_variant")
    variant = variants[variant_index]
    illustration = variant.get("illustration") or profile["structure"].get("illustration")
    if illustration and (profile["structure"]["kind"] == "polymer" or not variant.get("smiles")):
        return deepcopy(illustration)
    if profile["structure"]["kind"] == "polymer" or not variant.get("smiles"):
        return {
            "smiles": None, "scope": "composition_description",
            "title": {"ko": "조성·구조 설명", "en": "Composition and structure"},
            "caption": deepcopy(profile["structure"]["description"]),
            "source_ids": list(profile["structure"].get("source_ids", [])),
        }
    caption = {"ko": "선택한 참고 화학종의 2D 구조입니다. 상용 등급의 조성·수화 상태는 별도로 확인하세요.",
               "en": "2D structure of the selected reference species. Verify commercial-grade composition and hydration separately."}
    units = variant.get("graph_formula_units", 1)
    if units != 1:
        caption["ko"] += f" 그림은 화학식 단위 {units}개를 표시하며, 분자량 수치는 화학식 단위 1개 기준입니다."
        caption["en"] += f" The graph shows {units} formula units; the displayed molar mass is per formula unit."
    return {
        "smiles": variant.get("smiles"), "scope": "reference_chemical_species",
        "title": deepcopy(variant["name"]),
        "caption": caption,
        "source_ids": list(variant.get("source_ids", [])),
    }


def validate_material_profile(profile: dict) -> list[str]:
    """Check curation completeness and source links, not scientific truth."""
    errors = []
    sources = profile.get("sources", [])
    source_ids = {source.get("id") for source in sources}
    if len(source_ids) != len(sources) or None in source_ids:
        errors.append("duplicate_or_missing_source_id")
    for source in sources:
        if (not source.get("url", "").startswith("https://") or not source.get("title")
                or not source.get("accessed") or not source.get("source_type")):
            errors.append("invalid_source")

    def claim_sources(claim, required=True):
        ids = claim.get("source_ids", [])
        if required and not ids:
            errors.append("unsourced_claim")
        if not set(ids) <= source_ids:
            errors.append("unknown_source_id")

    for variant in profile.get("identity_variants", []):
        claim_sources(variant)
        units = variant.get("graph_formula_units", 1)
        if not isinstance(units, int) or isinstance(units, bool) or units < 1:
            errors.append("invalid_graph_formula_units")
        if not variant.get("formula") or not all(variant.get("name", {}).get(locale) for locale in ("ko", "en")):
            errors.append("missing_bilingual_identity")
        mass = variant.get("molecular_weight", {})
        value = mass.get("value")
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0):
            errors.append("invalid_molecular_weight")
        if not all(mass.get("basis", {}).get(locale) for locale in ("ko", "en")) or mass.get("unit") != "g/mol":
            errors.append("missing_molecular_weight_basis")
        if "range_min" in mass or "range_max" in mass:
            low, high = mass.get("range_min"), mass.get("range_max")
            if not all(isinstance(item, (int, float)) and not isinstance(item, bool) and math.isfinite(item) for item in (low, high)) or not 0 < low <= high:
                errors.append("invalid_molecular_weight_range")
            if not mass.get("statistic"):
                errors.append("missing_molecular_weight_statistic")
    if not profile.get("identity_variants"):
        errors.append("missing_identity")
    if len(profile.get("physicochemical", [])) < 4:
        errors.append("insufficient_physicochemical_properties")
    for item in profile.get("physicochemical", []):
        claim_sources(item)
        for field in ("property", "value", "conditions"):
            if not all(item.get(field, {}).get(locale) for locale in ("ko", "en")):
                errors.append("missing_bilingual_property")
    factors = [item.get("factor") for item in profile.get("vulnerabilities", [])]
    if len(factors) != len(FACTORS) or set(factors) != set(FACTORS):
        errors.append("incomplete_environment_factors")
    for item in profile.get("vulnerabilities", []):
        if item.get("status") not in STATUSES:
            errors.append("invalid_environment_status")
        claim_sources(item, required=item.get("status") != "not_established")
        for field in ("effect", "conditions", "handling"):
            if not all(item.get(field, {}).get(locale) for locale in ("ko", "en")):
                errors.append("missing_bilingual_environment_detail")
    for item in profile.get("incompatibilities", []):
        claim_sources(item)
    claim_sources(profile.get("structure", {}))
    structure = profile.get("structure", {})
    if structure.get("kind") not in {"discrete", "polymer", "mixture"}:
        errors.append("invalid_material_structure_kind")
    if not all(structure.get("description", {}).get(locale) for locale in ("ko", "en")):
        errors.append("missing_bilingual_structure")
    if structure.get("illustration"):
        illustration = structure["illustration"]
        claim_sources(illustration)
        if not illustration.get("scope") or not all(illustration.get(field, {}).get(locale)
                                                    for field in ("title", "caption") for locale in ("ko", "en")):
            errors.append("unlabelled_structure_illustration")
    claim_sources(profile.get("storage", {}))
    if not all(profile.get("storage", {}).get(locale) for locale in ("ko", "en")):
        errors.append("missing_bilingual_storage")
    return sorted(set(errors))
