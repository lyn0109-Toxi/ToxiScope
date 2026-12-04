"""Display-only English for exact, curated impurity/source wording.

Translations are gated by frozen record IDs, fields and original text. They do
not translate arbitrary records, uploaded text, source quotations or exports.
Every call reads the current interface language; no translated data is cached.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


_STUDY_EN = {
    "세균 복귀돌연변이 시험": "Bacterial reverse-mutation assay",
    "포유류 세포 염색체 이상 시험": "Mammalian-cell chromosomal-aberration assay",
    "마우스 림프종 tk 유전자 돌연변이 시험": "Mouse-lymphoma tk gene-mutation assay",
    "마우스 림프종 TK 유전자 돌연변이 시험": "Mouse-lymphoma TK gene-mutation assay",
    "골수 적혈구 소핵 시험": "Bone-marrow erythrocyte micronucleus assay",
    "세균 Rec DNA 손상 반응 시험": "Bacterial Rec DNA-damage-response assay",
    "골수 염색체 이상·자매염색분체 교환 시험": "Bone-marrow chromosomal-aberration and sister-chromatid-exchange assays",
    "자매염색분체 교환 시험": "Sister-chromatid-exchange assay",
    "염색체 이상 시험": "Chromosomal-aberration assay",
    "골수 자매염색분체 교환 시험": "Bone-marrow sister-chromatid-exchange assay",
    "골수 염색체 이상 시험": "Bone-marrow chromosomal-aberration assay",
    "말초혈액 적혈구 소핵 시험": "Peripheral-blood erythrocyte micronucleus assay",
    "해당 균주·조건에서 복귀돌연변이 증가가 보고되지 않았습니다.": "No increase in reverse mutations was reported for the tested strains and conditions.",
    "전배양법; DMSO; 요약에 GLP 준수로 기재": "Preincubation method; DMSO; the summary reports GLP compliance",
    "일부 고농도에서 독성이 관찰되었습니다.": "Toxicity was observed at some high concentrations.",
    "이 균주 결과를 다른 유전독성 종말점의 음성으로 확대하지 않습니다.": "These strain-specific findings are not extended to a negative conclusion for other genotoxicity endpoints.",
    "균주·조건별 농도 범위; 최대 2000 또는 5000 µg/plate": "Concentration ranges depended on strain and conditions; up to 2000 or 5000 µg/plate",
    "−S9에서 구조적 염색체 이상 증가; +S9 결과는 용량 의존성이 없어 요약상 불명확합니다.": "Structural chromosomal aberrations increased without S9; the summary describes the findings with S9 as unclear because they were not dose-dependent.",
    "OECD 473; 요약에 GLP 준수로 기재": "OECD 473; the summary reports GLP compliance",
    "+S9의 일부 농도에서 증가했으나 용량 의존성은 없었습니다.": "Increases occurred at some concentrations with S9, but were not dose-dependent.",
    "배수성 증가는 보고되지 않았습니다.": "No increase in polyploidy was reported.",
    "−S9: 연속 0.0025–0.010 mg/mL; 단시간 0.013–0.025 mg/mL; +S9: 0.28–1.1 mg/mL": "Without S9: continuous treatment, 0.0025–0.010 mg/mL; short treatment, 0.013–0.025 mg/mL; with S9: 0.28–1.1 mg/mL",
    "돌연변이 빈도 증가; 작은 집락의 증가는 염색체 손상 가능성을 시사했습니다.": "Mutation frequency increased; the increase in small colonies suggested possible chromosomal damage.",
    "SCCS: 제한적 확인용 가치": "SCCS: limited confirmatory value",
    "순도·배치·동시 양성대조 누락; 비GLP·비OECD 연구로 평가되었습니다.": "Purity, batch information and a concurrent positive control were missing; the study was assessed as non-GLP and non-OECD.",
    "4 h 처리; 48 h 발현": "4 h treatment; 48 h expression period",
    "골수 소핵 적혈구 증가가 보고되었습니다.": "An increase in micronucleated bone-marrow erythrocytes was reported.",
    "48 h에 골수 세포독성이 관찰되었으며 순도는 기재되지 않았습니다.": "Bone-marrow cytotoxicity was observed at 48 h; purity was not stated.",
    "투여 후 24/48 h 채취": "Sampling at 24/48 h after administration",
    "시험한 반복투여 조건에서 소핵 적혈구 증가가 보고되지 않았습니다.": "No increase in micronucleated erythrocytes was reported under the tested repeated-dose conditions.",
    "GLP; 해당 용량·시험 조건에 한정한 음성": "GLP; negative only for the tested doses and conditions",
    "SCCS는 낮은 반복 용량이 단회 고용량보다 검출에 덜 적합할 수 있다고 지적했습니다.": "SCCS noted that the low repeated doses might be less suitable for detecting an effect than a single high dose.",
    "순도와 동시 대조군의 설명은 평가서에 기재되지 않았습니다.": "The opinion did not describe purity or concurrent control groups.",
    "13주 투여; 91일 채취": "13 weeks of administration; sampling on day 91",
    "해당 시험에서 복귀돌연변이 증가는 보고되지 않았습니다.": "No increase in reverse mutations was reported in this assay.",
    "SCCS가 검토한 요약 표; 독성 관찰": "Summary table reviewed by SCCS; toxicity observed",
    "GLP, 수행기관·실시일 및 대조자료가 불명확합니다.": "GLP status, the testing institution and dates, and control data are unclear.",
    "최대 5000 µg/plate": "Up to 5000 µg/plate",
    "농도 관련 Rec 반응이 보고되었습니다.": "A concentration-related Rec response was reported.",
    "SCCS: 제한적 가치; 세균 복귀돌연변이 시험과 구분": "SCCS: limited value; distinct from a bacterial reverse-mutation assay",
    "비GLP; 검증된 OECD 시험이 아니며 대사활성화 조건은 명확하지 않습니다.": "Non-GLP; not a validated OECD assay, and the metabolic-activation conditions are unclear.",
    "살리실산나트륨 결과를 이 물질에 전용하지 않습니다.": "Findings for sodium salicylate are not transferred to this substance.",
    "SCCS는 세포독성·평행배양 결과를 고려하여 전체적으로 음성으로 해석했습니다.": "SCCS interpreted this assay as negative overall, considering cytotoxicity and the parallel-culture findings.",
    "이전 평가서의 동일 연구 재인용; 새 반복시험이 아님": "The same study is cited again from an earlier opinion; this is not a new repeat assay",
    "한 배양에서 경향이 있었으나 1400 µg/mL 상대생존성장은 10% 미만이고 평행배양에서 재현되지 않았습니다.": "A trend occurred in one culture, but relative total growth was below 10% at 1400 µg/mL and the finding was not reproduced in the parallel culture.",
    "최대 1400 µg/mL": "Up to 1400 µg/mL",
    "신청자가 양성으로 보고한 결과이며 SCCS가 원논문으로 확인한 결과는 아닙니다.": "The applicant reported a positive finding; SCCS did not verify it against the original publication.",
    "applicant_reported; original_not_supplied": "Applicant-reported; original publication not supplied",
    "원논문이 SCCS에 제출되지 않아 검증되지 않았다는 지적을 함께 유지합니다.": "Retain the qualification that the original publication was not submitted to SCCS and the finding was not verified.",
    "1 및 1.25 mg/mL": "1 and 1.25 mg/mL",
    "SCCS는 살리실산의 해당 생체 내 CA/SCE 결과를 음성으로 해석했습니다.": "SCCS interpreted these in-vivo chromosomal-aberration/SCE findings for salicylic acid as negative.",
    "원논문 대신 SCCS의 연구별 해석을 추적": "Tracks SCCS's study-specific interpretation rather than the original publication",
    "경로·용량은 이 요약에 배정하지 않았으며 염·유도체 결과를 전용하지 않습니다.": "Route and dose are not assigned in this summary; findings for salts or derivatives are not transferred.",
    "해당 균주·조건에서 돌연변이 반응은 음성으로 보고되었습니다.": "The mutagenicity response was reported as negative for the tested strains and conditions.",
    "개별 농도·노출시간은 이 공개 요약에서 추출하지 않았습니다.": "Individual concentrations and exposure times were not extracted from this public summary.",
    "−S9 조건에서만 자매염색분체 교환 양성이 보고되었습니다.": "A positive sister-chromatid-exchange finding was reported only without S9.",
    "positive_only_without_S9": "Positive only without S9",
    "SCE 반응을 유전자 돌연변이 또는 염색체 이상 결과와 동일시하지 않습니다.": "An SCE response is not equated with a gene-mutation or chromosomal-aberration finding.",
    "±S9에서 염색체 이상 시험은 음성으로 보고되었습니다.": "The chromosomal-aberration assay was reported as negative with and without S9.",
    "같은 세포의 SCE 양성 결과를 덮어쓰는 전체 판정이 아닙니다.": "This is not an overall conclusion that overrides the positive SCE finding in the same cells.",
    "23 h 채취에서 양성이 보고되었으나 반복되지 않아 미확인 상태입니다.": "A positive finding was reported at 23 h sampling, but remains unconfirmed because it was not repeated.",
    "unconfirmed; not_repeated": "Unconfirmed; not repeated",
    "단회 양성 반응이며 확인 시험이 수행되지 않았다고 명시합니다.": "The source specifies a single positive response for which no confirmatory assay was performed.",
    "23 h 채취": "Sampling at 23 h",
    "표준 및 연장 노출 프로토콜의 염색체 이상 시험은 음성으로 보고되었습니다.": "The chromosomal-aberration assays under standard and extended-exposure protocols were reported as negative.",
    "standard_and_extended_protocols": "Standard and extended-exposure protocols",
    "표준·연장 조건을 포괄한 보고 요약이며 독립 연구 수를 뜻하지 않습니다.": "This report summary covers standard and extended conditions; it does not represent a count of independent studies.",
    "14주 사료·경구위관 투여 연구 모두 유의한 소핵 증가가 보고되지 않았습니다.": "No significant increase in micronuclei was reported in either the 14-week feed or oral-gavage studies.",
    "summary_of_multiple_feed_and_gavage_variants": "Summary of multiple feed and oral-gavage variants",
    "복수 투여 변형의 요약 1행이며 단일 프로토콜이나 독립 반복검증으로 해석하지 않습니다.": "This single row summarizes multiple administration variants; it is not a single protocol or independent repeat validation.",
    "14주 투여": "14 weeks of administration",
}

_SOURCE_EN = {
    "공개 서문은 아세트아미노펜의 가수분해로 생길 수 있는 4-아미노페놀을 다룹니다. 수치 기준과 전체 방법은 불러오지 않았습니다.": "The public introduction discusses 4-aminophenol that may arise from acetaminophen hydrolysis. Numerical criteria and the complete method were not loaded.",
    "공개 미리보기의 표준품 목록에 4-Aminophenol 및 Related Compounds B/C/D/J가 표시됩니다. 전체 유연물질 규격은 확인하지 않았습니다.": "The public preview lists 4-Aminophenol and Related Compounds B/C/D/J reference standards. The complete related-substances specification was not verified.",
    "정제 각조의 공개 표준품 목록에서 4-Aminophenol RS를 확인했습니다. 원료 각조의 목록이나 다른 제형에 그대로 적용하지 않습니다.": "The public reference-standard list for the tablet monograph includes 4-Aminophenol RS. This is not transferred unchanged to the drug-substance monograph or other dosage forms.",
    "원료 각조 공개 미리보기에 Salicylic Acid RS가 연결됩니다. 표준품 목록만으로 전체 불순물 요구사항을 확정하지 않습니다.": "The public drug-substance monograph preview links Salicylic Acid RS. The reference-standard list alone does not establish the complete impurity requirements.",
    "정제 각조 공개 미리보기에 Salicylic Acid RS가 연결됩니다. 다른 제형·현행 기준의 확인이 필요합니다.": "The public tablet-monograph preview links Salicylic Acid RS. Other dosage forms and currently applicable criteria still require review.",
    "원료 각조의 공개 표준품 목록은 Related Compound B를 표시합니다. 정제 각조의 A와 자동 대응하지 않습니다.": "The public reference-standard list for the drug-substance monograph names Related Compound B. It is not automatically equated with A in the tablet monograph.",
    "정제 각조의 공개 표준품 목록은 Related Compound A를 표시합니다. 원료 각조·허용기준은 별도 검토 대상입니다.": "The public reference-standard list for the tablet monograph names Related Compound A. The drug-substance monograph and acceptance criteria require separate review.",
    "공식 CRS 목록에서 해당 표준품 이름과 각조 0049의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 확인하지 않았습니다.": "The official CRS catalogue links this reference-standard name to use with monograph 0049. The complete method, impurity list and limits were not verified.",
    "공식 CRS 목록에서 해당 표준품 이름과 각조 0309의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 확인하지 않았습니다.": "The official CRS catalogue links this reference-standard name to use with monograph 0309. The complete method, impurity list and limits were not verified.",
    "공식 CRS 목록에서 해당 표준품 이름과 각조 2154의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 확인하지 않았습니다.": "The official CRS catalogue links this reference-standard name to use with monograph 2154. The complete method, impurity list and limits were not verified.",
    "공식 분석 예시의 related-substances solution (5)에 K 피크가 표시됩니다. 해당 문자는 화학적 동일성이나 다른 약전의 K와 자동 연결하지 않습니다.": "The official analytical example labels a K peak in related-substances solution (5). This letter is not automatically linked to a chemical identity or K in another pharmacopoeia.",
    "공식 related-substances solution (3) 예시는 A–F 피크를 표시합니다. 참고용 예시이며 화학구조·전체 방법·허용기준은 확정하지 않습니다.": "The official related-substances solution (3) example labels peaks A–F. It is a reference example and does not establish chemical structures, the complete method or acceptance criteria.",
    "표준품 안내서는 지정 정제 제형의 사용을 설명합니다. 표준품의 구성 성분·개별 불순물 동일성·규격 한도·함량 규격은 확인하지 않았습니다.": "The reference-standard leaflet describes use for the specified tablet dosage forms. Its component identities, individual impurity identities, specification limits and assay specification were not verified.",
    "과거 정제 분석 예시에 A/E/F/B/C 피크가 표시됩니다. 현행 각조·화학적 동일성·수치 기준으로 적용하지 않습니다.": "The historical tablet analytical example labels peaks A/E/F/B/C. It is not applied as a current monograph, chemical-identity assignment or numerical criterion.",
    "USP–NF 원료 각조의 공개 표준품 목록에 Caffeine Related Compounds C/D/F 및 Theophylline RS가 연결됩니다. C/D/F의 화학적 동일성·전체 불순물 목록·허용기준은 확인하지 않았습니다.": "The public reference-standard list for the USP–NF drug-substance monograph links Caffeine Related Compounds C/D/F and Theophylline RS. The chemical identities of C/D/F, complete impurity list and acceptance criteria were not verified.",
    "공식 CRS 목록에서 system suitability 표준품과 각조 0267/0268의 사용 연관을 확인했습니다. 구성 불순물의 개별 이름·구조·함량이나 전체 시험법·한도는 확인하지 않았습니다.": "The official CRS catalogue links the system-suitability reference standard to use with monographs 0267/0268. Individual component impurity names, structures and contents, and complete methods and limits, were not verified.",
    "현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.": "The current edition, supplements, complete methods and acceptance criteria were not verified.",
    "공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.": "Public reference-standard names and analytical examples are not interpreted as a complete list of required impurities or actual formation/detection findings.",
    "불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.": "Impurity-letter designations are not automatically equated across pharmacopoeias, monographs or editions.",
    "수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.": "An unlisted record means that data have not been loaded; it does not establish that an impurity is absent or not listed in a pharmacopoeia.",
    "표준품명 기준 · 원료/제형 원문 범위 미확인": "Based on the reference-standard name; full-text drug-substance/dosage-form scope not verified",
    "공식 고시와 의약품각조 제1부 별표의 배포 경로를 확인했습니다.": "The official notice and distribution route for the Part I monograph annex were located.",
    "별표 원문 다운로드를 읽지 못했습니다. 품목별 수재·불순물명·시험법·한도는 확인하지 않았습니다.": "The downloaded annex full text could not be read. Product-specific listings, impurity names, methods and limits were not verified.",
    "고시 경로의 확인은 현행 규격 전체 확인이나 품목의 KP 적합성 판정이 아닙니다.": "Locating the notice does not verify the complete current specification or establish a product's KP compliance.",
    "대한민국약전 전부개정고시 — 식약처 고시 제2026-44호": "Notice of Full Revision of the Korean Pharmacopoeia — MFDS Notice No. 2026-44",
    "식품의약품안전처": "Ministry of Food and Drug Safety (MFDS), Republic of Korea",
    "notice_metadata_only": "Notice metadata only",
    "public_analytical_example": "Public analytical example",
    "public_reference_standard_record": "Public reference-standard record",
    "public_preview_only": "Public preview only",
    "drug_substance": "Drug substance / API",
    "drug_product": "Drug product",
    "general": "General source scope",
}

_CURATED_EN = {
    "참고·후보 구조와 문헌의 연결이며 실제 생성·검출·표준품 동일성의 확인이 아닙니다.": "Links reference/candidate structures to literature; it does not confirm actual formation, detection or reference-standard identity.",
    "공식 검색 메타데이터에 연결한 후보입니다. 약전 원문·COA의 화학적 동일성을 확인한 구조가 아닙니다.": "This candidate is linked to official search metadata. Its chemical identity has not been verified against the full pharmacopoeial text or certificate of analysis.",
    "이 로컬 항목은 명칭에 bromine이 있지만 저장 그래프에는 Br 원자가 없습니다. 잘못된 동일성 연결을 피하려고 명칭의 구조·선별·문헌 연결을 보류했습니다.": "This local item's name contains bromine, but its stored graph has no Br atom. Structure display, screening and literature linkage are withheld to avoid an incorrect identity association.",
    "출처 항목·미검증 참고·반응 가설의 목록이며 실제 불순물의 생성·검출이나 전체 불순물 수를 확정하지 않습니다.": "This inventory contains source entries, unverified references and reaction hypotheses; it does not establish actual impurity formation/detection or the total number of impurities.",
    "명시적 참고 이름·그래프가 같은 경우에만 문헌 보기용으로 묶고, 각조·제형·역할별 원출처는 모두 보존합니다.": "Items are grouped for literature display only when their explicit reference name and graph match; all original sources for each monograph, dosage form and role are preserved.",
    "약전 문자·표준품·적합성 물질은 화학적 동일성이 확인되지 않으면 개별 구조로 추정하지 않습니다.": "Pharmacopoeial letters, reference standards and suitability materials are not assigned individual structures when chemical identity is unconfirmed.",
    "문헌 결과와 제한된 SMARTS 일치는 별개입니다. 부모 약물 용량을 불순물 노출·허용한도로 사용하지 않습니다.": "Literature findings and limited SMARTS matches are separate. The parent-drug dose is not used as impurity exposure or an acceptable limit.",
    "공개 기관 보고서의 시험 요약을 추적한 자료이며 원시험 보고서를 독립적으로 재검증하지 않았습니다.": "This dataset traces assay summaries in public institutional reports; original study reports have not been independently reverified.",
    "시험별 결과·계통·대사활성·용량·경로·시점·자료 한계를 구분하며, 양성·음성을 투표하거나 위험 점수로 합치지 않습니다.": "Assay findings, test systems, metabolic activation, doses, routes, time points and data limitations remain separate; positive/negative findings are not voted on or combined into a risk score.",
    "음성 시험은 안전성·ICH M7 분류를 확정하지 않고, 양성 신호만으로 최종 분류·고객 시료 검출을 확정하지 않습니다.": "A negative assay does not establish safety or an ICH M7 class; a positive signal alone does not establish a final classification or detection in a customer sample.",
    "자료 미적재·구조 미확인은 음성 결과가 아닙니다. 약전 기준·물질별 허용섭취량·고객 노출은 판정하지 않습니다.": "Unloaded data or an unconfirmed structure are not negative findings. Pharmacopoeial criteria, substance-specific acceptable intake and customer exposure are not determined.",
    "같은 원시험·평가보고서의 요약은 독립적인 반복 검증 건수로 해석하지 않습니다.": "Summaries of the same original study or assessment report are not counted as independent repeat validations.",
    "현재 적용할 각조·제형·판·추보의 원문과 허용기준 확인이 필요합니다.": "The applicable monograph, dosage form, edition, supplements, full text and acceptance criteria require verification.",
    "자료 미적재·미확인은 약전 미수재나 불순물 부재를 뜻하지 않습니다.": "Unloaded or unverified data do not establish absence from a pharmacopoeia or absence of an impurity.",
    "이 목록은 확인한 공개 자료의 제한된 스냅샷이며 약전 전문이나 전체 불순물 데이터베이스가 아닙니다.": "This list is a limited snapshot of reviewed public material, not full pharmacopoeial text or a complete impurity database.",
    "허용기준·정량값·약전 적합성·고객 시료의 불순물 검출 또는 실제 분해를 판정하지 않습니다.": "It does not determine acceptance criteria, quantitative results, pharmacopoeial compliance, impurity detection in customer samples or actual degradation.",
    "원료와 각 제형의 각조, 국가별 약전, 인용 연도와 유효 판은 서로 구분해야 합니다.": "Drug-substance and dosage-form monographs, national pharmacopoeias, citation years and effective editions must remain distinct.",
    "표준품 이름·피크 문자·반응 예측 사이에 화학적 동일성이나 문자의 동등성을 자동 부여하지 않습니다.": "No chemical identity or letter equivalence is automatically assigned among reference-standard names, peak letters and reaction predictions.",
    "KP는 고시 경로만 확인했으며 품목별 별표 원문·불순물·수치 한도는 아직 확인하지 않았습니다.": "For KP, only the notice route was located; product-specific annex full text, impurities and numerical limits have not yet been verified.",
    "표준품명 기준 · 원료/제형 원문 범위 미확인": "Based on the reference-standard name; full-text drug-substance/dosage-form scope not verified",
    "drug_substance": "Drug substance / API", "drug_product": "Drug product", "general": "General source scope",
}


# Frozen source text, not an import-time lookup of mutable core records.
_STUDY_FIELDS = {'4ap-nihs-bacterial': {'assay': '세균 복귀돌연변이 시험',
                        'result_summary': '해당 균주·조건에서 복귀돌연변이 증가가 보고되지 않았습니다.',
                        'reporter_qualification': '전배양법; DMSO; 요약에 GLP 준수로 기재',
                        'limitations': ('일부 고농도에서 독성이 관찰되었습니다.', '이 균주 결과를 다른 유전독성 종말점의 음성으로 확대하지 않습니다.'),
                        'dose_text': '균주·조건별 농도 범위; 최대 2000 또는 5000 µg/plate',
                        'exposure_time': None},
 '4ap-nihs-chl-aberration': {'assay': '포유류 세포 염색체 이상 시험',
                             'result_summary': '−S9에서 구조적 염색체 이상 증가; +S9 결과는 용량 의존성이 없어 요약상 불명확합니다.',
                             'reporter_qualification': 'OECD 473; 요약에 GLP 준수로 기재',
                             'limitations': ('+S9의 일부 농도에서 증가했으나 용량 의존성은 없었습니다.', '배수성 증가는 보고되지 않았습니다.'),
                             'dose_text': '−S9: 연속 0.0025–0.010 mg/mL; 단시간 0.013–0.025 mg/mL; +S9: 0.28–1.1 '
                                          'mg/mL',
                             'exposure_time': None},
 '4ap-sccs-tk-1995': {'assay': '마우스 림프종 tk 유전자 돌연변이 시험',
                      'result_summary': '돌연변이 빈도 증가; 작은 집락의 증가는 염색체 손상 가능성을 시사했습니다.',
                      'reporter_qualification': 'SCCS: 제한적 확인용 가치',
                      'limitations': ('순도·배치·동시 양성대조 누락; 비GLP·비OECD 연구로 평가되었습니다.',),
                      'dose_text': '4–12 µg/mL',
                      'exposure_time': '4 h 처리; 48 h 발현'},
 '4ap-sccs-mouse-micronucleus': {'assay': '골수 적혈구 소핵 시험',
                                 'result_summary': '골수 소핵 적혈구 증가가 보고되었습니다.',
                                 'reporter_qualification': 'OECD 474 (1983); GLP',
                                 'limitations': ('48 h에 골수 세포독성이 관찰되었으며 순도는 기재되지 않았습니다.',),
                                 'dose_text': '170, 250, 500 mg/kg bw',
                                 'exposure_time': '투여 후 24/48 h 채취'},
 '4ap-sccs-rat-micronucleus': {'assay': '골수 적혈구 소핵 시험',
                               'result_summary': '시험한 반복투여 조건에서 소핵 적혈구 증가가 보고되지 않았습니다.',
                               'reporter_qualification': 'GLP; 해당 용량·시험 조건에 한정한 음성',
                               'limitations': ('SCCS는 낮은 반복 용량이 단회 고용량보다 검출에 덜 적합할 수 있다고 지적했습니다.',
                                               '순도와 동시 대조군의 설명은 평가서에 기재되지 않았습니다.'),
                               'dose_text': '12, 30 mg/kg bw/day',
                               'exposure_time': '13주 투여; 91일 채취'},
 'sa-japan-2000-bacterial': {'assay': '세균 복귀돌연변이 시험',
                             'result_summary': '해당 시험에서 복귀돌연변이 증가는 보고되지 않았습니다.',
                             'reporter_qualification': 'SCCS가 검토한 요약 표; 독성 관찰',
                             'limitations': ('GLP, 수행기관·실시일 및 대조자료가 불명확합니다.',),
                             'dose_text': '최대 5000 µg/plate',
                             'exposure_time': None},
 'sa-kuboyama-fujii-1992-rec': {'assay': '세균 Rec DNA 손상 반응 시험',
                                'result_summary': '농도 관련 Rec 반응이 보고되었습니다.',
                                'reporter_qualification': 'SCCS: 제한적 가치; 세균 복귀돌연변이 시험과 구분',
                                'limitations': ('비GLP; 검증된 OECD 시험이 아니며 대사활성화 조건은 명확하지 않습니다.',
                                                '살리실산나트륨 결과를 이 물질에 전용하지 않습니다.'),
                                'dose_text': '1–5 mg/disc',
                                'exposure_time': None},
 'sa-rcc-2008-tk': {'assay': '마우스 림프종 TK 유전자 돌연변이 시험',
                    'result_summary': 'SCCS는 세포독성·평행배양 결과를 고려하여 전체적으로 음성으로 해석했습니다.',
                    'reporter_qualification': '이전 평가서의 동일 연구 재인용; 새 반복시험이 아님',
                    'limitations': ('한 배양에서 경향이 있었으나 1400 µg/mL 상대생존성장은 10% 미만이고 평행배양에서 재현되지 않았습니다.',),
                    'dose_text': '최대 1400 µg/mL',
                    'exposure_time': '±S9 4 h; −S9 24 h'},
 'sa-ishidate-1983-aberration': {'assay': '포유류 세포 염색체 이상 시험',
                                 'result_summary': '신청자가 양성으로 보고한 결과이며 SCCS가 원논문으로 확인한 결과는 아닙니다.',
                                 'reporter_qualification': 'applicant_reported; original_not_supplied',
                                 'limitations': ('원논문이 SCCS에 제출되지 않아 검증되지 않았다는 지적을 함께 유지합니다.',),
                                 'dose_text': '1 및 1.25 mg/mL',
                                 'exposure_time': '48 h'},
 'sa-giri-1996-mouse-ca-sce': {'assay': '골수 염색체 이상·자매염색분체 교환 시험',
                               'result_summary': 'SCCS는 살리실산의 해당 생체 내 CA/SCE 결과를 음성으로 해석했습니다.',
                               'reporter_qualification': '원논문 대신 SCCS의 연구별 해석을 추적',
                               'limitations': ('경로·용량은 이 요약에 배정하지 않았으며 염·유도체 결과를 전용하지 않습니다.',),
                               'dose_text': None,
                               'exposure_time': None},
 'th-ntp-bacterial': {'assay': '세균 복귀돌연변이 시험',
                      'result_summary': '해당 균주·조건에서 돌연변이 반응은 음성으로 보고되었습니다.',
                      'reporter_qualification': None,
                      'limitations': ('개별 농도·노출시간은 이 공개 요약에서 추출하지 않았습니다.',),
                      'dose_text': None,
                      'exposure_time': None},
 'th-ntp-cho-sce': {'assay': '자매염색분체 교환 시험',
                    'result_summary': '−S9 조건에서만 자매염색분체 교환 양성이 보고되었습니다.',
                    'reporter_qualification': 'positive_only_without_S9',
                    'limitations': ('SCE 반응을 유전자 돌연변이 또는 염색체 이상 결과와 동일시하지 않습니다.',),
                    'dose_text': None,
                    'exposure_time': None},
 'th-ntp-cho-aberration': {'assay': '염색체 이상 시험',
                           'result_summary': '±S9에서 염색체 이상 시험은 음성으로 보고되었습니다.',
                           'reporter_qualification': None,
                           'limitations': ('같은 세포의 SCE 양성 결과를 덮어쓰는 전체 판정이 아닙니다.',),
                           'dose_text': None,
                           'exposure_time': None},
 'th-ntp-mouse-marrow-sce': {'assay': '골수 자매염색분체 교환 시험',
                             'result_summary': '23 h 채취에서 양성이 보고되었으나 반복되지 않아 미확인 상태입니다.',
                             'reporter_qualification': 'unconfirmed; not_repeated',
                             'limitations': ('단회 양성 반응이며 확인 시험이 수행되지 않았다고 명시합니다.',),
                             'dose_text': None,
                             'exposure_time': '23 h 채취'},
 'th-ntp-mouse-marrow-aberration': {'assay': '골수 염색체 이상 시험',
                                    'result_summary': '표준 및 연장 노출 프로토콜의 염색체 이상 시험은 음성으로 보고되었습니다.',
                                    'reporter_qualification': 'standard_and_extended_protocols',
                                    'limitations': ('표준·연장 조건을 포괄한 보고 요약이며 독립 연구 수를 뜻하지 않습니다.',),
                                    'dose_text': None,
                                    'exposure_time': None},
 'th-ntp-peripheral-micronucleus': {'assay': '말초혈액 적혈구 소핵 시험',
                                    'result_summary': '14주 사료·경구위관 투여 연구 모두 유의한 소핵 증가가 보고되지 않았습니다.',
                                    'reporter_qualification': 'summary_of_multiple_feed_and_gavage_variants',
                                    'limitations': ('복수 투여 변형의 요약 1행이며 단일 프로토콜이나 독립 반복검증으로 해석하지 않습니다.',),
                                    'dose_text': None,
                                    'exposure_time': '14주 투여'}}

_SOURCE_FIELDS = {'usp-apap-227': {'title': '〈227〉 4-Aminophenol in Acetaminophen-Containing Drug Products',
                  'publisher': 'United States Pharmacopeia',
                  'access_scope': 'public_preview_only',
                  'supported_claim': '공개 서문은 아세트아미노펜의 가수분해로 생길 수 있는 4-아미노페놀을 다룹니다. 수치 기준과 전체 방법은 불러오지 않았습니다.',
                  'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                      '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                      '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                      '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                  'scope.dosage_form': 'Acetaminophen-containing drug products',
                  'scope.material': 'drug_product'},
 'usp-apap-api': {'title': 'Acetaminophen',
                  'publisher': 'United States Pharmacopeia',
                  'access_scope': 'public_preview_only',
                  'supported_claim': '공개 미리보기의 표준품 목록에 4-Aminophenol 및 Related Compounds B/C/D/J가 표시됩니다. 전체 '
                                     '유연물질 규격은 확인하지 않았습니다.',
                  'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                      '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                      '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                      '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                  'scope.dosage_form': 'Substance / API',
                  'scope.material': 'drug_substance'},
 'usp-apap-tablets': {'title': 'Acetaminophen Tablets',
                      'publisher': 'United States Pharmacopeia',
                      'access_scope': 'public_preview_only',
                      'supported_claim': '정제 각조의 공개 표준품 목록에서 4-Aminophenol RS를 확인했습니다. 원료 각조의 목록이나 다른 제형에 '
                                         '그대로 적용하지 않습니다.',
                      'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                          '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                          '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                          '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                      'scope.dosage_form': 'Tablets',
                      'scope.material': 'drug_product'},
 'usp-aspirin-api': {'title': 'Aspirin',
                     'publisher': 'United States Pharmacopeia',
                     'access_scope': 'public_preview_only',
                     'supported_claim': '원료 각조 공개 미리보기에 Salicylic Acid RS가 연결됩니다. 표준품 목록만으로 전체 불순물 요구사항을 '
                                        '확정하지 않습니다.',
                     'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                         '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                         '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                         '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                     'scope.dosage_form': 'Substance / API',
                     'scope.material': 'drug_substance'},
 'usp-aspirin-tablets': {'title': 'Aspirin Tablets',
                         'publisher': 'United States Pharmacopeia',
                         'access_scope': 'public_preview_only',
                         'supported_claim': '정제 각조 공개 미리보기에 Salicylic Acid RS가 연결됩니다. 다른 제형·현행 기준의 확인이 '
                                            '필요합니다.',
                         'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                             '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                             '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                             '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                         'scope.dosage_form': 'Tablets',
                         'scope.material': 'drug_product'},
 'usp-telmisartan-api': {'title': 'Telmisartan',
                         'publisher': 'United States Pharmacopeia',
                         'access_scope': 'public_preview_only',
                         'supported_claim': '원료 각조의 공개 표준품 목록은 Related Compound B를 표시합니다. 정제 각조의 A와 자동 대응하지 '
                                            '않습니다.',
                         'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                             '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                             '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                             '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                         'scope.dosage_form': 'Substance / API',
                         'scope.material': 'drug_substance'},
 'usp-telmisartan-tablets': {'title': 'Telmisartan Tablets',
                             'publisher': 'United States Pharmacopeia',
                             'access_scope': 'public_preview_only',
                             'supported_claim': '정제 각조의 공개 표준품 목록은 Related Compound A를 표시합니다. 원료 각조·허용기준은 별도 '
                                                '검토 대상입니다.',
                             'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                 '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                                 '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                 '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                             'scope.dosage_form': 'Tablets',
                             'scope.material': 'drug_product'},
 'edqm-apap-j': {'title': 'Paracetamol impurity J CRS',
                 'publisher': 'EDQM / Council of Europe',
                 'access_scope': 'public_reference_standard_record',
                 'supported_claim': '공식 CRS 목록에서 해당 표준품 이름과 각조 0049의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 확인하지 '
                                    '않았습니다.',
                 'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                     '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                     '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                     '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                 'scope.dosage_form': '표준품명 기준 · 원료/제형 원문 범위 미확인',
                 'scope.material': 'general'},
 'edqm-apap-k': {'title': 'Paracetamol impurity K CRS',
                 'publisher': 'EDQM / Council of Europe',
                 'access_scope': 'public_reference_standard_record',
                 'supported_claim': '공식 CRS 목록에서 해당 표준품 이름과 각조 0049의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 확인하지 '
                                    '않았습니다.',
                 'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                     '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                     '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                     '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                 'scope.dosage_form': '표준품명 기준 · 원료/제형 원문 범위 미확인',
                 'scope.material': 'general'},
 'edqm-aspirin-peak': {'title': 'Acetylsalicylic acid for peak identification CRS',
                       'publisher': 'EDQM / Council of Europe',
                       'access_scope': 'public_reference_standard_record',
                       'supported_claim': '공식 CRS 목록에서 해당 표준품 이름과 각조 0309의 사용 연관을 확인했습니다. 전체 시험법·불순물 목록·한도는 '
                                          '확인하지 않았습니다.',
                       'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                           '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                           '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                           '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                       'scope.dosage_form': '표준품명 기준 · 원료/제형 원문 범위 미확인',
                       'scope.material': 'general'},
 'edqm-telmisartan-peak': {'title': 'Telmisartan for peak identification CRS',
                           'publisher': 'EDQM / Council of Europe',
                           'access_scope': 'public_reference_standard_record',
                           'supported_claim': '공식 CRS 목록에서 해당 표준품 이름과 각조 2154의 사용 연관을 확인했습니다. 전체 시험법·불순물 '
                                              '목록·한도는 확인하지 않았습니다.',
                           'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                               '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                               '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                               '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                           'scope.dosage_form': '표준품명 기준 · 원료/제형 원문 범위 미확인',
                           'scope.material': 'general'},
 'edqm-telmisartan-suitability': {'title': 'Telmisartan for system suitability CRS',
                                  'publisher': 'EDQM / Council of Europe',
                                  'access_scope': 'public_reference_standard_record',
                                  'supported_claim': '공식 CRS 목록에서 해당 표준품 이름과 각조 2154의 사용 연관을 확인했습니다. 전체 '
                                                     '시험법·불순물 목록·한도는 확인하지 않았습니다.',
                                  'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                      '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 '
                                                      '않습니다.',
                                                      '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                      '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                                  'scope.dosage_form': '표준품명 기준 · 원료/제형 원문 범위 미확인',
                                  'scope.material': 'general'},
 'bp-apap-tablets-example': {'title': 'Paracetamol Tablets — example chromatograms',
                             'publisher': 'British Pharmacopoeia / MHRA',
                             'access_scope': 'public_analytical_example',
                             'supported_claim': '공식 분석 예시의 related-substances solution (5)에 K 피크가 표시됩니다. 해당 '
                                                '문자는 화학적 동일성이나 다른 약전의 K와 자동 연결하지 않습니다.',
                             'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                 '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                                 '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                 '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                             'scope.dosage_form': 'Tablets',
                             'scope.material': 'drug_product'},
 'bp-aspirin-tablets-example': {'title': 'Aspirin Tablets — example chromatogram',
                                'publisher': 'British Pharmacopoeia / MHRA',
                                'access_scope': 'public_analytical_example',
                                'supported_claim': '공식 related-substances solution (3) 예시는 A–F 피크를 표시합니다. '
                                                   '참고용 예시이며 화학구조·전체 방법·허용기준은 확정하지 않습니다.',
                                'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                    '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                                    '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                    '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                                'scope.dosage_form': 'Tablets',
                                'scope.material': 'drug_product'},
 'bp-aspirin-impurity-rs': {'title': 'Aspirin impurity standard BPCRS — leaflet',
                            'publisher': 'British Pharmacopoeia / MHRA',
                            'access_scope': 'public_reference_standard_record',
                            'supported_claim': '표준품 안내서는 지정 정제 제형의 사용을 설명합니다. 표준품의 구성 성분·개별 불순물 동일성·규격 한도·함량 '
                                               '규격은 확인하지 않았습니다.',
                            'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                                '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                            'scope.dosage_form': 'Aspirin Tablets / Dispersible Tablets / Gastro-resistant '
                                                 'Tablets',
                            'scope.material': 'drug_product'},
 'bp-telmisartan-tablets-example': {'title': 'Telmisartan Tablets — example chromatograms',
                                    'publisher': 'British Pharmacopoeia / MHRA',
                                    'access_scope': 'public_analytical_example',
                                    'supported_claim': '과거 정제 분석 예시에 A/E/F/B/C 피크가 표시됩니다. 현행 각조·화학적 동일성·수치 '
                                                       '기준으로 적용하지 않습니다.',
                                    'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                        '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 '
                                                        '않습니다.',
                                                        '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                        '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                                    'scope.dosage_form': 'Tablets',
                                    'scope.material': 'drug_product'},
 'usp-caffeine-api': {'title': 'Caffeine',
                      'publisher': 'United States Pharmacopeia',
                      'access_scope': 'public_preview_only',
                      'supported_claim': 'USP–NF 원료 각조의 공개 표준품 목록에 Caffeine Related Compounds C/D/F 및 '
                                         'Theophylline RS가 연결됩니다. C/D/F의 화학적 동일성·전체 불순물 목록·허용기준은 확인하지 않았습니다.',
                      'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                          '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                          '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                          '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                      'scope.dosage_form': 'Substance / API',
                      'scope.material': 'drug_substance'},
 'edqm-caffeine-suitability': {'title': 'Caffeine for system suitability CRS',
                               'publisher': 'EDQM / Council of Europe',
                               'access_scope': 'public_reference_standard_record',
                               'supported_claim': '공식 CRS 목록에서 system suitability 표준품과 각조 0267/0268의 사용 연관을 '
                                                  '확인했습니다. 구성 불순물의 개별 이름·구조·함량이나 전체 시험법·한도는 확인하지 않았습니다.',
                               'not_established': ('현행 판·추보 및 전체 시험법·허용기준은 확인하지 않았습니다.',
                                                   '공개 표준품 이름·분석 예시를 전체 필수 불순물 목록이나 실제 생성·검출 결과로 해석하지 않습니다.',
                                                   '불순물 문자 표시는 약전·각조·판 사이에서 자동 대응하지 않습니다.',
                                                   '수록되지 않은 기록은 자료 미적재 상태이며 불순물의 부재나 약전 미수재를 뜻하지 않습니다.'),
                               'scope.dosage_form': '표준품명 기준 · 원료/제형 원문 범위 미확인',
                               'scope.material': 'general'},
 'kp-mfds-2026-44': {'title': '대한민국약전 전부개정고시 — 식약처 고시 제2026-44호',
                     'publisher': '식품의약품안전처',
                     'access_scope': 'notice_metadata_only',
                     'supported_claim': '공식 고시와 의약품각조 제1부 별표의 배포 경로를 확인했습니다.',
                     'not_established': ('별표 원문 다운로드를 읽지 못했습니다. 품목별 수재·불순물명·시험법·한도는 확인하지 않았습니다.',
                                         '고시 경로의 확인은 현행 규격 전체 확인이나 품목의 KP 적합성 판정이 아닙니다.')}}


_SOURCE_EDITION_FIELDS = {
    "usp-apap-227": "인용 연도 2017 · 유효 판 미확인",
    "usp-apap-api": "인용 연도 2022 · 유효 판 미확인",
    "usp-apap-tablets": "인용 연도 2021 · 유효 판 미확인",
    "usp-aspirin-api": "인용 연도 2024 · 유효 판 미확인",
    "usp-aspirin-tablets": "인용 연도 2019 · 유효 판 미확인",
    "usp-telmisartan-api": "인용 연도 2020 · 유효 판 미확인",
    "usp-telmisartan-tablets": "인용 연도 2023 · 유효 판 미확인",
    "usp-caffeine-api": "인용 연도 2024 · 유효 판 미확인",
    "edqm-apap-j": "공개 CRS 목록 · 약전 판 미확인",
    "edqm-apap-k": "공개 CRS 목록 · 약전 판 미확인",
    "edqm-aspirin-peak": "공개 CRS 목록 · 약전 판 미확인",
    "edqm-telmisartan-peak": "공개 CRS 목록 · 약전 판 미확인",
    "edqm-telmisartan-suitability": "공개 CRS 목록 · 약전 판 미확인",
    "edqm-caffeine-suitability": "공개 CRS 목록 · 약전 판 미확인",
    "bp-apap-tablets-example": "BP 2025 분석 예시 · 현행 각조 아님",
    "bp-aspirin-tablets-example": "BP 2025 분석 예시 · 현행 각조 아님",
    "bp-aspirin-impurity-rs": "BPCRS leaflet v02 · 2025-05-02 · 약전 판 아님",
    "bp-telmisartan-tablets-example": "BP 2018 분석 예시 · 과거 자료",
}
for _record_id, _edition in _SOURCE_EDITION_FIELDS.items():
    _SOURCE_FIELDS[_record_id]["edition_label"] = _edition
_SOURCE_EN.update({
    **{f"인용 연도 {year} · 유효 판 미확인": f"Citation year {year} · applicable edition not verified"
       for year in (2017, 2019, 2020, 2021, 2022, 2023, 2024)},
    "공개 CRS 목록 · 약전 판 미확인": "Public CRS catalogue · pharmacopoeial edition not verified",
    "BP 2025 분석 예시 · 현행 각조 아님": "BP 2025 analytical example · not a current monograph",
    "BPCRS leaflet v02 · 2025-05-02 · 약전 판 아님": "BPCRS leaflet v02 · 2025-05-02 · not a pharmacopoeial edition",
    "BP 2018 분석 예시 · 과거 자료": "BP 2018 analytical example · historical material",
})


_MISSING = object()


def _english() -> bool:
    # Lazy import permits module discovery before the shared UI shell is loaded.
    from presentation.i18n import language
    return language() == "en"


def _field(record: Mapping[str, Any], path: str) -> Any:
    value: Any = record
    if not isinstance(path, str):
        return _MISSING
    for part in path.split("."):
        if not isinstance(value, Mapping) or part not in value:
            return _MISSING
        value = value[part]
    return value


def _display(value: Any) -> str:
    if value is None or value is _MISSING:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return " · ".join(_display(item) for item in value)
    return str(value)


def _record_text(record: Mapping[str, Any], field: str, value: Any, *,
                 id_fields: tuple[str, ...], originals: Mapping[str, Any],
                 translations: Mapping[str, str]) -> str:
    raw = _field(record, field) if isinstance(record, Mapping) else _MISSING
    supplied = raw if value is None else value
    if not _english() or not isinstance(record, Mapping):
        return _display(supplied)
    identifier = next((record.get(key) for key in id_fields if isinstance(record.get(key), str)), None)
    expected_record = originals.get(identifier, {}) if isinstance(identifier, str) else {}
    expected = expected_record.get(field, _MISSING) if isinstance(field, str) else _MISSING
    if expected is _MISSING:
        return _display(supplied)

    def translate(text: Any) -> str:
        if not isinstance(text, str):
            return _display(text)
        if isinstance(expected, tuple):
            permitted = isinstance(raw, (list, tuple)) and text in raw and text in expected
        else:
            permitted = isinstance(expected, str) and isinstance(raw, str) and raw == expected and text == expected
        return translations.get(text, text) if permitted else text

    if isinstance(supplied, (list, tuple)):
        return " · ".join(translate(item) for item in supplied)
    return translate(supplied)


def study_text(study: Mapping[str, Any], field: str, value: Any = None) -> str:
    """Translate only this known study's exact curated display-field wording.

    Pass individual strings as ``value`` when rendering a limitations list. With
    no value override, a list is joined for display; the source list is untouched.
    Unknown IDs, changed wording and all metadata outside the allowlist survive.
    """
    return _record_text(study, field, value, id_fields=("study_id",),
                        originals=_STUDY_FIELDS, translations=_STUDY_EN)


def source_text(record: Mapping[str, Any], field: str, value: Any = None) -> str:
    """Translate exact known public-source claims, caveats and scope labels.

    Dotted fields such as ``scope.dosage_form`` are supported. Names, identifiers,
    URLs, SMILES, dates and fields outside the frozen source allowlist stay raw.
    """
    return _record_text(record, field, value, id_fields=("record_id", "source_id"),
                        originals=_SOURCE_FIELDS, translations=_SOURCE_EN)


def curated_text(value: Any) -> str:
    """Translate an exact known authored core note, never arbitrary source text."""
    if not _english():
        return _display(value)
    if isinstance(value, (list, tuple)):
        return " · ".join(_CURATED_EN.get(item, item) if isinstance(item, str) else _display(item) for item in value)
    return _CURATED_EN.get(value, value) if isinstance(value, str) else _display(value)
