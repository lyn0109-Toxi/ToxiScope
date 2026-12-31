"""Versioned, hand-authored motif checks with bounded scientific claims.

This is not a reproduction of a published rulebase or its validation. Sources
explain why a family merits review; the SMARTS below are independently authored
software queries. Motif fixtures test graph recognition, not assay prediction.
"""
from __future__ import annotations

from copy import deepcopy


ALERT_CATALOGUE_VERSION = "expanded-mechanistic-alerts.2026-12-31.v1"
SOURCE_REVIEWED_ON = "2026-12-31"
SOURCES = {
    "ich_m7": {
        "title": "ICH M7(R2), FDA final guidance, July 2023",
        "url": "https://www.fda.gov/media/170461/download",
        "review_scope": "Sections 3, 6 and 7; general assessment and cohort-of-concern boundaries",
    },
    "fda_nitrosamines": {
        "title": "FDA Control of Nitrosamine Impurities in Human Drugs, Revision 2, September 2024",
        "url": "https://www.fda.gov/media/141720/download",
        "review_scope": "Sections III and IV; nitrosamines, precursors and compound-specific intake review",
    },
    "kazius": {
        "title": "Kazius, McGuire and Bursi, J Med Chem 2005, 48:312–320",
        "url": "https://pubmed.ncbi.nlm.nih.gov/15634026/",
        "fulltext_url": "https://ics.uci.edu/~baldig/learning/Bursi/source/jm040835a.pdf",
        "review_scope": "Family-level mechanistic context and Figures 1–3/Table 4; published model performance is not inherited",
    },
    "jrc": {
        "title": "Benigni/Bossa rulebase report, JRC43157, 2008",
        "url": "https://publications.jrc.ec.europa.eu/repository/handle/JRC43157",
        "review_scope": "Official indexed report metadata/context only; the report endpoint was temporarily unavailable during this review",
    },
}

CATEGORY_LABELS = {
    "aromatic_amine": {"ko": "방향족 아민", "en": "Aromatic amines"},
    "nitro_nitramine": {"ko": "니트로·니트라민", "en": "Nitro and nitramine"},
    "strained_ring": {"ko": "긴장된 고리", "en": "Strained rings"},
    "alkylating_electrophile": {"ko": "알킬화 관련 친전자 구조", "en": "Alkylating electrophile motifs"},
    "n_nitroso": {"ko": "N-니트로소·니트로사민", "en": "N-nitroso and nitrosamines"},
    "hydrazine": {"ko": "히드라진·N–N 구조", "en": "Hydrazine and N–N motifs"},
    "azo_azoxy": {"ko": "방향족 아조·아족시", "en": "Aromatic azo and azoxy"},
    "alkyl_azoxy": {"ko": "알킬 아족시", "en": "Alkyl azoxy"},
    "nitrogen_oxygen": {"ko": "방향족 N–O 구조", "en": "Aromatic nitrogen–oxygen motifs"},
    "carbonyl_electrophile": {"ko": "친전자성 카르보닐 구조", "en": "Electrophilic carbonyl motifs"},
    "nitrosation_precursor": {"ko": "니트로소화 전구체 맥락", "en": "Nitrosation precursor context"},
}

_COMMON_LIMITATION = {
    "ko": "그래프 모티프의 일치만 확인합니다. 실험 결과·변이원성·발암성·최종 ICH M7 분류나 실제 불순물 존재를 확정하지 않습니다.",
    "en": "Only a graph motif is recognized. An assay outcome, mutagenicity, carcinogenicity, final ICH M7 class or actual impurity presence is not established.",
}


def _metadata(label_ko, label_en, category, scope_ko, scope_en, exclusions_ko, exclusions_en,
              source_ids, *, specific_intake=False, review_type="structural_alert"):
    return {
        "label": {"ko": label_ko, "en": label_en},
        "category_id": category, "category_label": deepcopy(CATEGORY_LABELS[category]),
        "scope": {"ko": scope_ko, "en": scope_en},
        "exclusions": {"ko": exclusions_ko, "en": exclusions_en},
        "limitations": deepcopy(_COMMON_LIMITATION),
        "source_urls": [SOURCES[key]["url"] for key in source_ids],
        "source_ids": list(source_ids), "source_reviewed_on": SOURCE_REVIEWED_ON,
        "catalogue_version": ALERT_CATALOGUE_VERSION,
        "review_type": review_type,
        "pattern_validation_status": "technical_motif_fixtures_only",
        "published_model_performance_inherited": False,
        "requires_compound_specific_intake_review": bool(specific_intake),
        "formation_predicted": False,
    }


def _rule(smarts, label_ko, label_en, category, mechanism, scope_ko, scope_en,
          exclusions_ko, exclusions_en, source_ids, *, specific_intake=False):
    return {
        "smarts": smarts,
        "likelihood": "Not estimated (rule match only)",
        "mechanism": mechanism,
        "reference": "; ".join(SOURCES[key]["title"] for key in source_ids),
        "priority": "Expert review",
        "expert_comment": "Review the full molecule, assay conditions and source evidence; a motif match is not an assay result.",
        **_metadata(label_ko, label_en, category, scope_ko, scope_en, exclusions_ko, exclusions_en,
                    source_ids, specific_intake=specific_intake),
    }


# Existing public rule names remain stable. The aromatic-amine refinement adds
# protonated counterparts of primary/secondary amines and heteroaromatic-C
# attachment without neutralizing the submitted graph. Protonated tertiary
# amines (H1, +1) are deliberately not mistaken for secondary neutral amines.
LEGACY_RULE_REFINEMENTS = {
    "Aromatic Amine": {
        "smarts": "[$([NX3;+0;H1,H2;!$(N-C(=O));!$(N-S(=O)=O)]),$([NX4;+1;H2,H3;!$(N-C(=O));!$(N-S(=O)=O)])]-[c]",
        **_metadata("방향족 아민 · 중성·양성자화형", "Aromatic amine · neutral/protonated forms", "aromatic_amine",
                    "방향족 탄소에 결합한 1·2차 아민과 대응 양성자화형입니다. 이종 방향족 고리의 탄소 결합도 포함합니다.",
                    "Primary/secondary amines on aromatic carbon, including heteroaromatic-C attachment and corresponding protonated forms.",
                    "아미드·술폰아미드와 3차 아민은 이 규칙에서 제외합니다. 모든 대사 활성화·입체·전자 효과를 모델링하지 않습니다.",
                    "Amides, sulfonamides and tertiary amines are excluded from this query. Metabolic, steric and electronic modulation is not modeled.",
                    ["kazius", "ich_m7"]),
    },
    "Fused-Ring Aromatic Amine": _metadata(
        "융합고리 방향족 아민", "Fused-ring aromatic amine", "aromatic_amine",
        "기존 나프틸아민형 질의입니다. 방향족 아민 규칙과 중복될 수 있습니다.",
        "The retained naphthylamine-like query can overlap the aromatic-amine rule.",
        "모든 융합·다환·전하형을 포괄하지 않습니다.", "Not exhaustive for fused/polycyclic or charged forms.", ["kazius", "ich_m7"]),
    "Nitro Group": _metadata(
        "니트로기", "Nitro group", "nitro_nitramine",
        "전하 분리된 니트로 표현을 찾는 기존 질의입니다. 방향족·비방향족 환경을 구분해 검토해야 합니다.",
        "The retained charge-separated nitro query requires review of aromatic versus nonaromatic context.",
        "니트로소 N=O와 N-니트로소 N–N=O는 다른 모티프입니다.",
        "Nitroso N=O and N-nitroso N–N=O are distinct motifs.", ["kazius", "ich_m7"]),
    "Epoxide / Aziridine": _metadata(
        "에폭사이드·아지리딘", "Epoxide / aziridine", "strained_ring",
        "기존 3원 O/N 고리 질의이며 친핵체 반응 가능성을 검토합니다.",
        "The retained three-membered O/N ring query identifies a nucleophile-reactivity review motif.",
        "반응 속도·치환 효과·실제 DNA 반응은 계산하지 않습니다.",
        "Reaction rates, substituent effects and actual DNA reaction are not calculated.", ["kazius", "ich_m7"]),
    "Alkyl Halide / Acyl Halide": _metadata(
        "알킬·아실 할라이드", "Alkyl / acyl halide", "alkylating_electrophile",
        "기존 지방족 sp3/sp2 탄소–Cl/Br/I 질의를 유지합니다. 결합 환경별 기전이 다를 수 있습니다.",
        "The retained aliphatic sp3/sp2 carbon–Cl/Br/I query covers environments with different activation mechanisms.",
        "방향족 C–할로젠·C–F는 포함하지 않습니다. 일치가 실제 알킬화 능력은 아닙니다.",
        "Aromatic C–halogen and C–F are outside this query. Matching does not establish alkylating activity.", ["kazius", "ich_m7"]),
}


ADDITIONAL_STRUCTURAL_ALERTS = {
    "N-Nitroso Compound": _rule(
        "[$([#7]-[NX2]=[O;X1,X2]),$([#7+]=[NX2]-[OX1-])]~[NX2]~[O;X1,X2]",
        "N-니트로소 구조 · 니트로사민 등", "N-nitroso motif · including nitrosamines", "n_nitroso",
        "N-nitroso chemistry requires compound-specific review; activation differs among nitrosamines, nitrosamides and other subclasses.",
        "니트로사민·니트로사미드 등을 포함한 N–N=O와 전하 분리 N+=N–O− 표현입니다. 대응 양성자화 N/O 표현도 검토합니다.",
        "N–N=O and charge-separated N+=N–O− representations cover nitrosamines, nitrosamides and other N-nitroso subclasses, including represented protonated forms.",
        "니트로기·니트라민·유리 아질산염·아릴 N=O는 이 규칙과 다릅니다. α-H·CPCA 적격성·효력 범주·허용섭취량을 자동 결정하지 않습니다.",
        "Nitro, nitramine, free nitrite and aryl N=O are distinct. Alpha-H context, CPCA eligibility, potency category and acceptable intake are not automatically assigned.",
        ["fda_nitrosamines", "ich_m7"], specific_intake=True),
    "Hydrazine / Hydrazide N-N": _rule(
        "[N;X3,X4;+0,+1;!$(N=*)]-[N;X3,X4;+0,+1;!$(N=*)]",
        "히드라진·히드라지드 N–N", "Hydrazine / hydrazide N–N", "hydrazine",
        "Some N–N-containing compounds require metabolic-activation and study-context review.",
        "중성 또는 양성자화된 포화 N–N 결합의 넓은 검토 질의입니다. 히드라지드도 포함합니다.",
        "A broad review query for neutral/protonated saturated N–N bonds, including hydrazides.",
        "아조 N=N·니트로소 N–N=O는 구분합니다. 전체 하위군을 변이원성 양성으로 일반화하지 않습니다.",
        "Azo N=N and nitroso N–N=O are separate. No positive outcome is generalized across this broad subclass.", ["kazius", "jrc"]),
    "Aromatic Azo": _rule(
        "c-[NX2]=[NX2]-c", "방향족 아조", "Aromatic azo", "azo_azoxy",
        "Reductive cleavage can create aromatic-amine review questions.",
        "두 방향족 탄소 사이의 C–N=N–C 모티프입니다.", "The C–N=N–C motif between two aromatic carbons is recognized.",
        "모든 아조·염료·대사체를 포괄하지 않으며 환원 생성물은 예측하지 않습니다.",
        "Not exhaustive for azo compounds, dyes or metabolites; cleavage products are not predicted.", ["kazius", "jrc"]),
    "Alkyl Azoxy": _rule(
        "[$([CX4]-[NX2]=[NX3+]([O-])-[#6]),$([#6]-[NX2]=[NX3+]([O-])-[CX4])]-[NX2]=[NX3+]([O-])-[#6]",
        "알킬 아족시", "Alkyl azoxy", "alkyl_azoxy",
        "The represented alkyl-azoxy motif triggers a cohort-of-concern intake-scope review.",
        "한쪽 이상에 sp3 탄소가 연결된 C–N=N+(O−)–C 표현입니다.",
        "The represented C–N=N+(O−)–C motif has at least one sp3 carbon substituent.",
        "다이아릴 아족시·아조·아민 N-옥사이드와 구분합니다. 물질별 효력이나 허용섭취량은 계산하지 않습니다.",
        "Distinguished from diaryl azoxy, azo and amine N-oxides. Compound-specific potency and acceptable intake are not calculated.",
        ["ich_m7", "jrc"], specific_intake=True),
    "Diaryl Azoxy": _rule(
        "c-[NX2]=[NX3+]([O-])-c", "다이아릴 아족시", "Diaryl azoxy", "azo_azoxy",
        "The azoxy linkage merits source and metabolic-context review.",
        "아족시 결합 양쪽이 방향족 탄소인 표현입니다.", "Both azoxy substituents are aromatic carbons in this query.",
        "알킬 아족시의 TTC 예외 여부를 이 규칙에서 자동 승계하지 않습니다.",
        "The alkyl-azoxy TTC exception is not automatically inherited by this query.", ["jrc", "ich_m7"]),
    "Diazo / Diazonium": _rule(
        "[$([#6]=[N+]=[N-]),$([#6]-[N+]#N)]~[#7]~[#7]",
        "다이아조·다이아조늄", "Diazo / diazonium", "alkylating_electrophile",
        "Represented diazo/diazonium species can raise electrophilic-reactivity questions.",
        "탄소 결합 C=N+=N− 또는 C–N+≡N 표현입니다.", "Carbon-bound C=N+=N− or C–N+≡N representations are recognized.",
        "아조·아지드·니트로사민과 구분하며 모든 공명식·단명 반응종을 포괄하지 않습니다.",
        "Distinct from azo, azide and nitrosamines; not exhaustive for resonance forms or transient species.", ["kazius", "jrc"]),
    "Aromatic Nitroso": _rule(
        "c-[NX2]=[OX1]", "방향족 니트로소", "Aromatic nitroso", "nitrogen_oxygen",
        "Aromatic nitrogen–oxygen redox chemistry requires study-context review.",
        "방향족 C–N=O 모티프입니다.", "An aromatic C–N=O motif is recognized.",
        "N–N=O·니트로기·방향족 고리 N-옥사이드는 별도 구조입니다.",
        "N–N=O, nitro groups and aromatic ring N-oxides are distinct structures.", ["kazius", "jrc"]),
    "Aromatic N-O Amine": _rule(
        "c-[NX3]-[OX2]", "방향족 N–O 아민", "Aromatic N–O amine", "nitrogen_oxygen",
        "Aromatic hydroxylamine and represented N–O derivatives merit metabolic-activation review.",
        "방향족 탄소에 연결된 N–O 모티프이며 히드록실아민·O-치환 유도체를 포함합니다.",
        "An aromatic-C-bound N–O motif covers hydroxylamine and represented O-substituted derivatives.",
        "모든 N-산화·공명·양성자화 표현을 포괄하지 않으며 대사체 생성은 확정하지 않습니다.",
        "Not exhaustive for N-oxidation, resonance or protonation forms; metabolite formation is not established.", ["kazius", "jrc"]),
    "Beta-Haloethyl Amine": _rule(
        "[N;X3,X4;+0,+1;!$(N-C(=O));!$(N-C(=N));!$(N-S(=O)=O)]-[CX4]-[CX4]-[Cl,Br,I]",
        "β-할로에틸 아민", "Beta-haloethyl amine", "alkylating_electrophile",
        "The represented N–C–C–halogen arrangement can motivate aziridinium/reactivity review.",
        "N–sp3 C–sp3 C–Cl/Br/I 팔을 찾습니다. 하나 이상의 팔이 있을 수 있습니다.",
        "An N–sp3 C–sp3 C–Cl/Br/I arm is recognized; one or more arms may occur.",
        "아미드·술폰아미드·구아니딘 N은 제외합니다. 질소 머스터드 동정이나 고리화·반응속도·효력을 확정하지 않습니다.",
        "Amide, sulfonamide and guanidine nitrogen is excluded. Nitrogen-mustard identity, cyclization, reaction rate and potency are not established.", ["kazius", "jrc"]),
    "Alkyl Sulfonate Ester": _rule(
        "[CX4]-[OX2]-[SX4](=[OX1])(=[OX1])-[#6]",
        "알킬 술폰산 에스터", "Alkyl sulfonate ester", "alkylating_electrophile",
        "An alkyl carbon attached through a sulfonate leaving group merits alkylation-context review.",
        "sp3 C–O–S(=O)2–C 에스터 모티프입니다.", "The sp3 C–O–S(=O)2–C ester motif is recognized.",
        "술폰산·술폰산염·술폰아미드는 포함하지 않습니다. 실제 반응성은 별도 확인해야 합니다.",
        "Sulfonic acids, sulfonate salts and sulfonamides are excluded. Actual reactivity needs separate review.", ["kazius", "jrc"]),
    "Dialkyl Sulfate": _rule(
        "[CX4]-[OX2]-[SX4](=[OX1])(=[OX1])-[OX2]-[CX4]",
        "다이알킬 황산 에스터", "Dialkyl sulfate", "alkylating_electrophile",
        "A represented dialkyl sulfate ester raises an alkylation-context review question.",
        "양쪽 O에 sp3 탄소가 결합한 황산 다이에스터입니다.", "A sulfate diester with sp3 carbon on both oxygens is recognized.",
        "황산·무기 황산염·알킬 수소황산은 이 질의에서 제외합니다.",
        "Sulfuric acid, inorganic sulfate and alkyl hydrogen sulfate are outside this query.", ["kazius", "jrc"]),
    "Alpha-Beta Unsaturated Carbonyl": _rule(
        "[CX3](=[OX1])-[CX3]=[CX3]", "α,β-불포화 카르보닐", "Alpha,beta-unsaturated carbonyl", "carbonyl_electrophile",
        "A conjugated carbonyl can motivate Michael-addition/reactivity review.",
        "O=C–C=C 모티프입니다. 에스터·아미드 등을 포함하는 넓은 친전자 구조 검토입니다.",
        "A broad O=C–C=C electrophile-motif review includes represented esters and amides.",
        "입체·전자 효과와 실제 DNA 반응성을 계산하지 않으며, 모든 일치를 Ames 양성으로 해석하지 않습니다.",
        "Steric/electronic modulation and actual DNA reactivity are not calculated; matching is not an Ames-positive call.", ["kazius", "jrc"]),
    "Aliphatic Aldehyde": _rule(
        "[$([CX3H2]=O),$([CX3H1](=O)-[C])]=[OX1]",
        "지방족 알데하이드", "Aliphatic aldehyde", "carbonyl_electrophile",
        "The represented aldehyde carbonyl merits electrophile and assay-context review.",
        "포름알데하이드를 포함한 지방족 알데하이드 모티프입니다.", "An aliphatic aldehyde motif, including formaldehyde, is recognized.",
        "방향족 고리 직결 알데하이드·케톤·산·에스터·아미드는 이 질의에서 제외합니다.",
        "Aryl-bound aldehydes, ketones, acids, esters and amides are outside this query.", ["jrc", "ich_m7"]),
    "Beta-Lactone": _rule(
        "[OX2;R]1[CX4;R][CX4;R][CX3;R]1=[OX1]",
        "β-락톤", "Beta-lactone", "strained_ring",
        "The strained four-membered cyclic ester raises ring-opening/reactivity review questions.",
        "탄소 3개와 산소 1개의 4원 고리 에스터입니다.", "A four-membered cyclic ester containing three carbons and one oxygen is recognized.",
        "γ/δ-락톤이나 모든 치환·불포화 락톤을 포괄하지 않습니다. 개환 생성물은 예측하지 않습니다.",
        "Not exhaustive for gamma/delta or all substituted/unsaturated lactones; ring-opening products are not predicted.", ["kazius", "jrc"]),
    "Nitramine": _rule(
        "[NX3;+0]-[NX3;+1](=[OX1])[O-]", "니트라민 · N-니트로", "Nitramine · N-nitro", "nitro_nitramine",
        "N-nitro chemistry is reviewed separately from N-nitroso chemistry.",
        "중성 N–N+(=O)O− 모티프이며 기존 니트로 규칙과 중복될 수 있습니다.",
        "A neutral N–N+(=O)O− motif can overlap the retained nitro-group rule.",
        "N-니트로소 코호트 예외를 자동 승계하지 않습니다. 모든 니트라민의 결과를 일반화하지 않습니다.",
        "The N-nitroso cohort exception is not automatically inherited. No outcome is generalized across all nitramines.", ["kazius", "ich_m7"]),
}


# These records MUST NOT be merged into structural mutagenicity alerts. They
# only describe possible ingredients of a formation-risk assessment; no
# nitrosamine product, nitrosation rate or impurity concentration is predicted.
PRECURSOR_CONTEXT_RULES = {
    "Secondary Amine Precursor": {
        "smarts": "[$([NX3;H1;+0]),$([NX4;H2;+1]);!$(N-C(=O));!$(N-C(=N));!$(N-S(=O)=O);!$(N-[N,O,S,P])]([#6])[#6]",
        **_metadata("2차 아민 전구체 맥락", "Secondary-amine precursor context", "nitrosation_precursor",
                    "탄소 치환기 2개를 가진 중성·양성자화 2차 아민입니다. 조건·아질산염·공정 자료와 함께 검토합니다.",
                    "A neutral/protonated secondary amine with two carbon substituents; review conditions, nitrite and process data.",
                    "현재 니트로사민이 존재하거나 생성된다는 의미가 아니며 변이원성 경고 수에 합산하지 않습니다.",
                    "Does not establish current nitrosamine presence or formation; excluded from mutagenicity alert counts.",
                    ["fda_nitrosamines"], review_type="nitrosation_precursor_context"),
    },
    "Tertiary Amine Precursor": {
        "smarts": "[$([NX3;H0;+0]),$([NX4;H1;+1]);!$(N-C(=O));!$(N-C(=N));!$(N-S(=O)=O)]([#6])([#6])[#6]",
        **_metadata("3차 아민 전구체 맥락", "Tertiary-amine precursor context", "nitrosation_precursor",
                    "탈알킬화 등을 포함하는 조건별 공정 검토가 필요한 3차 아민 맥락입니다.",
                    "A tertiary-amine context for condition-specific process review, including possible dealkylation pathways.",
                    "직접 니트로소화·반응 경로나 생성물을 예측하지 않으며 현재 변이원성을 뜻하지 않습니다.",
                    "Direct nitrosation, pathways and products are not predicted; current mutagenicity is not established.",
                    ["fda_nitrosamines"], review_type="nitrosation_precursor_context"),
    },
    "Nitrite / Nitrous Acid Context": {
        "smarts": "[$([OX1-]-[NX2]=[OX1]),$([OX2H1]-[NX2]=[OX1])]-[NX2]=[OX1]",
        **_metadata("아질산염·아질산 맥락", "Nitrite / nitrous-acid context", "nitrosation_precursor",
                    "표현된 아질산염·아질산 구조입니다. 전구체의 실제 함량·혼합·환경 자료가 필요합니다.",
                    "Represented nitrite/nitrous-acid structures; actual concentration, co-presence and environmental data are needed.",
                    "질산염·공유결합 니트로기와 구분합니다. 아민과 함께 있어도 니트로사민 생성의 증거가 아닙니다.",
                    "Distinct from nitrate and covalent nitro groups. Co-presence with an amine is not evidence of nitrosamine formation.",
                    ["fda_nitrosamines"], review_type="nitrosation_precursor_context"),
    },
}


CATALOGUE_LIMITATIONS = [
    "Hand-authored graph queries only; not a validated reproduction of Kazius, Toxtree, Derek, VEGA or an OECD model.",
    "Motif examples are software fixtures, not a biological validation set or measured sensitivity/specificity.",
    "Matched rules and categories may overlap; their counts are not independent evidence or severity scores.",
    "No-match does not establish a negative assay, safety, an ICH M7 class or eligibility for a generic TTC.",
    "N-nitroso and represented alkyl-azoxy matches require compound-specific intake review; no CPCA category or acceptable intake is assigned.",
    "Aflatoxin-like structures and all other cohort-of-concern, resonance, tautomeric, charge and metabolic pathways are not comprehensively covered.",
    "Precursor context is separate from current structural alerts and does not predict impurity formation, reaction products or concentrations.",
]


def expanded_alert_catalogue(legacy_rules):
    """Return an independent catalogue; preserve the five legacy public keys."""
    rules = deepcopy(legacy_rules)
    for name, refinement in LEGACY_RULE_REFINEMENTS.items():
        if name in rules:
            rules[name].update(deepcopy(refinement))
    rules.update(deepcopy(ADDITIONAL_STRUCTURAL_ALERTS))
    return rules

