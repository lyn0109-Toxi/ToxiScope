"""Curated public assay summaries, not a safety or regulatory classification.

This offline snapshot traces reported endpoints and their qualifications. It is
not a complete review, an independent replication, or customer sample evidence.
An authority opinion can cite older studies; source groups retain that context.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any


DATASET_VERSION = "curated-genotoxicity-studies.v1"
SOURCE_CHECKED_ON = "2026-12-04"

CHEMICAL_REFERENCES = (
    {"chemical_id": "4-aminophenol", "name": "4-Aminophenol", "name_ko": "4-아미노페놀",
     "aliases": ["4-aminophenol", "p-aminophenol", "4-아미노페놀"],
     "cas": "123-30-8", "pubchem_cid": 403, "smiles": "Nc1ccc(O)cc1",
     "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/403", "identity_verified": False},
    {"chemical_id": "salicylic-acid", "name": "Salicylic Acid", "name_ko": "살리실산",
     "aliases": ["salicylic acid", "2-hydroxybenzoic acid", "살리실산"],
     "cas": "69-72-7", "pubchem_cid": 338, "smiles": "O=C(O)c1ccccc1O",
     "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/338", "identity_verified": False},
    {"chemical_id": "theophylline", "name": "Theophylline", "name_ko": "테오필린",
     "aliases": ["theophylline", "1,3-dimethylxanthine", "테오필린"],
     "cas": "58-55-9", "pubchem_cid": 2153, "smiles": "Cn1c(=O)c2[nH]cnc2n(C)c1=O",
     "structure_source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/2153", "identity_verified": False},
)

_CHEMICALS = {reference["chemical_id"]: reference for reference in CHEMICAL_REFERENCES}
_NIHS_4AP = {
    "source_id": "nihs-mhlw-4ap-summary", "publisher": "NIHS / MHLW, Japan",
    "title": "4-Aminophenol — summarized data from the studies", "date": None,
    "url": "https://dra4.nihs.go.jp/mhlw_data/home/file/file123-30-8.html",
    "access_kind": "public_government_study_summary",
}
_SCCS_4AP = {
    "source_id": "sccs-1409-11", "publisher": "European Commission / SCCS",
    "title": "Opinion on p-Aminophenol (SCCS/1409/11)", "date": "2011-12-13/2011-12-14",
    "url": "https://ec.europa.eu/health/scientific_committees/consumer_safety/docs/sccs_o_078.pdf",
    "access_kind": "public_full_authority_opinion",
}
_SCCS_SA_2018 = {
    "source_id": "sccs-1601-18", "publisher": "European Commission / SCCS",
    "title": "Opinion on salicylic acid — Submission I (SCCS/1601/18)", "date": "2018-12-21",
    "version_note": "Corrigendum of 20–21 June 2019",
    "url": "https://health.ec.europa.eu/system/files/2021-08/sccs_o_223_0.pdf",
    "access_kind": "public_full_authority_opinion",
}
_SCCS_SA_2023 = {
    "source_id": "sccs-1646-22", "publisher": "European Commission / SCCS",
    "title": "Opinion on salicylic acid (SCCS/1646/22)", "date": "2023-06-06/2023-06-07",
    "url": "https://health.ec.europa.eu/system/files/2023-06/sccs_o_268.pdf",
    "access_kind": "public_full_authority_opinion",
}
_NTP_TH = {
    "source_id": "ntp-tr473", "publisher": "US National Toxicology Program / NIEHS",
    "title": "Toxicology and Carcinogenesis Studies of Theophylline in F344/N Rats and B6C3F1 Mice (Feed and Gavage Studies)",
    "date": "1998-08",
    "url": "https://ntp.niehs.nih.gov/publications/reports/tr/tr473",
    "access_kind": "public_official_report_abstract_and_summary",
}


def _study(study_id: str, chemical_id: str, group: str, source: dict[str, Any], *,
           study_type: str, assay: str, endpoint: str, system: str,
           result: str, summary: str, locator: str, reference: str,
           species: str | None = None, s9: str | None = None,
           route: str | None = None, dose: str | None = None,
           time: str | None = None, study_date: str | None = None,
           qualification: str | None = None, limitations: tuple[str, ...] = ()) -> dict[str, Any]:
    chemical = _CHEMICALS[chemical_id]
    form = {"4-aminophenol": "free base", "salicylic-acid": "free acid",
            "theophylline": "theophylline (CAS 58-55-9)"}[chemical_id]
    source_record = deepcopy(source)
    source_record.update(locator=locator, original_study_reviewed=False)
    return {
        "study_id": study_id, "chemical_id": chemical_id, "source_group_id": group,
        "test_article": {"name": chemical["name"], "cas": chemical["cas"], "form": form},
        "study_type": study_type, "assay": assay, "endpoint": endpoint,
        "test_system": system, "species": species, "metabolic_activation": s9,
        "route": route, "dose_text": dose, "exposure_time": time,
        "study_date": study_date, "study_reference": reference,
        "reported_result": result, "result_summary": summary,
        "reporter_qualification": qualification, "limitations": list(limitations),
        "source": source_record, "source_checked_on": SOURCE_CHECKED_ON,
        "customer_impurity_presence_established": False,
    }


STUDY_RECORDS = (
    _study("4ap-nihs-bacterial", "4-aminophenol", "nihs-4ap-screening-summary", _NIHS_4AP,
        study_type="in_vitro", assay="세균 복귀돌연변이 시험", endpoint="bacterial_reverse_mutation",
        system="S. typhimurium TA100/TA1535/TA98/TA1537; E. coli WP2uvrA",
        species="Salmonella typhimurium; Escherichia coli", s9="with_and_without_S9",
        result="negative", summary="해당 균주·조건에서 복귀돌연변이 증가가 보고되지 않았습니다.",
        dose="균주·조건별 농도 범위; 최대 2000 또는 5000 µg/plate", time=None,
        locator="§2 Genetic Toxicity, §2-1 Bacterial test", reference="NIHS/MHLW screening summary; study date unreported",
        qualification="전배양법; DMSO; 요약에 GLP 준수로 기재",
        limitations=("일부 고농도에서 독성이 관찰되었습니다.", "이 균주 결과를 다른 유전독성 종말점의 음성으로 확대하지 않습니다.")),
    _study("4ap-nihs-chl-aberration", "4-aminophenol", "nihs-4ap-screening-summary", _NIHS_4AP,
        study_type="in_vitro", assay="포유류 세포 염색체 이상 시험", endpoint="chromosomal_aberration",
        system="Chinese hamster lung CHL/IU cells", species="Chinese hamster", s9="with_and_without_S9",
        result="positive", summary="−S9에서 구조적 염색체 이상 증가; +S9 결과는 용량 의존성이 없어 요약상 불명확합니다.",
        dose="−S9: 연속 0.0025–0.010 mg/mL; 단시간 0.013–0.025 mg/mL; +S9: 0.28–1.1 mg/mL",
        locator="§2 Genetic Toxicity, §2-2 Chromosomal aberration test", reference="NIHS/MHLW screening summary; study date unreported",
        qualification="OECD 473; 요약에 GLP 준수로 기재",
        limitations=("+S9의 일부 농도에서 증가했으나 용량 의존성은 없었습니다.", "배수성 증가는 보고되지 않았습니다.")),
    _study("4ap-sccs-tk-1995", "4-aminophenol", "4ap-sccs-ref83-1995", _SCCS_4AP,
        study_type="in_vitro", assay="마우스 림프종 tk 유전자 돌연변이 시험", endpoint="mammalian_tk_mutation",
        system="L5178Y tk+/− mouse lymphoma cells", species="Mouse", s9="without_S9",
        result="positive", summary="돌연변이 빈도 증가; 작은 집락의 증가는 염색체 손상 가능성을 시사했습니다.",
        dose="4–12 µg/mL", time="4 h 처리; 48 h 발현",
        locator="§3.3.6.1, printed pp.19–20, Ref.83", reference="Majeska et al., 1995; SCCS Ref.83",
        qualification="SCCS: 제한적 확인용 가치",
        limitations=("순도·배치·동시 양성대조 누락; 비GLP·비OECD 연구로 평가되었습니다.",)),
    _study("4ap-sccs-mouse-micronucleus", "4-aminophenol", "4ap-cit-7757-mas-1992", _SCCS_4AP,
        study_type="in_vivo", assay="골수 적혈구 소핵 시험", endpoint="erythrocyte_micronucleus",
        system="Swiss OF1 mouse bone marrow", species="Mouse", route="single_oral_dose",
        result="positive", summary="골수 소핵 적혈구 증가가 보고되었습니다.",
        dose="170, 250, 500 mg/kg bw", time="투여 후 24/48 h 채취", study_date="1991-11-26/1992-05-05",
        locator="§3.3.6.2, printed pp.25–26, Ref.88", reference="CIT report 7757 MAS (CIAUL 91053), May 1992",
        qualification="OECD 474 (1983); GLP",
        limitations=("48 h에 골수 세포독성이 관찰되었으며 순도는 기재되지 않았습니다.",)),
    _study("4ap-sccs-rat-micronucleus", "4-aminophenol", "4ap-cit-12269-tcr-1995", _SCCS_4AP,
        study_type="in_vivo", assay="골수 적혈구 소핵 시험", endpoint="erythrocyte_micronucleus",
        system="Sprague-Dawley Crl CD(SD)BR rat bone marrow", species="Rat", route="oral_gavage",
        result="negative", summary="시험한 반복투여 조건에서 소핵 적혈구 증가가 보고되지 않았습니다.",
        dose="12, 30 mg/kg bw/day", time="13주 투여; 91일 채취", study_date="1994-09/1994-12",
        locator="§3.3.6.2, printed p.28, Ref.91", reference="CIT report 12269 TCR (95/2/022), August 1995",
        qualification="GLP; 해당 용량·시험 조건에 한정한 음성",
        limitations=("SCCS는 낮은 반복 용량이 단회 고용량보다 검출에 덜 적합할 수 있다고 지적했습니다.",
                     "순도와 동시 대조군의 설명은 평가서에 기재되지 않았습니다.")),
    _study("sa-japan-2000-bacterial", "salicylic-acid", "sa-japan-2000-bacterial", _SCCS_SA_2018,
        study_type="in_vitro", assay="세균 복귀돌연변이 시험", endpoint="bacterial_reverse_mutation",
        system="S. typhimurium TA100/TA1535/TA98/TA1537; E. coli WP2uvrA/pKM101",
        species="Salmonella typhimurium; Escherichia coli", s9="with_and_without_S9",
        result="negative", summary="해당 시험에서 복귀돌연변이 증가는 보고되지 않았습니다.", dose="최대 5000 µg/plate",
        locator="§3.3.7, printed pp.37–38", reference="Ministry of Labour/Japan, 2000 (reference year)",
        qualification="SCCS가 검토한 요약 표; 독성 관찰",
        limitations=("GLP, 수행기관·실시일 및 대조자료가 불명확합니다.",)),
    _study("sa-kuboyama-fujii-1992-rec", "salicylic-acid", "sa-kuboyama-fujii-1992", _SCCS_SA_2018,
        study_type="in_vitro", assay="세균 Rec DNA 손상 반응 시험", endpoint="bacterial_rec_response",
        system="Bacillus subtilis H17 (Rec+) / M45 (Rec−)", species="Bacillus subtilis",
        result="positive", summary="농도 관련 Rec 반응이 보고되었습니다.", dose="1–5 mg/disc",
        locator="Table 16, printed p.39", reference="Kuboyama and Fujii, 1992",
        qualification="SCCS: 제한적 가치; 세균 복귀돌연변이 시험과 구분",
        limitations=("비GLP; 검증된 OECD 시험이 아니며 대사활성화 조건은 명확하지 않습니다.", "살리실산나트륨 결과를 이 물질에 전용하지 않습니다.")),
    _study("sa-rcc-2008-tk", "salicylic-acid", "sa-rcc-1167700-2008", _SCCS_SA_2023,
        study_type="in_vitro", assay="마우스 림프종 TK 유전자 돌연변이 시험", endpoint="mammalian_tk_mutation",
        system="L5178Y TK+/− mouse lymphoma cells", species="Mouse", s9="with_and_without_S9",
        result="negative", summary="SCCS는 세포독성·평행배양 결과를 고려하여 전체적으로 음성으로 해석했습니다.",
        dose="최대 1400 µg/mL", time="±S9 4 h; −S9 24 h", study_date="2008-05/2008-08",
        locator="§3.5.6, printed p.38; same study described in SCCS/1601/18 pp.39–40",
        reference="RCC 2008b, study 1167700, report dated 27 August 2008",
        qualification="이전 평가서의 동일 연구 재인용; 새 반복시험이 아님",
        limitations=("한 배양에서 경향이 있었으나 1400 µg/mL 상대생존성장은 10% 미만이고 평행배양에서 재현되지 않았습니다.",)),
    _study("sa-ishidate-1983-aberration", "salicylic-acid", "sa-ishidate-1983-aberration", _SCCS_SA_2023,
        study_type="in_vitro", assay="포유류 세포 염색체 이상 시험", endpoint="chromosomal_aberration",
        system="Chinese hamster fibroblast cells", species="Chinese hamster",
        result="positive", summary="신청자가 양성으로 보고한 결과이며 SCCS가 원논문으로 확인한 결과는 아닙니다.",
        dose="1 및 1.25 mg/mL", time="48 h",
        locator="§3.5.6, printed p.39", reference="Ishidate et al., 1983 as cited in the opinion",
        qualification="applicant_reported; original_not_supplied",
        limitations=("원논문이 SCCS에 제출되지 않아 검증되지 않았다는 지적을 함께 유지합니다.",)),
    _study("sa-giri-1996-mouse-ca-sce", "salicylic-acid", "sa-giri-1996-mouse-ca-sce", _SCCS_SA_2023,
        study_type="in_vivo", assay="골수 염색체 이상·자매염색분체 교환 시험", endpoint="chromosomal_aberration_and_sce",
        system="Mouse bone marrow", species="Mouse",
        result="negative", summary="SCCS는 살리실산의 해당 생체 내 CA/SCE 결과를 음성으로 해석했습니다.",
        locator="§3.5.6, printed p.39", reference="Giri, Adhikari and Khan, 1996",
        qualification="원논문 대신 SCCS의 연구별 해석을 추적",
        limitations=("경로·용량은 이 요약에 배정하지 않았으며 염·유도체 결과를 전용하지 않습니다.",)),
    _study("th-ntp-bacterial", "theophylline", "ntp-tr473-genetic-toxicology", _NTP_TH,
        study_type="in_vitro", assay="세균 복귀돌연변이 시험", endpoint="bacterial_reverse_mutation",
        system="S. typhimurium TA97/TA98/TA100/TA1535", species="Salmonella typhimurium", s9="with_and_without_S9",
        result="negative", summary="해당 균주·조건에서 돌연변이 반응은 음성으로 보고되었습니다.",
        locator="HTML Genetic toxicology; Studies — Genetic Toxicology, Salmonella row", reference="NTP TR-473 genetic toxicology program",
        limitations=("개별 농도·노출시간은 이 공개 요약에서 추출하지 않았습니다.",)),
    _study("th-ntp-cho-sce", "theophylline", "ntp-tr473-genetic-toxicology", _NTP_TH,
        study_type="in_vitro", assay="자매염색분체 교환 시험", endpoint="sister_chromatid_exchange",
        system="Chinese hamster ovary cells", species="Chinese hamster", s9="with_and_without_S9",
        result="positive", summary="−S9 조건에서만 자매염색분체 교환 양성이 보고되었습니다.",
        locator="HTML Genetic toxicology; Studies — Genetic Toxicology, cultured CHO SCE row", reference="NTP TR-473 genetic toxicology program",
        qualification="positive_only_without_S9",
        limitations=("SCE 반응을 유전자 돌연변이 또는 염색체 이상 결과와 동일시하지 않습니다.",)),
    _study("th-ntp-cho-aberration", "theophylline", "ntp-tr473-genetic-toxicology", _NTP_TH,
        study_type="in_vitro", assay="염색체 이상 시험", endpoint="chromosomal_aberration",
        system="Chinese hamster ovary cells", species="Chinese hamster", s9="with_and_without_S9",
        result="negative", summary="±S9에서 염색체 이상 시험은 음성으로 보고되었습니다.",
        locator="HTML Genetic toxicology; Studies — Genetic Toxicology, cultured CHO aberrations row", reference="NTP TR-473 genetic toxicology program",
        limitations=("같은 세포의 SCE 양성 결과를 덮어쓰는 전체 판정이 아닙니다.",)),
    _study("th-ntp-mouse-marrow-sce", "theophylline", "ntp-tr473-genetic-toxicology", _NTP_TH,
        study_type="in_vivo", assay="골수 자매염색분체 교환 시험", endpoint="sister_chromatid_exchange",
        system="Mouse bone marrow", species="Mouse",
        result="positive", summary="23 h 채취에서 양성이 보고되었으나 반복되지 않아 미확인 상태입니다.", time="23 h 채취",
        locator="HTML Genetic toxicology, mouse marrow SCE; Studies — Genetic Toxicology", reference="NTP TR-473 genetic toxicology program",
        qualification="unconfirmed; not_repeated",
        limitations=("단회 양성 반응이며 확인 시험이 수행되지 않았다고 명시합니다.",)),
    _study("th-ntp-mouse-marrow-aberration", "theophylline", "ntp-tr473-genetic-toxicology", _NTP_TH,
        study_type="in_vivo", assay="골수 염색체 이상 시험", endpoint="chromosomal_aberration",
        system="Mouse bone marrow", species="Mouse",
        result="negative", summary="표준 및 연장 노출 프로토콜의 염색체 이상 시험은 음성으로 보고되었습니다.",
        locator="HTML Genetic toxicology; Studies — Genetic Toxicology, mouse marrow aberrations row", reference="NTP TR-473 genetic toxicology program",
        qualification="standard_and_extended_protocols",
        limitations=("표준·연장 조건을 포괄한 보고 요약이며 독립 연구 수를 뜻하지 않습니다.",)),
    _study("th-ntp-peripheral-micronucleus", "theophylline", "ntp-tr473-genetic-toxicology", _NTP_TH,
        study_type="in_vivo", assay="말초혈액 적혈구 소핵 시험", endpoint="erythrocyte_micronucleus",
        system="Male and female mouse peripheral blood", species="Mouse", route="feed_and_oral_gavage",
        result="negative", summary="14주 사료·경구위관 투여 연구 모두 유의한 소핵 증가가 보고되지 않았습니다.", time="14주 투여",
        locator="HTML Genetic toxicology; Studies — Genetic Toxicology, feed/gavage micronucleus rows", reference="NTP TR-473 genetic toxicology program",
        qualification="summary_of_multiple_feed_and_gavage_variants",
        limitations=("복수 투여 변형의 요약 1행이며 단일 프로토콜이나 독립 반복검증으로 해석하지 않습니다.",)),
)
