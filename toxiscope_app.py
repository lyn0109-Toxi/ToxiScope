from presentation.i18n import selectbox as localized_selectbox, radio as localized_radio, segmented_control as localized_segmented_control
import streamlit as st
import pandas as pd
import numpy as np
import sys
import os
import hashlib
import json
import platform
import copy
import math
from datetime import datetime, timezone
from html import escape
from typing import Any
from presentation.be_visuals import render_dissolution_insights
from presentation.molecule import render_molecule_svg as _standard_molecule_svg
from presentation.workbench import install_brand, brand_header, analysis_flow, empty_signal, render_summary, snapshot_bar
from presentation.icons import icon_heading
from presentation.screening_visuals import (
    render_screening_banner, render_structure_features, render_rule_coverage,
    render_record_inventory, render_review_next_step, render_reference_calculation,
)
from core.qsar import GENOTOX_REVIEW_VERSION, REFERENCE_REVIEW_VERSION, SCREENING_RULESET_VERSION, TTC_CALCULATION_VERSION, attach_statistical_result
from core.degradation import DEGRADATION_REVIEW_VERSION
from core.identity import LOOKUP_REVIEW_VERSION
from core import qsar_vega
from core.reporting import degradation_quality_narrative
from core.structure import PARSER_POLICY_VERSION, canonical_molecule_from_smiles, audit_rule_atoms
from presentation.structure_visuals import render_structure_audit
from core.functional_groups import describe_functional_groups
from presentation.functional_groups import render_functional_group_selector
from presentation.structure_search import render_structure_search, render_structure_origin
from core.pharmacopoeia import SCHEMA as PHARMACOPOEIAL_REVIEW_SCHEMA, build_pharmacopoeial_review, pharmacopoeial_review_text
from presentation.pharmacopoeia import render_pharmacopoeial_review
from core.impurities import build_impurity_inventory, impurity_inventory_text
from presentation.impurity_list import render_impurity_inventory
from presentation.impurity_search import render_impurity_search
from presentation.excipients import render_excipient_review
from presentation.i18n import t, language, render_language_selector, tabs as localized_tabs
from presentation.motion import install_motion_styles, motion_enabled, render_motion_control
from presentation.visual_assets import render_scene_banner
from presentation.navigation import install_navigation_styles
from presentation.result_guide import render_result_guide
from presentation.result_design import install_result_styles, render_result_heading
from presentation.property_charts import render_property_comparison
from presentation.comparison_styles import install_comparison_styles
from presentation.sidebar_support import render_sidebar_support
from presentation.nora_digest import render_nora_digest, invalidate_nora_digest
from presentation.app_translations import text as tx, option_text, option_formatter
from presentation.structure_translations import display_text as structure_text
from presentation.validation_scope import render_analysis_scope, render_source_quality_issues, render_degradation_quality
from presentation.genotox_dashboard import render_genotox_dashboard
from presentation.intake_classification_review import render_intake_classification_review
from presentation.intake_review_form import render_intake_review_form
from presentation.ndsri_catalogue import render_ndsri_catalogue
from presentation.ndsri_comparison import render_ndsri_comparison
from presentation.compound_pdf_export import render_compound_pdf_export
from core.ndsri_catalogue import candidate_from_catalogue_record
from core.intake_review import build_intake_classification_review, replay_intake_review, intake_review_text

# Add the current directory to sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from core.regulatory import (
        build_harnessed_evidence_package,
        attach_package_model_result,
        attach_package_intake_review,
        refresh_package_intake_review,
        generate_regulatory_narrative,
        get_smiles_from_name,
        get_experimental_detail,
    )
    from core.bioequivalence import (
        DEFAULT_DISSOLUTION_PROFILE,
        calculate_f2,
        dissolution_profile_summary,
        FDA_BE_GUIDANCE_SOURCES,
    )
    from core.ontology import (
        FDA_GUIDANCE_MAP,
        ROLE_GUIDANCE,
        build_submission_workflow,
    )
except ImportError as e:
    st.error(t("모듈을 불러오지 못했습니다: {error}", "Module import error: {error}", error=e))
    st.stop()

# Keep structure parsing available if the standard drawing backend is missing.
try:
    from rdkit import Chem
    from rdkit.Chem import Descriptors, Lipinski, rdMolDescriptors
    RDKIT_AVAILABLE = True
except ImportError as e:
    RDKIT_IMPORT_ERROR = str(e)
    RDKIT_AVAILABLE = False

# --- Page Configuration ---
st.set_page_config(
    page_title="TOxiScope",
    page_icon=":material/hub:",
    layout="wide",
    initial_sidebar_state="auto"
)
render_language_selector(extra_control=render_motion_control)
install_motion_styles(motion_enabled())
install_comparison_styles()

# --- State Management ---
# Republish current edits before conditional views can unmount these widgets.
# Native widget cleanup must not erase the input or leave an empty client field
# paired with an older backend value when returning from BE/NTR.
st.session_state.smiles = st.session_state.get("smiles", st.session_state.get("workbench_smiles", ""))
st.session_state.compound_name_input = st.session_state.get(
    "compound_name_input", st.session_state.get("workbench_compound_name", ""))
if "results" not in st.session_state:
    st.session_state.results = None
if "degradants" not in st.session_state:
    st.session_state.degradants = []
if "identity" not in st.session_state:
    st.session_state.identity = {}
if "known_impurities" not in st.session_state:
    st.session_state.known_impurities = []
if "evidence_package" not in st.session_state:
    st.session_state.evidence_package = None
if "be_profile" not in st.session_state:
    st.session_state.be_profile = DEFAULT_DISSOLUTION_PROFILE.copy()
if st.session_state.get("be_result") is not None and (
    getattr(st.session_state.be_result, "schema", None) != "dissolution-f2-simulation.v2"
    or not st.session_state.get("be_request_fingerprint")
):
    st.session_state.be_result = None
    st.session_state.be_export = None
    st.session_state.be_invalidation_notice = True

def _current_screening_output(result):
    if not isinstance(result, dict) or "screening_method" not in result:
        return False
    if result.get("reference_review_version") != REFERENCE_REVIEW_VERSION:
        return False
    if result.get("genotox_review_version") != GENOTOX_REVIEW_VERSION:
        return False
    model = result.get("statistical_model")
    if not isinstance(model, dict) or model.get("adapter_version") != qsar_vega.ADAPTER_VERSION:
        return False
    inventory = result.get("screening_inventory")
    if not isinstance(inventory, dict) or inventory.get("ruleset_version") != SCREENING_RULESET_VERSION:
        return False
    structure = result.get("structure_audit")
    if not isinstance(structure, dict) or structure.get("parser_policy_version") != PARSER_POLICY_VERSION:
        return False
    if result.get("status") == "error":
        return True
    ttc = result.get("ttc_info")
    return (isinstance(ttc, dict) and ttc.get("calculation_version") == TTC_CALCULATION_VERSION
            and "daily_dose_mg" in ttc)


# Older packages lack the current parser record or use the pre-v2 TTC unit
# conversion. Reassessment is required before their SAR outputs can be reused.
legacy_screening_reset = bool(
    (st.session_state.results and not _current_screening_output(st.session_state.results))
    or (
        st.session_state.evidence_package
        and (not _current_screening_output(st.session_state.evidence_package.get("assessment"))
             or st.session_state.evidence_package.get("source_review_version") != PHARMACOPOEIAL_REVIEW_SCHEMA
             or st.session_state.evidence_package.get("degradation_review_version") != DEGRADATION_REVIEW_VERSION
             or st.session_state.evidence_package.get("lookup_review_version") != LOOKUP_REVIEW_VERSION)
    )
)
if legacy_screening_reset:
    if st.session_state.evidence_package:
        st.session_state.legacy_source_package = copy.deepcopy(st.session_state.evidence_package)
    st.session_state.results = None
    st.session_state.evidence_package = None
    st.session_state.degradants = []
    st.session_state.known_impurities = []
    st.session_state.structure_review_export = None
    st.session_state.evidence_export = None
    st.session_state.pharmacopoeial_review_export = None
    st.session_state.impurity_inventory_export = None

if "pending_structure" in st.session_state:
    st.session_state.smiles = st.session_state.pop("pending_structure")
    st.session_state.workbench_smiles = st.session_state.smiles
if "pending_compound_name" in st.session_state:
    st.session_state.compound_name_input = st.session_state.pop("pending_compound_name")
    st.session_state.workbench_compound_name = st.session_state.compound_name_input

# --- UI Layout ---
with st.sidebar:
    st.markdown("### TOxiScope")
    st.caption("VISUAL EVIDENCE WORKBENCH")
    with st.container(key="workspace-navigation"):
        workspace = localized_radio(tx("Workspace"), ["Strategy Dashboard", "Toxicity Evidence Review"], key="workspace", format_func=option_formatter())
    with st.expander(tx("프로젝트 설정"), expanded=False, icon=":material/tune:"):
        project_id = st.text_input(tx("Project ID"), value="TXS-2026-001", key="main_project_id")
        analyst = st.text_input(tx("Expert Analyst"), value="Lee Young-nam", key="main_analyst", help=tx("작성자·검토자 표시용 입력입니다. 검토 완료나 서명을 뜻하지 않습니다."))
        development_stage = localized_selectbox(tx("Development Stage"), ["Preformulation", "Preclinical", "IND-enabling", "Phase 1", "Phase 2/3", "ANDA / Generic", "NDA / 505(b)(2)", "Post-approval change"], index=5, key="main_development_stage", format_func=option_formatter())
        submission_path = localized_selectbox(tx("Submission Pathway"), ["ANDA", "NDA", "505(b)(2)", "IND", "DMF", "IMPD / CTA", "Post-approval variation"], index=0, key="main_submission_path", format_func=option_formatter())
        user_role = localized_selectbox(tx("Platform View"), list(ROLE_GUIDANCE.keys()), index=0, key="main_user_role", format_func=option_formatter())
        dosage_form = localized_selectbox(tx("Dosage Form"), ["Immediate-release tablet/capsule", "Modified-release oral solid", "Oral solution", "Injectable", "Semisolid", "Other"], index=0, key="main_dosage_form", format_func=option_formatter())
        reference_product = st.text_input(tx("Reference Product / RLD"), value="", key="main_reference_product", help=tx("사용자 입력입니다. 제품명·RLD 지정 여부를 자동 확인하지 않습니다."))
        daily_dose_mg = st.number_input(tx("Daily Dose (mg/day)"), min_value=0.001, value=10.0, step=1.0, key="main_daily_dose",
                                      help=tx("계산에 사용할 약물 질량 기준의 입력값입니다. 임상 용량 권고가 아닙니다."))
    st.caption(tx("규칙·출처·시뮬레이션을 구분하는 검토 도구"))
    with st.expander(t("검토 흐름", "Review flow")):
        flow_step = 4 if workspace == "Toxicity Evidence Review" else {
            "구조 신호": 2, "불순물 검색": 1, "부형제 검토": 1, "용출 비교": 3, "프로젝트 요약": 4,
        }.get(st.session_state.get("analysis_view", "구조 신호"), 2)
        analysis_flow(flow_step, compact=True)
    render_sidebar_support()

def run_assessment(compound_name, smiles_value, *, source_candidate=None):
    invalidate_nora_digest()
    st.session_state.structure_review_export = None
    st.session_state.evidence_export = None
    st.session_state.pharmacopoeial_review_export = None
    st.session_state.impurity_inventory_export = None
    package = build_harnessed_evidence_package(
        compound_name,
        smiles_value,
        daily_dose_mg=daily_dose_mg,
        project_id=project_id,
        analyst=analyst,
        dosage_form=dosage_form,
    )
    structure = package["assessment"].get("structure_audit") or {}
    origin = st.session_state.get("structure_input_origin")
    if source_candidate is None and isinstance(origin, dict) and _origin_matches(origin, compound_name, structure):
        origin = copy.deepcopy(origin)
    else:
        source_bound = _candidate_matches_structure(source_candidate, structure)
        origin = {
            "schema": "structure-input-origin.v1", "kind": "search_candidate" if source_bound else "manual_smiles",
            "project_id": project_id, "compound_name": compound_name,
            "input_sha256": structure.get("input_sha256"), "canonical_smiles": structure.get("canonical_smiles"),
            "graph_fingerprint": structure.get("graph_fingerprint"),
            "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
            "candidate": copy.deepcopy(source_candidate) if source_bound else None,
            "identity_verified": False,
            "scope": "Input/selection provenance only; not verification of chemical identity, purity or toxicology.",
        }
    package["structure_origin"] = copy.deepcopy(origin)
    st.session_state.structure_input_origin = copy.deepcopy(origin)
    st.session_state.assessment_structure_origin = copy.deepcopy(origin)
    st.session_state.identity = copy.deepcopy(origin.get("candidate") or {})
    st.session_state.assessment_compound_name = compound_name
    st.session_state.assessment_project_id = project_id
    st.session_state.assessment_dosage_form = dosage_form
    st.session_state.evidence_package = package
    st.session_state.results = package["assessment"]
    st.session_state.degradants = package["degradation_products"]
    st.session_state.known_impurities = package["known_impurity_matches"]


def _origin_matches(origin, compound_name, structure):
    return bool(isinstance(origin, dict) and origin.get("schema") == "structure-input-origin.v1"
                and origin.get("identity_verified") is False and structure.get("status") == "passed"
                and origin.get("project_id") == project_id and origin.get("compound_name") == compound_name
                and origin.get("input_sha256") == structure.get("input_sha256")
                and origin.get("canonical_smiles") == structure.get("canonical_smiles")
                and origin.get("graph_fingerprint") == structure.get("graph_fingerprint")
                and (origin.get("kind") == "manual_smiles" or
                     origin.get("kind") == "search_candidate" and _candidate_matches_structure(origin.get("candidate"), structure)))


def _candidate_matches_structure(candidate, structure):
    if not isinstance(candidate, dict) or structure.get("status") != "passed":
        return False
    provenance = candidate.get("provenance")
    if (candidate.get("lookup_review_version") != LOOKUP_REVIEW_VERSION
            or not isinstance(provenance, dict) or provenance.get("lookup_review_version") != LOOKUP_REVIEW_VERSION):
        return False
    recorded = candidate.get("structure_audit")
    if not isinstance(recorded, dict):
        return False
    _, provider = canonical_molecule_from_smiles(candidate.get("raw_provider_smiles"))
    return bool(provider["status"] == "passed" and provider["input_sha256"] == recorded.get("input_sha256")
                and provider["canonical_smiles"] == candidate.get("canonical_smiles") == structure.get("canonical_smiles")
                and provider["graph_fingerprint"] == recorded.get("graph_fingerprint") == structure.get("graph_fingerprint"))

def assessment_project_id():
    return st.session_state.get("assessment_project_id") or (st.session_state.evidence_package or {}).get("worker_report", {}).get("harness", {}).get("project_id")

def _dose_matches_snapshot(result):
    return isinstance(result, dict) and (result.get("ttc_info") or {}).get("daily_dose_mg") == daily_dose_mg


def _structure_matches_snapshot(result):
    if not isinstance(result, dict):
        return False
    current = build_structure_profile(st.session_state.get("smiles", st.session_state.get("workbench_smiles", "")))
    return bool(current and current["canonical_smiles"] == result.get("canonical_smiles"))


def _nora_snapshot_is_current(result):
    """Bind the optional digest to the complete, committed assessment scope."""
    if not isinstance(result, dict):
        return False
    stored = result.get("structure_audit")
    if not isinstance(stored, dict) or stored.get("status") != "passed":
        return False
    current = canonical_molecule_from_smiles(st.session_state.get("smiles", ""))[1]
    current_name = st.session_state.get("compound_name_input", st.session_state.get("workbench_compound_name", ""))
    if workspace == "Toxicity Evidence Review":
        current_name = st.session_state.get("ntr_compound_name", current_name)
    package = st.session_state.get("evidence_package")
    source_review = package.get("pharmacopoeial_review") if isinstance(package, dict) else None
    source_input = source_review.get("input") if isinstance(source_review, dict) else None
    snapshot_form = st.session_state.get("assessment_dosage_form") or (source_input.get("dosage_form") if isinstance(source_input, dict) else None)
    ttc = result.get("ttc_info")
    dose = ttc.get("daily_dose_mg") if isinstance(ttc, dict) else None
    return bool(current.get("status") == "passed"
                and current.get("canonical_smiles") == result.get("canonical_smiles") == stored.get("canonical_smiles")
                and current.get("input_sha256") == stored.get("input_sha256")
                and current.get("graph_fingerprint") == stored.get("graph_fingerprint")
                and assessment_project_id() == project_id
                and st.session_state.get("assessment_compound_name", "") == current_name
                and isinstance(dose, (int, float)) and not isinstance(dose, bool)
                and math.isfinite(dose) and _dose_matches_snapshot(result)
                and snapshot_form == dosage_form
                and audit_rule_atoms(result).get("status") == "passed")


def _open_evidence_review():
    # Native button callbacks run before the next script pass, so existing
    # widgets and per-project NTR evidence are preserved.
    name = st.session_state.get("compound_name_input", st.session_state.get("workbench_compound_name", ""))
    st.session_state.workbench_compound_name = name
    st.session_state.workbench_smiles = st.session_state.get("smiles", st.session_state.get("workbench_smiles", ""))
    st.session_state.ntr_compound_name = name
    st.session_state.workspace = "Toxicity Evidence Review"

def build_structure_profile(smiles_value):
    if not RDKIT_AVAILABLE or not smiles_value:
        return None
    mol, structure_audit = canonical_molecule_from_smiles(smiles_value)
    if mol is None:
        return None
    canonical_smiles = structure_audit["canonical_smiles"]
    fragment_count = structure_audit["summary"]["fragment_count"]
    logp_available = fragment_count == 1
    return {
        "mol": mol,
        "canonical_smiles": canonical_smiles,
        "formula": structure_audit["summary"]["formula"],
        "molecular_weight": round(Descriptors.MolWt(mol), 2),
        "logp": round(Descriptors.MolLogP(mol), 2) if logp_available else None,
        "tpsa": round(Descriptors.TPSA(mol), 2),
        "hbd": Lipinski.NumHDonors(mol),
        "hba": Lipinski.NumHAcceptors(mol),
        "rotatable_bonds": Lipinski.NumRotatableBonds(mol),
        "ring_count": Lipinski.RingCount(mol),
        "heavy_atoms": mol.GetNumHeavyAtoms(),
        "structure_audit": structure_audit,
        "property_scope": {
            "basis": "whole_preserved_input_graph", "fragment_count": fragment_count,
            "individual_component_or_active_parent_selected": False,
            "composition_established": False,
            "logp_status": "available" if logp_available else "withheld_disconnected_graph",
            "logp_reason": None if logp_available else "No mixture/salt partition model is established for the disconnected input graph.",
        },
    }

def render_molecule_svg(mol, highlight_atoms=None, width=620, height=420, *, show_atom_indices=False, highlight_role=None):
    options = {} if show_atom_indices is False else {"show_atom_indices": show_atom_indices}
    if highlight_role is not None:
        options["highlight_role"] = highlight_role
    return _standard_molecule_svg(mol, highlight_atoms=highlight_atoms, width=width, height=height, **options)

def show_molecule(mol, highlight_atoms=None, width=620, height=420, *, show_atom_indices=False, highlight_role=None):
    svg = render_molecule_svg(mol, highlight_atoms=highlight_atoms, width=width, height=height,
                              show_atom_indices=show_atom_indices, highlight_role=highlight_role)
    if not svg:
        st.warning(tx("분자 그림을 표시할 수 없습니다. 구조 정보를 확인해 주세요."))
        if RDKIT_AVAILABLE and mol is not None:
            st.code(Chem.MolToSmiles(mol, isomericSmiles=True), language="text")
        return
    st.markdown(
        f"""
        <div class="tg-molecule-stage" style="aspect-ratio:{width}/{height};">
            {svg}
        </div>
        """,
        unsafe_allow_html=True,
    )
    return svg


@st.dialog(tx("구조 확대"), width="large")
def show_structure_detail(mol, highlights, show_indices, highlight_role=None):
    st.caption(tx("입력 구조의 2D 표현 · 물질 동일성·독성 검증 아님"))
    show_molecule(mol, highlights, width=1000, height=620, show_atom_indices=show_indices, highlight_role=highlight_role)
    if highlight_role == "descriptive_functional_groups":
        st.caption(tx("청록색 = 선택한 작용기의 패턴 일치 원자 · 독성 규칙 신호 아님"))
    if show_indices:
        st.caption(tx("숫자는 정규화 구조의 0부터 시작하는 원자 인덱스입니다."))

def collect_alert_atoms(result):
    atoms = set()
    for alert in result.get("expert_alerts", []):
        for match in alert.get("matched_atoms", []) or []:
            atoms.update(match)
    return sorted(atoms)

def toxic_alerts(result):
    rows = []
    seen = set()
    for alert in result.get("alerts", []) + result.get("expert_alerts", []):
        key = (alert.get("method"), alert.get("alert"), str(alert.get("matched_atoms")))
        if key in seen:
            continue
        seen.add(key)
        rows.append(alert)
    return rows

def genotoxic_alert_rows(result):
    rows = []
    for alert in toxic_alerts(result):
        if not alert.get("matched_atoms") and alert.get("method") != "Expert Rule-based":
            link = "Local historical dossier assertion; source verification required"
            functional_group = "Whole molecule / local dossier record"
            alert_type = "Unverified local record"
        else:
            link = alert.get("mechanism") or alert.get("reasoning") or "Structural alert linked to DNA-reactive mutagenicity review."
            functional_group = alert.get("alert")
            alert_type = "Structural alert"
        rows.append(
            {
                "Type": alert_type,
                "Functional group / structural region": functional_group,
                "Genotoxicity linkage": link,
                "Matched atoms": str(alert.get("matched_atoms") or "N/A"),
                "Evidence": alert.get("reference") or alert.get("evidence") or "N/A",
            }
        )
    return rows

def collect_evidence_alert_atoms(evidence_objects):
    atoms = set()
    for item in evidence_objects or []:
        details = item.get("details") or {}
        for match in details.get("matched_atoms", []) or []:
            atoms.update(match)
    return sorted(atoms)

def evidence_alert_rows(evidence_objects):
    rows = []
    for item in evidence_objects or []:
        if item.get("alert") or item.get("method"):
            details = item.get("details") or {}
            rows.append({
                "Method": item.get("method") or details.get("method"),
                "Alert": item.get("alert") or details.get("alert"),
                "Matched atoms": details.get("matched_atoms"),
                "Mechanism": item.get("mechanism") or details.get("mechanism"),
                "Reasoning": item.get("reasoning"),
            })
    return rows

def _be_project_context():
    return {
        "project_id": project_id,
        "reference_product": reference_product,
        "dosage_form": dosage_form,
        "submission_pathway": submission_path,
        "development_stage": development_stage,
        "analyst": analyst,
        "daily_dose_mg": daily_dose_mg,
        "compound_name": st.session_state.get("be_current_compound_name", st.session_state.get("assessment_compound_name", "")),
        "smiles": st.session_state.smiles,
    }


def _be_fingerprint(profile, runs, seed, backend):
    profile_data = {"columns": list(profile.columns), "rows": profile.to_dict("records")} if isinstance(profile, pd.DataFrame) else profile
    payload = {"schema": "dissolution-f2-simulation.v2", "profile": profile_data,
               "simulation_runs": runs, "seed": seed, "backend": backend,
               "project_context": _be_project_context()}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def current_be_result():
    """Expose only a result bound to the current profile, controls and context."""
    result = st.session_state.get("be_result")
    if result is None:
        return None
    saved = st.session_state.get("be_calculation_settings", {"runs": 2000, "seed": 1729, "backend": "Python"})
    fingerprint = _be_fingerprint(st.session_state.be_profile,
        st.session_state.get("be_simulation_runs", saved["runs"]), st.session_state.get("be_seed", saved["seed"]),
        str(st.session_state.get("be_backend", saved["backend"])).lower())
    if (getattr(result, "schema", None) != "dissolution-f2-simulation.v2"
            or st.session_state.get("be_request_fingerprint") != fingerprint):
        st.session_state.be_result = None
        st.session_state.be_export = None
        st.session_state.be_invalidation_notice = True
        return None
    return result


def render_bioequivalence_module():
    st.session_state.be_current_compound_name = input_name
    st.subheader(tx("용출의 차이를 읽다"))
    st.caption(tx("평균 곡선 → 시점별 차이 → 모형 시나리오. 기본 표는 설명용 합성 예시입니다."))
    initial_profile = st.session_state.be_profile
    if not isinstance(initial_profile, pd.DataFrame) or initial_profile.columns.duplicated().any():
        st.session_state.be_result = None
        st.session_state.be_export = None
        st.error(tx("Profile validation failed: a table with seven unique dissolution columns is required."))
        return
    with st.expander(tx("입력 데이터 · 평균 / 표본 SD / 용출 단위 수"), expanded=False):
        st.caption(tx("SD는 백분율 포인트 단위의 표본 표준편차입니다. n은 임상 대상자가 아닌 용출 단위 수입니다."))
        editor_language = st.session_state.get("be_profile_editor_language", language())
        editor_text = lambda source: tx(source, locale=editor_language)
        configs = {
            "Time (min)": st.column_config.NumberColumn(editor_text("Time (min)"), min_value=0.0, step=5.0),
            "Reference Mean (%)": st.column_config.NumberColumn(editor_text("Reference Mean (%)"), min_value=0.0, max_value=100.0, step=1.0),
            "Reference SD": st.column_config.NumberColumn(editor_text("Reference SD"), min_value=0.0, step=0.1),
            "Reference n": st.column_config.NumberColumn(editor_text("Reference n"), min_value=2, step=1),
            "Test Mean (%)": st.column_config.NumberColumn(editor_text("Test Mean (%)"), min_value=0.0, max_value=100.0, step=1.0),
            "Test SD": st.column_config.NumberColumn(editor_text("Test SD"), min_value=0.0, step=0.1),
            "Test n": st.column_config.NumberColumn(editor_text("Test n"), min_value=2, step=1),
        }
        configs = {column: config for column, config in configs.items() if column in initial_profile and pd.api.types.is_numeric_dtype(initial_profile[column])}
        revision = hashlib.sha256(json.dumps(initial_profile.to_dict("records"), sort_keys=True, default=str).encode()).hexdigest()[:16]
        edited_profile = st.data_editor(initial_profile, num_rows="dynamic", width="stretch", hide_index=True,
            alt=editor_text("시간별 기준품·시험품의 평균 용출률, 표본 표준편차와 단위 수"), column_config=configs, key="be_profile_editor:" + revision)
    st.session_state.be_profile = edited_profile
    st.session_state.be_profile_editor_language = language()
    if editor_language != language():
        # Flush edits through the original editor identity before changing its
        # translated column config; a new identity otherwise drops the delta.
        st.rerun()
    profile_error, summary_df = None, None
    try:
        summary_df = dissolution_profile_summary(edited_profile)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        profile_error = str(exc)
        st.error(t("입력 점검 실패: {error}", "Profile validation failed: {error}", error=profile_error))
        st.caption(tx("누락·오류 행을 제거하거나 값을 대신 채우지 않습니다."))
    saved = st.session_state.get("be_calculation_settings", {"runs": 2000, "seed": 1729, "backend": "Python"})
    controls = st.columns([1, 1, 1, 1.5], vertical_alignment="bottom")
    with controls[0]:
        simulation_runs = st.number_input(tx("Simulation runs"), min_value=1, max_value=100000, value=saved["runs"], step=500, key="be_simulation_runs")
    with controls[1]:
        seed = st.number_input(tx("Simulation seed"), min_value=0, max_value=2147483647, value=saved["seed"], step=1, key="be_seed")
    with controls[2]:
        backend_label = localized_selectbox(tx("Simulation backend"), ["Python", "R"], index=0 if saved["backend"] == "Python" else 1, key="be_backend")
    with controls[3]:
        calculate = st.button(tx("Calculate f2 and simulation"), width="stretch", type="primary", disabled=profile_error is not None, key="be_calculate")
    st.session_state.be_calculation_settings = {"runs": int(simulation_runs), "seed": int(seed), "backend": backend_label}
    backend = backend_label.lower()
    fingerprint = _be_fingerprint(edited_profile, simulation_runs, seed, backend)
    result = current_be_result()
    if profile_error:
        st.session_state.be_result = None
        st.session_state.be_export = None
        result = None
    if st.session_state.pop("be_invalidation_notice", False):
        st.info(tx("입력·설정 변경 · 이전 용출 결과를 지웠습니다."))
    if calculate:
        st.session_state.be_result = None
        st.session_state.be_export = None
        st.session_state.be_calculation_error = None
        try:
            result = calculate_f2(edited_profile, simulation_runs=int(simulation_runs), seed=int(seed), backend=backend)
            st.session_state.be_result = result
            st.session_state.be_request_fingerprint = fingerprint
        except (ValueError, TypeError, RuntimeError, OSError) as exc:
            result = None
            st.session_state.be_calculation_error = {"fingerprint": fingerprint, "message": str(exc)}
    error = st.session_state.get("be_calculation_error")
    if error and error.get("fingerprint") == fingerprint:
        st.error(t("용출 계산 중단: {error}", "Dissolution calculation blocked: {error}", error=error["message"]))
    if summary_df is not None:
        render_result_guide("dissolution")
        if result:
            a, b = st.columns([1, 2])
            with a:
                st.metric(tx("f2 · 기술 통계"), result.f2, border=True)
            with b:
                st.metric(tx("모형 시뮬레이션 2.5–97.5%"), f"{result.simulation_interval_low:.2f} — {result.simulation_interval_high:.2f}", border=True)
            st.caption(t("기술적 기준: f2 {comparison} 50 · 반올림 전 {value:.12g} · 임상 동등성 미확정",
                         "Descriptive threshold: f2 {comparison} 50 · unrounded {value:.12g} · clinical BE is not established",
                         comparison='≥' if result.descriptive_threshold_met else '<', value=result.f2_unrounded))
        render_dissolution_insights(edited_profile, result)
    st.caption(tx("독립 정규모형 시뮬레이션 · 경험적 부트스트랩/EMA Expected-f2 절차/임상 BE 확률이 아닙니다."))
    if result:
        st.caption(t("{backend} · 시드 {seed} · {runs:,}회 · 검토 항목 {issues}개",
                     "{backend} · seed {seed} · {runs:,} runs · {issues} review items",
                     backend=result.backend, seed=result.seed, runs=result.simulation_runs, issues=len(result.applicability_issues)))
        with st.expander(tx("근거·방법·한계 및 계산 상세")):
            st.metric(tx("조건부 시뮬레이션 빈도 · f2 ≥ 50"), f"{result.simulated_fraction_f2_ge_50:.1%}")
            st.caption(tx("모형 가정에 따른 반복 빈도입니다. 신뢰구간 또는 생물학적 동등성 확률이 아닙니다."))
            st.write(result.backend_version)
            st.write(result.method_note)
            st.write(result.variability_policy)
            st.markdown(tx("**검토할 조건**"))
            for issue in result.applicability_issues:
                st.write("• " + issue)
            st.markdown(tx("**모형 가정**"))
            for assumption in result.simulation_assumptions:
                st.write("• " + assumption)
            st.markdown(tx("**해석의 한계**"))
            for limitation in result.limitations:
                st.write("• " + limitation)
        export = {
            "schema": "toxiscope-dissolution-review.v2",
            "method": "Descriptive f2 and independent-normal parametric simulation",
            "project_context": _be_project_context(),
            "profile_columns": list(edited_profile.columns), "profile": edited_profile.to_dict("records"),
            "calculation_inputs": {"simulation_runs": int(simulation_runs), "seed": int(seed), "backend": backend},
            "calculation_fingerprint": fingerprint,
            "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "backend": result.backend, "backend_version": result.backend_version},
            "result": result.to_dict(), "simulation_assumptions": result.simulation_assumptions,
            "limitations": result.limitations, "clinical_be_established": False, "regulatory_acceptance": "Not established",
        }
        st.session_state.be_export = export
        st.download_button(tx("Download dissolution calculation + provenance"), json.dumps(export, ensure_ascii=False, indent=2, default=str),
                           "toxiscope-dissolution-review.json", "application/json", key="be_download:" + fingerprint)
    with st.expander(tx("입력 통계·참고 지침")):
        if summary_df is not None:
            st.dataframe(summary_df, width="stretch", hide_index=True, alt=tx("입력 용출 자료의 기술 통계"))
        st.dataframe(pd.DataFrame(FDA_BE_GUIDANCE_SOURCES), width="stretch", hide_index=True, alt=tx("방법 검토를 위한 참고 자료; 지침 준수 또는 규제 승인을 의미하지 않음"))


def _structure_review(res):
    stored = res.get("structure_audit") if isinstance(res, dict) else None
    raw_input = stored.get("input_smiles") if isinstance(stored, dict) else None
    profile = build_structure_profile(raw_input) if isinstance(raw_input, str) else None
    if profile:
        structure = profile["structure_audit"]
    elif isinstance(raw_input, str):
        structure = canonical_molecule_from_smiles(raw_input)[1]
    elif isinstance(stored, dict) and isinstance(stored.get("status"), str) and stored["status"] in {"failed", "unavailable"}:
        structure = copy.deepcopy(stored)
    else:
        structure = None
    rule_atoms = audit_rule_atoms(res)
    display_bound = bool(profile and isinstance(stored, dict) and isinstance(structure, dict)
                         and profile["canonical_smiles"] == res.get("canonical_smiles") == rule_atoms.get("canonical_smiles")
                         and structure["graph_fingerprint"] == rule_atoms.get("graph_fingerprint")
                         and structure["input_sha256"] == stored.get("input_sha256"))
    if rule_atoms.get("status") == "passed" and not display_bound:
        rule_atoms = copy.deepcopy(rule_atoms)
        rule_atoms.update(status="failed", trusted_highlight_atoms=None)
        rule_atoms["checks"].append({"check_id": "display_binding", "status": "failed",
                                     "detail": "The displayed graph and assessed source snapshot do not match; overlay withheld."})
    trusted = rule_atoms.get("trusted_highlight_atoms") if rule_atoms.get("status") == "passed" else None
    highlights = list(trusted) if isinstance(trusted, list) else []
    origin = st.session_state.get("assessment_structure_origin") or (st.session_state.evidence_package or {}).get("structure_origin")
    if not (isinstance(origin, dict) and isinstance(structure, dict)
            and origin.get("schema") == "structure-input-origin.v1" and origin.get("identity_verified") is False
            and origin.get("project_id") == assessment_project_id()
            and origin.get("compound_name") == st.session_state.get("assessment_compound_name", "")
            and origin.get("input_sha256") == structure.get("input_sha256")
            and origin.get("graph_fingerprint") == structure.get("graph_fingerprint")
            and origin.get("canonical_smiles") == structure.get("canonical_smiles")
            and (origin.get("kind") == "manual_smiles" or origin.get("kind") == "search_candidate"
                 and _candidate_matches_structure(origin.get("candidate"), structure))):
        origin = None
    review = {
        "schema": "toxiguard-structure-review.v1",
        "scope": "Technical input, transformation and stored-rule mapping checks; not identity, toxicity or regulatory validation.",
        "context": {"project_id": assessment_project_id(), "compound_name": st.session_state.get("assessment_compound_name", ""),
                    "daily_dose_mg": (res.get("ttc_info") or {}).get("daily_dose_mg")},
        "structure_audit": structure, "rule_atom_audit": rule_atoms,
        "display_canonical_smiles": profile["canonical_smiles"] if profile else None,
        "assessment_canonical_smiles": res.get("canonical_smiles"),
        "highlighting_status": "displayed" if highlights else "no_matches" if trusted == [] else "withheld",
        "trusted_highlight_atoms": trusted,
        "raw_assessment_preserved": True,
        "structure_origin": copy.deepcopy(origin),
    }
    return profile, review, highlights


def render_sar_results(res):
    if res.get("status") == "error":
        st.error(res.get("message", "Screening could not be completed."))
        return
    # Pure saved-packet replay before charts, NORA and exports; no Java/network.
    model = res.get("statistical_model") or {}
    package = st.session_state.evidence_package
    if model.get("run_status") != "not_performed":
        checked = attach_statistical_result(res, model)
        if checked != res or (isinstance(package, dict) and package.get("assessment") != res):
            if isinstance(package, dict):
                parent = copy.deepcopy(package)
                parent["assessment"] = copy.deepcopy(res)
                package = attach_package_model_result(parent, model,
                    compound_name=st.session_state.get("assessment_compound_name"))
                st.session_state.evidence_package = package
                res = package["assessment"]
            else:
                res = checked
            st.session_state.results = res
            st.session_state.evidence_export = None
            invalidate_nora_digest()
    render_result_guide("structure")
    current = build_structure_profile(st.session_state.smiles)
    if (
        not current
        or current["canonical_smiles"] != res.get("canonical_smiles")
        or assessment_project_id() != project_id
        or st.session_state.get("assessment_compound_name", "") != st.session_state.get("workbench_compound_name", "")
        or not _dose_matches_snapshot(res)
    ):
        st.warning(tx("입력·프로젝트·용량 변경 · 아래는 마지막 분석 스냅샷입니다. 현재 입력으로 재분석해 주세요."))
    profile, review, highlights = _structure_review(res)
    source_package = st.session_state.evidence_package or {}
    stored_source_review = source_package.get("pharmacopoeial_review")
    stored_source_input = stored_source_review.get("input", {}) if isinstance(stored_source_review, dict) else {}
    snapshot_dosage_form = st.session_state.get("assessment_dosage_form") or stored_source_input.get("dosage_form")
    pharmacopoeial_review = build_pharmacopoeial_review(st.session_state.get("assessment_compound_name", ""),
        (res.get("structure_audit") or {}).get("input_smiles"), dosage_form=snapshot_dosage_form)
    review["pharmacopoeial_review"] = copy.deepcopy(pharmacopoeial_review)
    st.session_state.pharmacopoeial_review_export = copy.deepcopy(pharmacopoeial_review)
    impurity_inventory = build_impurity_inventory(pharmacopoeial_review, st.session_state.degradants)
    review["impurity_inventory"] = copy.deepcopy(impurity_inventory)
    st.session_state.impurity_inventory_export = copy.deepcopy(impurity_inventory)
    groups: dict[str, Any] = describe_functional_groups(profile["structure_audit"]["input_smiles"] if profile else None)
    if profile and (groups.get("canonical_smiles") != profile["canonical_smiles"]
                    or groups.get("graph_fingerprint") != profile["structure_audit"]["graph_fingerprint"]):
        groups = {"schema": "descriptive-functional-groups.v1", "status": "unavailable", "groups": [],
                  "limits": ["The annotation graph does not match the displayed input graph."]}
    review["functional_groups"] = copy.deepcopy(groups)
    alerts = toxic_alerts(res)
    digest_profile_fields = ("canonical_smiles", "formula", "molecular_weight", "logp", "tpsa", "hbd", "hba",
                             "rotatable_bonds", "ring_count", "heavy_atoms", "structure_audit", "property_scope")
    digest_profile = {key: profile[key] for key in digest_profile_fields if key in profile} if profile else None
    digest_audit = res.get("structure_audit") or {}
    digest_name = st.session_state.get("assessment_compound_name", "")
    digest_context = {"project_id": assessment_project_id(), "compound_name": digest_name,
                      "daily_dose_mg": (res.get("ttc_info") or {}).get("daily_dose_mg"),
                      "dosage_form": snapshot_dosage_form, "input_sha256": digest_audit.get("input_sha256"),
                      "graph_fingerprint": digest_audit.get("graph_fingerprint")}
    render_nora_digest(digest_name, res, impurity_inventory, structure_profile=digest_profile,
                       context_label=f"{assessment_project_id()} / {digest_name}", context=digest_context,
                       is_current=_nora_snapshot_is_current(res))
    with st.container(border=True, key="sar-qsar-controls"):
        st.markdown(t("### Ames QSAR · 유사물질 기반 모델", "### Ames QSAR · analogue-based model"))
        st.caption(t("무료 VEGA 1.2.6의 Ames kNN 1.0.1을 서버 내부에서 실행합니다. 최초 요청 시 공식 모델 파일 약 218 MiB를 내려받습니다. 입력 구조는 외부 모델 서비스로 전송하지 않습니다.",
                     "Runs the free VEGA 1.2.6 Ames kNN 1.0.1 model inside this server. The first request downloads about 218 MiB of official model files. Input structures are not sent to an external prediction service."))
        current = _nora_snapshot_is_current(res)
        if not current:
            st.info(t("현재 입력으로 구조 분석을 다시 실행한 뒤 QSAR 모델을 요청하세요.", "Reassess the current inputs before requesting the QSAR model."))
        if st.button(t("QSAR 모델 실행", "Run QSAR model"), key="sar_run_qsar_model", disabled=not current, icon=":material/model_training:"):
            with st.spinner(t("로컬 모델 준비·실행 중…", "Preparing/running the local model…")):
                model_result = qsar_vega.run_vega(res.get("canonical_smiles"), allow_download=True)
                updated = attach_package_model_result(st.session_state.evidence_package, model_result, compound_name=digest_name)
            st.session_state.evidence_package = updated
            st.session_state.results = updated["assessment"]
            st.session_state.evidence_export = None
            invalidate_nora_digest()
            st.rerun()
        st.caption(t("모델 예측·적용영역은 실제 시험 결과와 구분합니다. 독립적 상보성 검증·최종 ICH M7 분류·니트로사민 허용섭취량을 자동 결정하지 않습니다.",
                     "Model predictions/applicability remain separate from assay results. Independent complementarity, final ICH M7 class and nitrosamine acceptable intakes are not automatically established."))
    map_col, signal_col = st.columns([1.25, 1])
    with map_col:
        with st.container(border=True):
            icon_heading(tx("구조 지도"), "molecule")
            st.caption(tx("입력 구조의 2D 표현 · 물질 동일성·독성 검증 아님"))
            if profile:
                summary = profile["structure_audit"]["summary"]
                st.caption(t("{formula} · {weight} Da · 연결 성분 {fragments} · 형식 전하 {charge:+d}",
                             "{formula} · {weight} Da · {fragments} connected components · formal charge {charge:+d}",
                             formula=profile["formula"], weight=profile["molecular_weight"], fragments=summary["fragment_count"], charge=summary["formal_charge"]))
                show_indices = st.session_state.get("structure_atom_indices", False) is True
                drawing = st.empty()
                mode = localized_segmented_control(tx("강조 보기"), ["규칙 신호", "작용기"], format_func=option_formatter(),
                                            default="규칙 신호", key="structure_overlay_mode") or "규칙 신호"
                selected_groups = {"selected_ids": [], "highlight_atoms": [], "selection_label": "선택 안 함"}
                if mode == "작용기":
                    selected_groups = render_functional_group_selector(groups, key="functional_group_selection")
                else:
                    matched = [row for row in groups.get("groups", []) if row.get("status") == "completed" and (row.get("match_count") or 0) > 0]
                    if matched:
                        chips = "".join('<span class="tg-group-chip">' + escape(structure_text(str(row["label"]))) + ' <b>' + str(row["match_count"]) + '</b></span>' for row in matched)
                        st.html('<div class="tg-group-strip" aria-label="계산된 작용기 패턴 일치 수">' + chips + '</div>')
                        st.caption(tx("작용기 패턴 일치 · ‘작용기’ 보기를 선택하면 해당 원자를 강조합니다."))
                    elif groups.get("status") == "completed":
                        st.caption(tx("현재 작용기 정의에서 일치 없음 · 작용기 부재를 입증하지 않습니다."))
                    else:
                        st.caption(tx("작용기 표시 범위 미확인"))
                displayed_atoms = selected_groups["highlight_atoms"] if mode == "작용기" else highlights
                highlight_role = "descriptive_functional_groups" if mode == "작용기" else None
                with drawing.container():
                    svg = show_molecule(profile["mol"], displayed_atoms, width=620, height=310,
                                        show_atom_indices=show_indices, highlight_role=highlight_role)
                review["display_layer"] = {"mode": mode, **copy.deepcopy(selected_groups), "displayed_atoms": list(displayed_atoms),
                                           "scope": "Descriptive annotations are separate from stored toxicology rule alerts."}
                with st.container(horizontal=True, vertical_alignment="center"):
                    if st.button(tx("구조 확대"), icon=":material/zoom_in:", key="structure_expand"):
                        show_structure_detail(profile["mol"], displayed_atoms, show_indices, highlight_role)
                    with st.popover(tx("보기·저장"), icon=":material/tune:"):
                        st.toggle(tx("원자 번호 보기"), value=show_indices, key="structure_atom_indices",
                                  help=tx("정규화 구조의 0부터 시작하는 인덱스입니다. 입력 문자열의 순서와 다를 수 있습니다."))
                        if svg:
                            st.download_button(tx("구조 SVG"), svg, "toxiguard-structure.svg", "image/svg+xml",
                                               icon=":material/download:", key="parent_structure_svg")
                        st.code(profile["canonical_smiles"], language="text")
                if mode == "작용기":
                    st.caption(tx("청록색 = 선택한 작용기 패턴의 원자 · 독성 신호·위험도 아님"))
                if summary["unspecified_stereo_count"]:
                    st.warning(t("미지정 입체 요소 {count}개 · 원본 상태를 보존했으며 배치를 추정하지 않았습니다.",
                                 "{count} unspecified stereochemical elements · retained as supplied; no configuration was inferred.", count=summary["unspecified_stereo_count"]))
            else:
                st.info(tx("원본 구조를 처리하지 못해 분자 그림을 보류했습니다."))
            if review["highlighting_status"] == "withheld":
                st.warning(tx("규칙 강조 원자 점검이 완료되지 않아 규칙 강조를 보류했습니다. 저장된 원본 기록은 유지합니다."))
            elif highlights and st.session_state.get("structure_overlay_mode") != "작용기":
                st.caption(tx("반투명 강조 = 일치 규칙의 원자 · 독성 확률 아님"))
            elif st.session_state.get("structure_overlay_mode") != "작용기":
                st.caption(tx("빨강·파랑은 원소 색상 · 규칙 강조 없음"))
            features = render_structure_features(profile["canonical_smiles"] if profile else None)
    with signal_col:
        coverage = render_screening_banner(res, rule_atom_audit=review["rule_atom_audit"])
        render_source_quality_issues(source_package if "source_quality_issues" in source_package else res)
        with st.expander(t("규칙별 실행 상세", "Rule execution details"), icon=":material/fact_check:"):
            render_rule_coverage(coverage, features)
            if res.get("historical_evidence"):
                st.warning(tx("로컬 문헌 기록 · 출처 미검증"))
        render_structure_audit(review["structure_audit"], rule_atom_audit=review["rule_atom_audit"], key_prefix="parent")
        render_structure_origin(review["structure_origin"])
    with st.container(key="sar-genotox-dashboard"):
        if st.session_state.pop("_ndsri_comparison_activate", False):
            st.session_state["_i18n_tab_index:sar_methods"] = 2
        method_tabs = localized_tabs([t("구조 경고·QSAR", "Structural alerts and QSAR"), t("허용섭취량·ICH M7", "Acceptable intake and ICH M7"), t("NDSRI 비교", "NDSRI comparison")], key="sar_methods")
        with method_tabs[0]:
            render_genotox_dashboard(res, key_prefix="sar-genotox")
        with method_tabs[1]:
            package = copy.deepcopy(st.session_state.evidence_package or {})
            saved_intake_review = package.get("intake_classification_review")
            intake_review = replay_intake_review(res, saved_intake_review) if saved_intake_review is not None else build_intake_classification_review(res)
            if saved_intake_review is None or intake_review != saved_intake_review:
                original_package = copy.deepcopy(package)
                package = refresh_package_intake_review(package, compound_name=digest_name)
                package["stored_package_before_intake_replay"] = original_package
                intake_review = package["intake_classification_review"]
            package["intake_classification_review"] = intake_review
            intake_export_package = package
            render_intake_classification_review(res, intake_review, key_prefix="sar-intake")
            intake_request = render_intake_review_form(intake_review, is_current=_nora_snapshot_is_current(res))
            if intake_request is not None:
                st.session_state.evidence_package = attach_package_intake_review(st.session_state.evidence_package, intake_request, compound_name=digest_name)
                st.session_state.evidence_export = None
                st.rerun()
        with method_tabs[2]:
            active_comparison = st.session_state.get("_i18n_tab_index:sar_methods") == 2
            if active_comparison:
                st.html('<span id="ndsri-comparison-board"></span>')
            render_ndsri_comparison(current_package=intake_export_package if _nora_snapshot_is_current(res) else None,
                                    key_prefix="sar-ndsri-comparison", compact=not active_comparison)
    st.session_state.structure_review_export = copy.deepcopy(review)
    render_review_next_step()
    st.button(tx("시험자료·출처 검토 열기"), icon=":material/description:", key="sar_open_evidence_review", on_click=_open_evidence_review)
    install_result_styles()
    with st.container(key="sar-results-graphics"):
        tabs = localized_tabs([tx("근거의 구성"), tx("구조·물성"), tx("분해·불순물"), tx("검토·내보내기")], key="sar_results")
    with tabs[0]:
        render_result_heading("evidence", tx("근거 기록의 출처"),
            t("현재 패키지에 담긴 기록을 유형별 건수와 구성으로 살펴봅니다.",
              "Explore the current package by record type, count and composition."))
        render_record_inventory(res, show_heading=False)
        with st.expander(tx("원문 근거와 메커니즘"), icon=":material/menu_book:"):
            for number, alert in enumerate(alerts):
                with st.container(border=True, key=f"sar-evidence-record-{number}"):
                    st.markdown(f"**{alert.get('alert')}**")
                    st.write(alert.get("mechanism") or alert.get("reasoning"))
                    st.caption(alert.get("reference") or alert.get("evidence") or "")
                    st.write({"method": alert.get("method"), "matched_atoms": alert.get("matched_atoms"), "reasoning": alert.get("reasoning")})
            evidence_rows = [{key: json.dumps(value, ensure_ascii=False, default=str) if isinstance(value, (dict, list)) else value for key, value in item.items()} for item in res.get("evidence_objects", [])]
            st.dataframe(pd.DataFrame(evidence_rows), hide_index=True, width="stretch", alt=tx("원래 출처·검토 이유를 보존한 근거 기록"))
        detail = get_experimental_detail(res.get("canonical_smiles"))
        if detail:
            with st.expander(tx("로컬 독성 자료 · 미검증")):
                st.warning(tx("Local historical toxicology dossier (unverified). The cited studies and assay details have not been independently verified."))
                st.write(detail.get("overall_conclusion", ""))
                st.dataframe(pd.DataFrame(detail.get("assay_data", [])), hide_index=True, width="stretch", alt=tx("독립 검증되지 않은 로컬 시험 주장"))
    with tabs[1]:
        render_result_heading("properties", tx("계산 물성 · 구조 기술"),
            t("분자 구성, 분배·극성, 결합 특징을 같은 입력 구조에서 계산한 값입니다.",
              "Molecular composition, partition/polarity and bond features are calculated from the same input structure."))
        if profile:
            if profile["property_scope"]["fragment_count"] > 1:
                st.warning(t("다단편 입력의 cLogP는 보류합니다. 혼합물·염의 분배계수 모델은 없으며 나머지 물성은 보존된 전체 입력 그래프의 계산값입니다. 개별 성분·혼합비·활성 모체를 자동 선택하지 않습니다.",
                             "cLogP is withheld for this disconnected input. No mixture/salt partition model is established; other descriptors describe the whole preserved input graph. Individual components, composition and an active parent are not selected automatically."))
            identity, polarity = st.columns(2, gap="medium")
            with identity:
                with st.container(border=True, key="sar-property-identity"):
                    st.markdown(t("#### 분자 구성", "#### Molecular composition"))
                    a, b = st.columns(2)
                    a.metric(t("분자식", "Formula"), profile["formula"], border=True)
                    b.metric(t("분자량", "Molecular weight"), profile["molecular_weight"], border=True)
                    b.caption("g/mol")
            with polarity:
                with st.container(border=True, key="sar-property-polarity"):
                    st.markdown(t("#### 분배·극성", "#### Partition and polarity"))
                    a, b = st.columns(2)
                    a.metric("cLogP", profile["logp"] if profile["logp"] is not None else "—", border=True)
                    if profile["logp"] is None:
                        a.caption(t("다단편 구조 · 적용범위 미확인으로 보류", "Disconnected graph; applicability not established"))
                    b.metric("TPSA", profile["tpsa"], border=True)
                    st.caption(t("cLogP: 무차원 · TPSA: Å²", "cLogP: dimensionless · TPSA: Å²"))
            with st.container(border=True, key="sar-property-bonds"):
                st.markdown(t("#### 결합과 구조 크기", "#### Bonds and structural size"))
                d, e, f = st.columns(3)
                d.metric(tx("수소결합 주개 / 받개"), f'{profile["hbd"]} / {profile["hba"]}', help=tx("RDKit의 구조 기반 계산값입니다."), border=True)
                e.metric(tx("회전 가능 결합"), profile["rotatable_bonds"], border=True)
                f.metric(tx("고리 / 중원자"), f'{profile["ring_count"]} / {profile["heavy_atoms"]}', border=True)
            st.caption(tx("입력 구조를 계산한 기술값 · 측정 물성·임상 안전성·물질 동일성 검증 아님"))
            with st.expander(t("계산 기준 구조 · SMILES", "Calculation structure · SMILES")):
                st.code(profile["canonical_smiles"], language="text")
            render_property_comparison(
                profile["canonical_smiles"],
                st.session_state.get("assessment_compound_name", ""),
                impurity_inventory["rows"],
                key_prefix="sar-properties",
            )
        st.dataframe(pd.DataFrame(genotoxic_alert_rows(res)), hide_index=True, width="stretch", alt=tx("규칙 일치 및 미검증 로컬 기록의 구분"))
    with tabs[2]:
        render_result_heading("impurities", tx("분해·불순물"),
            t("참고 구조, 시험 기록, 반응 가설을 각각의 출처와 조건에 연결해 살펴봅니다.",
              "Explore reference structures, study records and reaction hypotheses with their sources and conditions."))
        render_degradation_quality(source_package.get("degradation_rule_audit"))
        render_impurity_inventory(impurity_inventory)
        with st.expander(tx("약전별 공개 자료·원문 확인"), icon=":material/menu_book:"):
            render_pharmacopoeial_review(pharmacopoeial_review)
            if snapshot_dosage_form != dosage_form:
                st.info(tx("제형 입력이 마지막 분석과 다릅니다. 자료의 각조 범위를 확인하고 현재 조건으로 다시 분석하세요."))
            st.download_button(tx("약전 공개자료 JSON"), json.dumps(pharmacopoeial_review, ensure_ascii=True, indent=2),
                "toxiguard-pharmacopoeial-review.json", "application/json", key="pharmacopoeial_review_download", icon=":material/download:")
        with st.expander(tx("반응 가설·로컬 기록 상세"), icon=":material/route:"):
            icon_heading(tx("반응 예측·로컬 참조 기록"), "route")
            products = st.session_state.degradants
            origin_filter = localized_selectbox(tx("분해 기록 구분"), ["전체 기록", "반응 규칙 예측", "미검증 로컬 참조"], key="degradation_origin_filter", format_func=option_formatter())
            if origin_filter == "반응 규칙 예측":
                products = [item for item in products if item.get("origin_kind") == "reaction_prediction"]
            elif origin_filter == "미검증 로컬 참조":
                products = [item for item in products if item.get("origin_kind") != "reaction_prediction"]
            if products:
                st.caption(tx("약전 수록·고객 시료의 검출·실제 분해를 확정한 기록이 아닙니다."))
                if "degradant_detail" in st.session_state and st.session_state.degradant_detail not in range(len(products)):
                    del st.session_state["degradant_detail"]
                hypothesis_prefix = t("[반응 가설] ", "[Hypothesis] ")
                reference_prefix = t("[미검증 참조] ", "[Unverified reference] ")
                selection = localized_selectbox(tx("살펴볼 분해·불순물"), range(len(products)), format_func=lambda n:
                    (hypothesis_prefix if products[n].get("origin_kind") == "reaction_prediction" else reference_prefix) +
                    products[n].get("name", products[n].get("pathway", str(n))), key="degradant_detail")
                item = products[selection]
                x, y = st.columns([1, 1.2], gap="medium")
                with x:
                    item_profile = build_structure_profile(item.get("smiles"))
                    product_assessment = item.get("structure_assessment")
                    product_assessment = product_assessment if isinstance(product_assessment, dict) else {}
                    product_rule_audit = audit_rule_atoms(product_assessment)
                    product_bound = bool(item_profile and item_profile["canonical_smiles"] == product_assessment.get("canonical_smiles") == product_rule_audit.get("canonical_smiles")
                                         and item_profile["structure_audit"]["graph_fingerprint"] == product_rule_audit.get("graph_fingerprint"))
                    if product_rule_audit.get("status") == "passed" and not product_bound:
                        product_rule_audit = copy.deepcopy(product_rule_audit)
                        product_rule_audit.update(status="failed", trusted_highlight_atoms=None)
                        product_rule_audit["checks"].append({"check_id": "display_binding", "status": "failed", "detail": "Product display graph is not bound to the stored product assessment."})
                    product_atoms = product_rule_audit.get("trusted_highlight_atoms") if product_rule_audit.get("status") == "passed" and product_bound else None
                    if item_profile:
                        show_molecule(item_profile["mol"], product_atoms or [], width=480, height=260)
                        if product_atoms is None:
                            st.caption(tx("제품별 원자 매핑 점검 미완료 · 강조 보류"))
                    else:
                        st.info(tx("구조 자료 미등록 · 평가 미실행"))
                with y:
                    with st.container(border=True, key="sar-reaction-detail"):
                        st.badge(t("반응 규칙의 생성 가설", "Reaction-rule hypothesis") if item.get("origin_kind") == "reaction_prediction" else option_text("미검증 로컬 참조"), color="gray")
                        st.write(item.get("pathway"))
                        st.caption(item.get("condition"))
                        st.caption(tx("실제 생성·검출·약전 적합성 미확정"))
                        st.write(item.get("structural_explanation"))
                        st.caption(item.get("class"))
                        if item.get("source_url"):
                            st.link_button(tx("출처 보기"), item["source_url"])
                with st.expander(tx("생성물 원문·근거·한계")):
                    st.json(item, expanded=False)
                render_structure_audit(item_profile["structure_audit"] if item_profile else product_assessment.get("structure_audit"),
                                       rule_atom_audit=product_rule_audit, key_prefix=f"product:{selection}")
            else:
                st.caption(tx("이 구분에서 표시할 기록 없음 · 불순물 부재나 약전 미수재를 뜻하지 않습니다."))
            package = st.session_state.evidence_package or {}
            matches = package.get("known_impurity_matches", [])
            if matches:
                with st.expander(tx("로컬 불순물 참조 · 분류 주장 미검증")):
                    st.dataframe(pd.DataFrame(matches), hide_index=True, width="stretch", alt=tx("출처 확인이 필요한 로컬 불순물·분류 주장"))
            with st.expander(tx("기존 로컬 참조 지도 · 원문 확인 필요")):
                st.json(package.get("regulatory_profile", {}), expanded=False)
    with tabs[3]:
        render_result_heading("export", tx("검토 자료와 내보내기"),
            t("근거 패키지, 서술형 초안, 구조 점검 기록을 각각 저장합니다.",
              "Save the evidence package, narrative draft and structure audit separately."))
        package = intake_export_package
        pdf_input_audit = canonical_molecule_from_smiles(st.session_state.get("smiles", ""))[1]
        pdf_binding = {"project_id": project_id,
            "compound_name": st.session_state.get("compound_name_input", st.session_state.get("workbench_compound_name", "")),
            "daily_dose_mg": daily_dose_mg, "input_sha256": pdf_input_audit.get("input_sha256"),
            "graph_fingerprint": pdf_input_audit.get("graph_fingerprint")}
        render_compound_pdf_export(package, expected_assessment=res, compound_name=digest_name,
            project_id=assessment_project_id() or "", expected_binding=pdf_binding,
            is_current=_nora_snapshot_is_current(res), key_prefix="sar-compound-pdf")
        export_assessment = {**res, "source_quality_issues": package.get("source_quality_issues", res.get("source_quality_issues", []))}
        narrative = "\n\n".join((
            generate_regulatory_narrative(export_assessment, st.session_state.get("assessment_compound_name") or "the submitted compound"),
            degradation_quality_narrative(package.get("degradation_rule_audit")),
            pharmacopoeial_review_text(pharmacopoeial_review),
            impurity_inventory_text(impurity_inventory),
            intake_review_text(res, package.get("intake_classification_review")),
        ))
        export_package = {**package, "assessment": copy.deepcopy(res), "narrative": narrative, "structure_review": copy.deepcopy(review),
                          "pharmacopoeial_review": copy.deepcopy(pharmacopoeial_review), "impurity_inventory": copy.deepcopy(impurity_inventory)}
        if package.get("pharmacopoeial_review") != pharmacopoeial_review:
            export_package["stored_pharmacopoeial_review"] = copy.deepcopy(package.get("pharmacopoeial_review"))
        if package.get("impurity_inventory") != impurity_inventory:
            export_package["stored_impurity_inventory"] = copy.deepcopy(package.get("impurity_inventory"))
        if package.get("narrative") != narrative:
            export_package["stored_narrative"] = package.get("narrative")
        st.session_state.evidence_export = copy.deepcopy(export_package)
        st.caption(tx("전문가 검토용 초안 · 제출·규제 승인 미확정"))
        if review["rule_atom_audit"].get("status") != "passed":
            st.info(tx("저장된 선별 기록의 현재 일관성이 확인되지 않았습니다. 원본은 보존하며, 결과를 사용하기 전에 다시 분석해야 합니다."))
        with st.expander(tx("검토 보고서 초안"), icon=":material/draft:"):
            st.text_area(tx("Narrative Preview"), value=narrative, height=280,
                         key="narrative_preview:" + hashlib.sha256(narrative.encode()).hexdigest()[:20])
        x, y, z = st.columns(3, gap="medium")
        with x:
            with st.container(border=True, key="sar-export-package"):
                st.markdown(t("#### 근거 패키지", "#### Evidence package"))
                st.caption(t("출처·평가·구조 점검을 함께 저장", "Sources, assessment and structure review"))
                st.download_button(tx("근거 패키지 JSON"), json.dumps(export_package, ensure_ascii=True, indent=2, default=str), "toxiguard-evidence.json", "application/json", icon=":material/data_object:", width="stretch")
        with y:
            with st.container(border=True, key="sar-export-narrative"):
                st.markdown(t("#### 검토 초안", "#### Review draft"))
                st.caption(t("서술형 검토 초안", "Narrative review draft"))
                st.download_button(tx("검토 초안 TXT"), narrative, "toxiguard-review.txt", "text/plain", icon=":material/download:", width="stretch")
        with z:
            with st.container(border=True, key="sar-export-structure"):
                st.markdown(t("#### 구조 점검 기록", "#### Structure audit"))
                st.caption(t("입력·원자·규칙 연결 점검 기록", "Input, atom and rule linkage audit"))
                st.download_button(tx("구조 점검 묶음 JSON"), json.dumps(review, ensure_ascii=True, indent=2), "toxiguard-structure-review.json", "application/json",
                                   icon=":material/download:", key="structure_review_download", width="stretch")
        with st.expander(tx("추적성·패키지 점검"), icon=":material/account_tree:"):
            st.caption(tx("Software workflow checks only; not scientific validation or regulatory acceptance."))
            st.json(package.get("worker_report", {}), expanded=False)
    with st.expander(tx("방법·한계 · 선별 결과의 해석"), icon=":material/info:"):
        icon_heading(tx("판단 범위와 남은 확인"), "info")
        a, b, c = st.columns(3)
        a.metric(tx("구조 선별"), tx("SMARTS 규칙"), icon=":material/saved_search:")
        model_state = (res.get("statistical_model") or {}).get("run_status", "not_performed")
        model_label = {"not_performed": t("미수행", "Not performed"), "completed": t("실행 기록 있음", "Execution recorded"), "unsupported_input": t("구조 범위 보류", "Input outside scope"), "unavailable": t("준비·실행 불가", "Unavailable"), "failed": t("실행 오류", "Execution failed")}.get(model_state, t("확인 필요", "Needs review"))
        b.metric(t("로컬 QSAR 모델", "Local QSAR model"), model_label, icon=":material/model_training:")
        c.metric(tx("ICH M7 분류"), tx("전문가 검토"), icon=":material/person_search:")
        st.caption(tx("이 화면은 변이원성 관련 일부 구조 규칙을 선별합니다. 간독성·임상 용량 적정성은 평가하지 않습니다."))
        st.write(tx("• 규칙 미일치는 음성 시험 결과나 안전성 확인을 뜻하지 않습니다."))
        st.write(tx("• 동일 규칙 모티프의 공유만으로 불순물 관리·반응성·분류를 확정하지 않습니다."))
        st.write(tx("• 로컬 문헌 기록과 인용은 원문·물질 동일성·적용 범위의 검토가 필요합니다."))
        with st.expander(tx("원래 방법 문구·한계 기록"), icon=":material/description:"):
            st.write(res.get("note", ""))
            for limitation in res.get("limitations", []):
                st.write("• " + limitation)
            st.metric(tx("Statistical model"), model_label)
            st.write(t("로컬 VEGA Ames kNN 모델은 별도 요청 시 실행합니다. 구조 경고의 미일치나 모델 음성 예측은 안전·음성 시험·최종 ICH M7 분류를 확정하지 않습니다.",
                       "The local VEGA Ames kNN model runs on a separate request. A rule no-match or negative model prediction does not establish safety, a negative assay or a final ICH M7 class."))
            st.caption(res.get("qsar_summary", {}).get("applicability_domain", ""))
            st.json(res.get("qsar_summary", {}), expanded=False)
    with st.expander(tx("일반 참고값·단위 환산"), icon=":material/calculate:"):
        render_reference_calculation(res.get("ttc_info", {}), TTC_CALCULATION_VERSION)


install_brand()
install_navigation_styles()
if (st.session_state.get("nora_digest_active_context") is not None
        or st.session_state.get("nora_digest_export") is not None) and not _nora_snapshot_is_current(st.session_state.results):
    invalidate_nora_digest()
if workspace == "Toxicity Evidence Review":
    from ntr_panel import render_ntr_panel
    brand_header(t("근거의 빈틈을 찾다.", "Find the evidence gaps."), t("출처, 관찰, 예측을 구분하고 검토할 차이를 좁힙니다.", "Separate sources, observations and predictions to focus the review."), compact=True)
    render_scene_banner("evidence", compact=True)
    name = st.text_input(tx("Compound name / project label"), value=st.session_state.get("assessment_compound_name", ""), key="ntr_compound_name")
    context_package = st.session_state.evidence_package or {}
    if context_package and name != st.session_state.get("assessment_compound_name", ""):
        st.warning(tx("Compound label differs from the last structural assessment. Structural context is excluded."))
        context_package = {}
    if context_package and assessment_project_id() != project_id:
        st.warning(tx("Project differs from the structural assessment snapshot. Structural context is excluded."))
        context_package = {}
    if context_package and not _dose_matches_snapshot(context_package.get("assessment")):
        st.warning(tx("입력 용량이 구조 분석 스냅샷과 다릅니다. 구조 맥락을 제외했습니다."))
        context_package = {}
    if context_package and not _structure_matches_snapshot(context_package.get("assessment")):
        st.warning(tx("입력 구조가 마지막 분석과 다릅니다. 구조 맥락을 제외했습니다."))
        context_package = {}
    if context_package and audit_rule_atoms(context_package.get("assessment")).get("status") != "passed":
        st.warning(tx("구조·원자 기록 일관성을 확인하지 못해 구조 맥락을 제외했습니다."))
        context_package = {}
    render_ntr_panel(project_id, name, context_package)
    st.stop()

def render_compound_name():
    if "compound_name_input" not in st.session_state:
        st.session_state.compound_name_input = st.session_state.get("workbench_compound_name", "")
    name = st.text_input(tx("Compound Name"),
                         placeholder=tx("화합물 또는 프로젝트의 이름"), key="compound_name_input",
                         help=tx("사용자 표시 이름입니다. 입력한 SMILES와의 물질 동일성을 자동 확인하지 않습니다."))
    st.session_state.workbench_compound_name = name
    st.session_state.be_current_compound_name = name
    return name


def render_structure_inputs(name):
    search_tab, manual_tab, ndsri_tab = localized_tabs([tx("구조 검색"), tx("SMILES 직접 입력"), t("NDSRI 자료집", "NDSRI catalogue")], key="structure_input")
    with search_tab:
        candidate = render_structure_search(name, project_id=project_id)
        if candidate:
            selected_name = candidate.get("name") or candidate.get("query") or "선택한 구조"
            st.session_state.pending_structure = candidate["smiles"]
            st.session_state.pending_compound_name = selected_name
            run_assessment(selected_name, candidate["smiles"], source_candidate=candidate)
            st.rerun()
    with manual_tab:
        input_smiles = st.text_area(tx("SMILES String"), key="smiles", height=92,
            placeholder=tx("이름이나 추가 주석 없이 표준 SMILES를 입력하세요."),
            help=tx("원본의 원소·전하·동위원소·입체 정보는 유지합니다. 이름·CX 주석·미정 원소를 포함한 입력은 현재 지원하지 않습니다."))
        st.session_state.workbench_smiles = input_smiles
        current_structure = canonical_molecule_from_smiles(input_smiles)[1]
        if not _origin_matches(st.session_state.get("structure_input_origin"), name, current_structure):
            st.session_state.identity = {}
            st.session_state.structure_input_origin = None
        if st.button(tx("구조 신호 분석"), type="primary", width="stretch", icon=":material/saved_search:", key="sar_run_assessment"):
            if input_smiles:
                with st.spinner(tx("입력 구조와 규칙 원자 기록을 점검하는 중...")):
                    run_assessment(name, input_smiles)
                st.rerun()
            else:
                st.warning(tx("SMILES 문자열을 입력하세요."))
    with ndsri_tab:
        comparison_parent = st.session_state.get("results")
        comparison_package = st.session_state.get("evidence_package") if comparison_parent and _nora_snapshot_is_current(comparison_parent) else None
        record = render_ndsri_catalogue(name, current_package=comparison_package, key_prefix="ndsri")
        if record is not None:
            candidate = candidate_from_catalogue_record(record)
            if candidate is None:
                st.warning(t("자료집 버전이나 구조 연결이 달라 선택을 보류했습니다. 현재 자료에서 다시 선택하세요.", "Selection was withheld because the catalogue or structure linkage changed. Select again from the current references."))
            else:
                selected_name = candidate["name"]
                st.session_state.pending_structure = candidate["smiles"]
                st.session_state.pending_compound_name = selected_name
                run_assessment(selected_name, candidate["smiles"], source_candidate=candidate)
                reference = candidate["catalogue_reference"]
                updated = attach_package_intake_review(st.session_state.evidence_package, {"jurisdiction": reference["jurisdiction"]}, compound_name=selected_name)
                updated["ndsri_catalogue_selection"] = {"record_id": reference["id"], "catalogue_fingerprint": candidate["provenance"]["catalogue_fingerprint"],
                    "jurisdiction": reference["jurisdiction"], "source_url": reference["source_url"],
                    "scope": "Explicit official-reference selection; no occurrence, material identity or adopted intake established."}
                st.session_state.evidence_package = updated
                st.session_state.results = updated["assessment"]
                st.session_state["_i18n_tab_index:sar_methods"] = 2
                st.session_state["_ndsri_comparison_open"] = True
                st.rerun()


has_screening = bool(st.session_state.results and st.session_state.results.get("status") != "error")
brand_header(compact=True)
render_analysis_scope()
if legacy_screening_reset:
    st.info(tx("계산·출처·표시 기준이 갱신되어 이전 구조 결과를 현재 화면에서 제외했습니다. 다시 분석해 주세요."))
with st.container(key="analysis-navigation"):
    analysis_view = localized_segmented_control(tx("분석 보기"), ["구조 신호", "불순물 검색", "부형제 검토", "용출 비교", "프로젝트 요약"], format_func=option_formatter(),
                                         default="구조 신호", key="analysis_view") or "구조 신호"
render_scene_banner({"구조 신호": "structure", "불순물 검색": "impurity", "부형제 검토": "excipient",
                     "용출 비교": "dissolution", "프로젝트 요약": "project"}[analysis_view], compact=True)

if analysis_view == "부형제 검토":
    render_excipient_review(project_id=project_id, show_intro=False)
    st.stop()

if analysis_view == "불순물 검색":
    render_impurity_search(project_id=project_id, show_intro=False)
    st.stop()

if analysis_view != "구조 신호":
    input_name = render_compound_name()
    if analysis_view == "용출 비교":
        render_bioequivalence_module()
        st.stop()
    ntr = st.session_state.get("ntr_project_review")
    if not ntr or ntr.get("scope", {}).get("project_id") != project_id or ntr.get("scope", {}).get("compound_name") != input_name:
        ntr = None
    results = st.session_state.results
    if assessment_project_id() != project_id or st.session_state.get("assessment_compound_name", "") != input_name:
        results = None
    if results and (not _dose_matches_snapshot(results) or not _structure_matches_snapshot(results)
                    or audit_rule_atoms(results).get("status") != "passed"):
        results = None
    scoped_products = st.session_state.degradants if results else []
    render_result_guide("project")
    render_summary(results, scoped_products, current_be_result(), ntr, project_id)
    with st.expander(tx("분석 흐름·참고 자료")):
        st.dataframe(pd.DataFrame(build_submission_workflow(results, scoped_products, current_be_result())),
                     hide_index=True, width="stretch", alt=tx("현재 범위에 연결된 분석 워크플로와 남은 검토 상태"))
        st.dataframe(pd.DataFrame(FDA_GUIDANCE_MAP), hide_index=True, width="stretch",
                     alt=tx("방법 검토를 위한 참고 맥락; 승인 또는 적합성 판정이 아님"))
    st.stop()

if has_screening:
    with st.expander(tx("구조 입력·다시 분석"), expanded=False, icon=":material/edit:"):
        input_name = render_compound_name()
        render_structure_inputs(input_name)
    res = st.session_state.results
    snapshot_bar(assessment_project_id(), st.session_state.get("assessment_compound_name", ""),
                 (res.get("ttc_info") or {}).get("daily_dose_mg"))
    render_sar_results(res)
else:
    input_name = render_compound_name()
    left, right = st.columns([1.15, 1])
    with left:
        with st.container(border=True):
            icon_heading(tx("구조에서 시작"), "molecule")
            render_structure_inputs(input_name)
    with right:
        if st.session_state.results:
            res = st.session_state.results
            st.error(res.get("message", "Invalid SMILES"))
            _, failed_review, _ = _structure_review(res)
            st.session_state.structure_review_export = copy.deepcopy(failed_review)
            render_structure_audit(failed_review["structure_audit"], rule_atom_audit=failed_review["rule_atom_audit"], key_prefix="input-error")
        else:
            empty_signal()
            st.caption(tx("입력·변환 점검과 독성 판단은 구분합니다."))

if not has_screening and st.session_state.get("_ndsri_comparison_open"):
    st.html('<span id="ndsri-comparison-board"></span>')
    render_ndsri_comparison(key_prefix="sar-ndsri-comparison")

st.caption(t("TOxiScope · {project} · 출처와 검토 상태를 보존하는 분석 워크벤치",
             "TOxiScope · {project} · an evidence workbench preserving sources and review status", project=project_id))
