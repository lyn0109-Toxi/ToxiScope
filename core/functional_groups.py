"""Limited descriptive functional-group SMARTS on the unchanged canonical graph.

Definitions are implemented motifs, not an externally validated nomenclature
catalog, chemical identity check or toxicology model. Recursive SMARTS supply
context; matched_atoms contain only the atoms explicitly returned by the query.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .structure import canonical_molecule_from_smiles


FUNCTIONAL_GROUP_SCHEMA = "descriptive-functional-groups.v1"
DEFINITION_VERSION = "functional-groups.smarts.v2"
MAX_GROUP_MATCHES = 10_000
ENGINE_DOCUMENTATION_URL = "https://www.rdkit.org/docs/GettingStartedInPython.html#substructure-searching"

# Carbonyl/sulfonyl-center queries avoid duplicate counts from equivalent
# neighbours (for example, one urea carbonyl rather than two N-C(=O) bonds).
FUNCTIONAL_GROUP_DEFINITIONS = (
    {"id": "phenol", "label": "페놀", "smarts": "[O;X2;H1;$([O]-[c])]", "description": "방향족 탄소에 결합한 중성 OH의 O 중심. 알코올과 구분합니다."},
    {"id": "alcohol", "label": "알코올", "smarts": "[O;X2;H1;$([O]-[C;X4])]", "description": "포화 탄소에 결합한 중성 OH의 O 중심. 페놀·카복실산·에놀은 포함하지 않습니다."},
    {"id": "ether", "label": "에터", "smarts": "[O;X2;H0;$([O]([#6])[#6]);!$([O]-[C,S,P]=[O,S,N])]", "description": "두 탄소 사이의 중성 O 중심. 카보닐 등에 직접 결합한 에스터형 O와 방향족 o는 제외합니다."},
    {"id": "amide", "label": "아마이드", "smarts": "[C;X3;$([C](=[O])-[N;X3])](=[O;X1])", "description": "중성 3가 N과 단일결합한 카보닐 중심. C/O만 표시하며, 요소·카바메이트의 해당 중심도 포함합니다."},
    {"id": "ester", "label": "에스터", "smarts": "[C;X3;$([C](=[O])-[O;X2]-[#6]);!$([C](=[O])-[N])](=[O;X1])", "description": "C(=O)-O-C 문맥의 카보닐 중심(C/O 표시). 카바메이트는 아마이드 쪽에만 분류하며, 탄산 에스터 중심은 포함합니다."},
    {"id": "carboxylic_acid", "label": "카복실산", "smarts": "[C;X3;$([C]-[#6]),$([C;H1])](=[O;X1])-[O;X2;H1]", "description": "탄소 또는 H에 결합한 중성 C(=O)-OH 모티프. 포름산을 포함하고 탄산·카르밤산은 제외하며 양성자화 상태를 바꾸지 않습니다."},
    {"id": "carboxylate", "label": "카복실레이트", "smarts": "[C;X3;$([C]-[#6]),$([C;H1])](=[O;X1])-[O;X1;-1]", "description": "탄소 또는 H에 결합한 C(=O)-O⁻ 모티프. 탄산 이온을 제외하며 입력된 음전하를 중성 산으로 바꾸지 않습니다."},
    {"id": "amine", "label": "중성 아민", "smarts": "[N;X3;+0;$([N]-[#6]);!$(N-[C,S,P]=[O,S,N]);!$(N-[N,O,S,P])]", "description": "탄소에 결합한 중성 3가 N 중심. 아마이드·설폰아마이드·암모늄·방향족 n 등은 제외합니다."},
    {"id": "ammonium", "label": "유기 암모늄", "smarts": "[N;X4;+1;$([N]-[#6])]", "description": "탄소와 결합한 양전하 4가 N 중심. 무기 NH₄⁺ 및 다른 질소 양이온 전체를 뜻하지 않습니다."},
    {"id": "ketone", "label": "케톤", "smarts": "[#6]-[C;X3](=[O;X1])-[#6]", "description": "두 탄소에 결합한 C=O 모티프. 알데하이드·산·에스터·아마이드 카보닐과 구분합니다."},
    {"id": "aldehyde", "label": "알데하이드", "smarts": "[C;X3;H1,H2;!$([C]-[N,O,S,P,F,Cl,Br,I])](=[O;X1])", "description": "카보닐 C에 H가 1~2개 있는 모티프. 포름알데하이드는 포함하고 포름아마이드·포름산 등은 제외합니다."},
    {"id": "nitrile", "label": "니트릴", "smarts": "[C;X2]#[N;X1]", "description": "C≡N 모티프. C≡C 알카인과 구분하며 이 모티프의 존재만 기술합니다."},
    {"id": "nitro", "label": "니트로", "smarts": "[N;X3;+1;$([N]-[#6])](=[O;X1])-[O;X1;-1]", "description": "탄소에 결합한 전하분리형 -NO₂ 모티프. 질산 에스터 등 전체 질소-산소 작용기를 포함하지 않습니다."},
    {"id": "sulfone", "label": "설폰", "smarts": "[S;X4;$([S](=[O])(=[O])([#6])[#6])](=[O;X1])(=[O;X1])", "description": "두 탄소와 결합한 S(=O)₂ 중심(S/O 표시). 설폰아마이드와 구분합니다."},
    {"id": "sulfonamide", "label": "설폰아마이드", "smarts": "[S;X4;$([S](=[O])(=[O])-[N;X3])](=[O;X1])(=[O;X1])", "description": "중성 3가 N과 결합한 S(=O)₂ 중심(S/O 표시). 해당 N은 중성 아민으로 중복 분류하지 않습니다."},
    {"id": "thiol", "label": "싸이올", "smarts": "[S;X2;H1;$([S]-[#6]);!$([S]-[C,S,P]=[O,S,N])]", "description": "탄소에 결합한 중성 S-H의 S 중심. 티오산처럼 카보닐에 직접 결합한 경우는 제외합니다."},
    {"id": "thioether", "label": "싸이오에터", "smarts": "[S;X2;H0;$([S]([#6])[#6]);!$([S]-[C,S,P]=[O,S,N])]", "description": "두 탄소 사이의 중성 S 중심. 방향족 s·티오에스터·산화된 황은 포함하지 않습니다."},
    {"id": "halogen", "label": "탄소 결합 할로젠", "smarts": "[F,Cl,Br,I]-[#6;!$([C](=[O,S,N]))]", "description": "탄소와 단일결합한 F/Cl/Br/I 모티프. 자유 할라이드 이온 및 아실 할라이드는 제외합니다."},
    {"id": "alkene", "label": "알켄", "smarts": "C=C", "description": "비방향족 C=C 결합 모티프. 방향족 결합은 별도 작용기로 추정하지 않습니다."},
    {"id": "alkyne", "label": "알카인", "smarts": "C#C", "description": "C≡C 결합 모티프. C≡N 니트릴과 구분합니다."},
    {"id": "acyl_halide", "label": "아실 할라이드", "smarts": "[C;X3](=[O;X1])-[F,Cl,Br,I]", "description": "C(=O)-F/Cl/Br/I 모티프. 일반 탄소 결합 할로젠 항목과 구분합니다."},
    {"id": "isocyanate", "label": "이소시아네이트", "smarts": "[N;X2]=[C;X2]=[O;X1]", "description": "N=C=O 모티프. 이소시안산형 문맥도 포함하며 다른 질소 작용기 전체를 뜻하지 않습니다."},
    {"id": "aromatic_n_carbonyl", "label": "방향족 N 인접 카보닐", "smarts": "[c;$([c]:[n])](=[O;X1])", "description": "방향족 c=O에서 그 c가 방향족 결합으로 n과 이웃한 C/O 중심. 카페인·일부 방향족 락탐 문맥을 포함하며 일반 아마이드 분류나 타우토머 동등성을 뜻하지 않습니다."},
)


def describe_functional_groups(smiles: Any) -> dict[str, Any]:
    """Return actual motif matches on the shared strict canonical graph.

    Counts enumerate unique atom sets, not model probabilities or independent
    evidence. A query/coverage failure keeps unknown counts rather than zero.
    """
    molecule, structure = canonical_molecule_from_smiles(smiles)
    definitions = [[group[key] for key in ("id", "label", "smarts", "description")] for group in FUNCTIONAL_GROUP_DEFINITIONS]
    fingerprint = hashlib.sha256(json.dumps(definitions, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    groups: list[dict[str, Any]] = [{**group, "status": "not_performed", "match_count": None, "matched_atoms": None, "error": None} for group in FUNCTIONAL_GROUP_DEFINITIONS]
    report = {
        "schema": FUNCTIONAL_GROUP_SCHEMA, "status": "unavailable",
        "scope": "Descriptive implemented SMARTS motifs only; not identity, toxicity, safety or regulatory validation.",
        "definition_version": DEFINITION_VERSION, "definition_fingerprint": fingerprint,
        "canonical_smiles": structure["canonical_smiles"], "graph_fingerprint": structure["graph_fingerprint"],
        "input_sha256": structure["input_sha256"], "parser_policy_version": structure["parser_policy_version"],
        "rdkit_version": structure["rdkit_version"], "atom_count": structure["summary"].get("atom_count"),
        "group_definition_count": len(groups), "executed_group_count": 0, "groups": groups,
        "structure_audit": structure,
        "limits": [
            "This is a limited internally implemented descriptive motif inventory, not an externally validated functional-group nomenclature catalog or toxicology model.",
            "Zero means no match to that completed SMARTS definition on this graph; unlisted motifs and unsupported forms remain outside coverage.",
            "Counts refer to unique returned atom sets. Distinct motifs may share atoms; their counts must not be added as a number of independent chemical groups or risks.",
            "Recursive SMARTS provide chemical context but return only explicitly queried atoms. Carbonyl/sulfonyl-center definitions highlight C/O or S/O; the definition describes excluded and included forms.",
            "No salt stripping, charge neutralization, tautomer normalization or hydrogen removal is performed. Isotopes, explicit H and stereo remain as submitted to the shared parser.",
            "Functional-group queries are not stereospecific and do not establish identity, reactivity, toxicity, biological activity or regulatory acceptance.",
            f"Enumeration beyond {MAX_GROUP_MATCHES} matches per definition is unavailable, not a truncated exact count.",
        ],
        "provenance": {
            "definition_basis": "Actual SMARTS and descriptive definitions implemented in core/functional_groups.py; not externally validated chemistry or toxicity claims.",
            "engine_documentation_url": ENGINE_DOCUMENTATION_URL,
            "index_basis": "Zero-based atom indices in canonical_smiles parsed with the recorded strict policy; all fragments retained.",
            "matching_policy": "RDKit GetSubstructMatches, uniquify=True, useChirality=False; duplicate atom sets removed; limited enumeration reported as unavailable.",
        },
    }
    if molecule is None:
        report["status"] = "unavailable" if structure["status"] == "unavailable" else "error"
        return report
    from rdkit import Chem
    for group in groups:
        try:
            query = Chem.MolFromSmarts(group["smarts"])
            if query is None or query.GetNumAtoms() == 0:
                raise ValueError("The implemented SMARTS definition could not be compiled.")
            matches = molecule.GetSubstructMatches(query, uniquify=True, useChirality=False, maxMatches=MAX_GROUP_MATCHES + 1)
            if len(matches) > MAX_GROUP_MATCHES:
                raise ValueError("Enumeration limit reached; the exact occurrence count is unavailable.")
            atom_sets = sorted({tuple(sorted(int(index) for index in match)) for match in matches})
            group.update(status="completed", match_count=len(atom_sets), matched_atoms=[list(match) for match in atom_sets])
            report["executed_group_count"] += 1
        except Exception as exc:
            detail = str(exc) if isinstance(exc, ValueError) else "Definition compilation or matching was unavailable."
            group.update(status="failed", error=f"{type(exc).__name__}: {detail}")
    executed = report["executed_group_count"]
    report["status"] = "completed" if executed and executed == len(groups) else "partial" if executed else "unavailable"
    return report
