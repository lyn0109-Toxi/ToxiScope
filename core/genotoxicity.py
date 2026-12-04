"""Exact reference-graph lookup of reported studies, not a safety assessment."""
from copy import deepcopy
import hashlib
import json

from .genotoxicity_sources import CHEMICAL_REFERENCES, DATASET_VERSION, SOURCE_CHECKED_ON, STUDY_RECORDS
from .structure import canonical_molecule_from_smiles


SCHEMA = "source-linked-genotoxicity.v1"


def get_genotoxicity_evidence(smiles):
    _, audit = canonical_molecule_from_smiles(smiles)
    reference = None
    if audit["status"] == "passed":
        reference = next((item for item in CHEMICAL_REFERENCES if
            canonical_molecule_from_smiles(item["smiles"])[1]["canonical_smiles"] == audit["canonical_smiles"]), None)
    studies = deepcopy([study for study in STUDY_RECORDS if reference and study["chemical_id"] == reference["chemical_id"]])
    return {
        "schema": SCHEMA, "dataset_version": DATASET_VERSION, "source_checked_on": SOURCE_CHECKED_ON,
        "dataset_fingerprint": hashlib.sha256(json.dumps({"chemicals": CHEMICAL_REFERENCES, "studies": STUDY_RECORDS},
            ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "coverage_status": "source_records_loaded" if studies else "not_loaded" if audit["status"] == "passed" else "structure_unavailable",
        "canonical_smiles": audit["canonical_smiles"], "graph_fingerprint": audit["graph_fingerprint"],
        "chemical_reference": deepcopy(reference), "studies": studies, "automatic_external_lookup": False,
        "binding_basis": "Exact supported reference graph only; salts, isotopes and stereochemistry are not normalized away. This does not verify the identity of a pharmacopoeial standard or customer sample.",
        "overall_genotoxicity_conclusion": None, "ich_m7_class": None, "acceptable_intake": None,
        "customer_sample_observation": "not_assessed", "original_studies_independently_reviewed": False,
        "limitations": ["공개 기관 보고서의 시험 요약을 추적한 자료이며 원시험 보고서를 독립적으로 재검증하지 않았습니다.",
            "시험별 결과·계통·대사활성·용량·경로·시점·자료 한계를 구분하며, 양성·음성을 투표하거나 위험 점수로 합치지 않습니다.",
            "음성 시험은 안전성·ICH M7 분류를 확정하지 않고, 양성 신호만으로 최종 분류·고객 시료 검출을 확정하지 않습니다.",
            "자료 미적재·구조 미확인은 음성 결과가 아닙니다. 약전 기준·물질별 허용섭취량·고객 노출은 판정하지 않습니다.",
            "같은 원시험·평가보고서의 요약은 독립적인 반복 검증 건수로 해석하지 않습니다."],
    }
