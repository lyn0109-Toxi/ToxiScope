"""Small, manually checked public-source inventory, not licensed monographs.

Only source-supported names/associations are recorded. Reference-standard lists
and example chromatograms do not provide complete specifications or limits.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any


CATALOGUE_VERSION = "public-compendial-sources.v2"
SOURCE_CHECKED_ON = "2026-12-03"
_CAFFEINE_CHECKED_ON = "2026-12-04"
_CAFFEINE_PUG_QUERY = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/2519,2153/property/IUPACName,SMILES,ConnectivitySMILES/JSON"

PARENTS: tuple[dict[str, Any], ...] = (
    {"id": "acetaminophen", "name": "Acetaminophen / Paracetamol",
     "aliases": ("acetaminophen", "paracetamol", "아세트아미노펜"),
     "smiles": "CC(=O)Nc1ccc(O)cc1", "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983"},
    {"id": "aspirin", "name": "Aspirin / Acetylsalicylic acid",
     "aliases": ("aspirin", "acetylsalicylic acid", "아스피린", "아세틸살리실산"),
     "smiles": "CC(=O)Oc1ccccc1C(=O)O", "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/2244"},
    {"id": "telmisartan", "name": "Telmisartan",
     "aliases": ("telmisartan", "텔미사르탄"),
     "smiles": "CCCc1nc2c(C)cc(-c3nc4ccccc4n3C)cc2n1Cc1ccc(-c2ccccc2C(=O)O)cc1",
     "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/65999"},
    {"id": "caffeine", "name": "Caffeine", "aliases": ("caffeine", "카페인"),
     "smiles": "Cn1c(=O)c2c(ncn2C)n(C)c1=O", "cid": 2519,
     "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/2519",
     "structure_source_query_url": _CAFFEINE_PUG_QUERY,
     "raw_provider_smiles": "CN1C=NC2=C1C(=O)N(C(=O)N2C)C",
     "structure_checked_on": _CAFFEINE_CHECKED_ON},
)

AUTHORITIES = (
    {"id": "USP", "label": "USP–NF", "official_portal_url": "https://online.uspnf.com/"},
    {"id": "Ph.Eur.", "label": "Ph. Eur. (EP)", "official_portal_url": "https://crs.edqm.eu/"},
    {"id": "BP", "label": "British Pharmacopoeia", "official_portal_url": "https://www.pharmacopoeia.com/"},
    {"id": "KP", "label": "대한민국약전", "official_portal_url": "https://nedrug.mfds.go.kr/cntnts/158"},
)

_STRUCTURES = {
    "4-Aminophenol": {"smiles": "Nc1ccc(O)cc1", "cid": 403,
        "source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/403"},
    "Salicylic Acid": {"smiles": "O=C(O)c1ccccc1O", "cid": 338,
        "source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/338"},
    "Theophylline": {"smiles": "Cn1c(=O)c2[nH]cnc2n(C)c1=O", "cid": 2153,
        "source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/2153",
        "source_query_url": _CAFFEINE_PUG_QUERY,
        "raw_provider_smiles": "CN1C2=C(C(=O)N(C1=O)C)NC=N2"},
}


def _item(designation, role="reference_standard_mentioned", chemical_identity=None, *, checked_on=SOURCE_CHECKED_ON):
    structure = deepcopy(_STRUCTURES.get(chemical_identity))
    if structure:
        structure.update(checked_on=checked_on, identity_verified=False,
            scope="Separate PubChem name-linked reference graph; not verification of a pharmacopoeial standard, customer material, or formation of an impurity.")
    return {"designation": designation, "role": role, "chemical_identity": chemical_identity,
            "reference_structure": structure, "detected_in_customer_sample": None,
            "observation_status": "not_assessed", "customer_impurity_presence_established": False}


def _record(identifier, parent, authority, kind, title, url, material, dosage_form,
            edition, items, claim, *, year=None, monograph=None, catalogue_code=None, checked_on=SOURCE_CHECKED_ON):
    return {"record_id": identifier, "parent_id": parent, "pharmacopoeia": authority,
        "source_kind": kind, "title": title, "url": url,
        "publisher": {"USP": "United States Pharmacopeia", "Ph.Eur.": "EDQM / Council of Europe", "BP": "British Pharmacopoeia / MHRA"}[authority],
        "scope": {"material": material, "dosage_form": dosage_form},
        "edition_label": edition, "citation_year": year, "effective_edition": None,
        "edition_currentness": "not_verified", "source_checked_on": checked_on,
        "access_scope": "public_analytical_example" if kind == "official_analytical_example" else
            "public_reference_standard_record" if kind == "official_reference_standard_catalogue" else "public_preview_only",
        "monograph_id": monograph, "catalogue_code": catalogue_code,
        "impurities": items, "supported_claim": claim,
        "monograph_fulltext_reviewed": False, "limits": None, "requirement_status": "not_established",
        "chemical_identity_verified": False, "customer_impurity_presence_established": False,
        "not_established": ["현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.",
            "공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.",
            "불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.",
            "수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다."]}


PUBLIC_RECORDS = (
    _record("usp-apap-227", "acetaminophen", "USP", "official_general_chapter_preview",
        "〈227〉 4-Aminophenol in Acetaminophen-Containing Drug Products",
        "https://doi.usp.org/USPNF/USPNF_M8006_02_01.html", "drug_product", "Acetaminophen-containing drug products",
        "인용 연도 2017 · 유효 판 미확인", [_item("4-Aminophenol", "degradation_product_context", "4-Aminophenol")],
        "공개 서문은 아세트아미노펜의 가수분해로 생길 수 있는 4-아미노페놀을 다룹니다. 수치 기준과 전체 방법은 불러오지 않았습니다.", year=2017),
    _record("usp-apap-api", "acetaminophen", "USP", "official_monograph_preview", "Acetaminophen",
        "https://doi.usp.org/USPNF/USPNF_M150_05_01.html", "drug_substance", "Substance / API",
        "인용 연도 2022 · 유효 판 미확인", [_item("USP 4-Aminophenol RS", chemical_identity="4-Aminophenol")] +
            [_item(f"USP Acetaminophen Related Compound {letter} RS") for letter in ("B", "C", "D", "J")],
        "공개 미리보기의 표준품 목록에 4-Aminophenol 및 Related Compounds B/C/D/J가 표시됩니다. 전체 유연물질 규격은 확인하지 않았습니다.", year=2022),
    _record("usp-apap-tablets", "acetaminophen", "USP", "official_monograph_preview", "Acetaminophen Tablets",
        "https://doi.usp.org/USPNF/USPNF_M200_05_01.html", "drug_product", "Tablets",
        "인용 연도 2021 · 유효 판 미확인", [_item("USP 4-Aminophenol RS", chemical_identity="4-Aminophenol")],
        "정제 각조의 공개 표준품 목록에서 4-Aminophenol RS를 확인했습니다. 원료 각조의 목록이나 다른 제형에 그대로 적용하지 않습니다.", year=2021),
    _record("usp-aspirin-api", "aspirin", "USP", "official_monograph_preview", "Aspirin",
        "https://doi.usp.org/USPNF/USPNF_M6240_07_01.html", "drug_substance", "Substance / API",
        "인용 연도 2024 · 유효 판 미확인", [_item("USP Salicylic Acid RS", chemical_identity="Salicylic Acid")],
        "원료 각조 공개 미리보기에 Salicylic Acid RS가 연결됩니다. 표준품 목록만으로 전체 불순물 요구사항을 확정하지 않습니다.", year=2024),
    _record("usp-aspirin-tablets", "aspirin", "USP", "official_monograph_preview", "Aspirin Tablets",
        "https://doi.usp.org/USPNF/USPNF_M6290_02_01.html", "drug_product", "Tablets",
        "인용 연도 2019 · 유효 판 미확인", [_item("USP Salicylic Acid RS", chemical_identity="Salicylic Acid")],
        "정제 각조 공개 미리보기에 Salicylic Acid RS가 연결됩니다. 다른 제형·현행 기준의 확인이 필요합니다.", year=2019),
    _record("usp-telmisartan-api", "telmisartan", "USP", "official_monograph_preview", "Telmisartan",
        "https://doi.usp.org/USPNF/USPNF_M80812_05_01.html", "drug_substance", "Substance / API",
        "인용 연도 2020 · 유효 판 미확인", [_item("USP Telmisartan Related Compound B RS")],
        "원료 각조의 공개 표준품 목록은 Related Compound B를 표시합니다. 정제 각조의 A와 자동 대응하지 않습니다.", year=2020),
    _record("usp-telmisartan-tablets", "telmisartan", "USP", "official_monograph_preview", "Telmisartan Tablets",
        "https://doi.usp.org/USPNF/USPNF_M80815_08_01.html", "drug_product", "Tablets",
        "인용 연도 2023 · 유효 판 미확인", [_item("USP Telmisartan Related Compound A RS")],
        "정제 각조의 공개 표준품 목록은 Related Compound A를 표시합니다. 원료 각조·허용기준은 별도 검토 대상입니다.", year=2023),
)

_EDQM_ROWS = (
    ("edqm-apap-j", "acetaminophen", "Paracetamol impurity J CRS", "Y0001945", "0049"),
    ("edqm-apap-k", "acetaminophen", "Paracetamol impurity K CRS", "Y0001955", "0049"),
    ("edqm-aspirin-peak", "aspirin", "Acetylsalicylic acid for peak identification CRS", "Y0001460", "0309"),
    ("edqm-telmisartan-peak", "telmisartan", "Telmisartan for peak identification CRS", "Y0000649", "2154"),
    ("edqm-telmisartan-suitability", "telmisartan", "Telmisartan for system suitability CRS", "Y0001003", "2154"),
)
PUBLIC_RECORDS += tuple(_record(identifier, parent, "Ph.Eur.", "official_reference_standard_catalogue", title,
    f"https://crs.edqm.eu/db/4DCGI/View={code}", "general", "표준품명 기준 · 원료/제형 원문 범위 미확인",
    "공개 CRS 목록 · 약전 판 미확인", [_item(title)],
    f"공식 CRS 목록에서 해당 표준품 이름과 각조 {monograph}의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 확인하지 않았습니다.",
    monograph=monograph, catalogue_code=code) for identifier, parent, title, code, monograph in _EDQM_ROWS)

PUBLIC_RECORDS += (
    _record("bp-apap-tablets-example", "acetaminophen", "BP", "official_analytical_example", "Paracetamol Tablets — example chromatograms",
        "https://www.pharmacopoeia.com/content/monographs/Paracetamol-Tablets.pdf?preview=true", "drug_product", "Tablets",
        "BP 2025 분석 예시 · 현행 각조 아님", [_item("Impurity K", "example_peak_label")],
        "공식 분석 예시의 related-substances solution (5)에 K 피크가 표시됩니다. 해당 문자는 화학적 동일성이나 다른 약전의 K와 자동 연결하지 않습니다."),
    _record("bp-aspirin-tablets-example", "aspirin", "BP", "official_analytical_example", "Aspirin Tablets — example chromatogram",
        "https://www.pharmacopoeia.com/content/monographs/Aspirin-Tablets.pdf?preview=true", "drug_product", "Tablets",
        "BP 2025 분석 예시 · 현행 각조 아님", [_item("Impurity " + letter, "example_peak_label") for letter in "ABCDEF"],
        "공식 related-substances solution (3) 예시는 A–F 피크를 표시합니다. 참고용 예시이며 화학구조·전체 방법·허용기준은 확정하지 않습니다."),
    _record("bp-aspirin-impurity-rs", "aspirin", "BP", "official_reference_standard_catalogue", "Aspirin impurity standard BPCRS — leaflet",
        "https://www.pharmacopoeia.com/content/file/products/leaflets/BPCRS-Leaflet_Cat-1164_BPCRS4776_2.pdf", "drug_product",
        "Aspirin Tablets / Dispersible Tablets / Gastro-resistant Tablets", "BPCRS leaflet v02 · 2025-05-02 · 약전 판 아님",
        [_item("Aspirin impurity standard BPCRS")], "표준품 안내서는 지정 정제 제형의 사용을 설명합니다. 표준품의 구성 성분·개별 불순물 동일성·규격 한도·함량 규격은 확인하지 않았습니다.", catalogue_code="1164"),
    _record("bp-telmisartan-tablets-example", "telmisartan", "BP", "official_analytical_example", "Telmisartan Tablets — example chromatograms",
        "https://www.pharmacopoeia.com/content/monographs/Telmisartan-Tablets.pdf?preview=true", "drug_product", "Tablets",
        "BP 2018 분석 예시 · 과거 자료", [_item("Impurity " + letter, "example_peak_label") for letter in ("A", "E", "F", "B", "C")],
        "과거 정제 분석 예시에 A/E/F/B/C 피크가 표시됩니다. 현행 각조·화학적 동일성·수치 기준으로 적용하지 않습니다."),
)

PUBLIC_RECORDS += (
    _record("usp-caffeine-api", "caffeine", "USP", "official_monograph_preview", "Caffeine",
        "https://doi.usp.org/USPNF/USPNF_M11170_05_01.html", "drug_substance", "Substance / API",
        "인용 연도 2024 · 유효 판 미확인",
        [_item(f"USP Caffeine Related Compound {letter} RS") for letter in ("C", "D", "F")] +
            [_item("USP Theophylline RS", chemical_identity="Theophylline", checked_on=_CAFFEINE_CHECKED_ON)],
        "USP–NF 원료 각조의 공개 표준품 목록에 Caffeine Related Compounds C/D/F 및 Theophylline RS가 연결됩니다. C/D/F의 화학적 동일성·전체 불순물 목록·허용기준은 확인하지 않았습니다.",
        year=2024, checked_on=_CAFFEINE_CHECKED_ON),
    _record("edqm-caffeine-suitability", "caffeine", "Ph.Eur.", "official_reference_standard_catalogue",
        "Caffeine for system suitability CRS", "https://crs.edqm.eu/db/4DCGI/View=Y0000787",
        "general", "표준품명 기준 · 원료/제형 원문 범위 미확인", "공개 CRS 목록 · 약전 판 미확인",
        [_item("Caffeine for system suitability CRS")],
        "공식 CRS 목록에서 system suitability 표준품과 각조 0267/0268의 사용 연관을 확인했습니다. 구성 불순물의 개별 이름·구조·함량이나 전체 시험법·한도는 확인하지 않았습니다.",
        monograph="0267, 0268", catalogue_code="Y0000787", checked_on=_CAFFEINE_CHECKED_ON),
)

AUTHORITY_SOURCES = ({"source_id": "kp-mfds-2026-44", "pharmacopoeia": "KP",
    "source_kind": "official_authority_notice", "title": "대한민국약전 전부개정고시 — 식약처 고시 제2026-44호",
    "url": "https://mfds.go.kr/brd/m_211/view.do?seq=14975", "publisher": "식품의약품안전처",
    "notice_date": "2026-06-29", "source_checked_on": SOURCE_CHECKED_ON,
    "access_scope": "notice_metadata_only", "compound_specific": False,
    "supported_claim": "공식 고시와 의약품각조 제1부 별표의 배포 경로를 확인했습니다.",
    "not_established": ["별표 원문 다운로드를 읽지 못했습니다. 품목별 수재·불순물명·시험법·한도는 확인하지 않았습니다.",
                         "고시 경로의 확인은 현행 규격 전체 확인이나 품목의 KP 적합성 판정이 아닙니다."]},)
