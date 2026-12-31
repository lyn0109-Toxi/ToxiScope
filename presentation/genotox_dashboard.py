"""Bound snapshot graphics; rule counts and model output are not a verdict."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping
from copy import deepcopy
from html import escape
import math
from numbers import Real
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from core.structure import audit_rule_atoms, canonical_molecule_from_smiles
from .i18n import language, selectbox, t
from .molecule import render_molecule_svg
from .motion import motion_enabled
from .screening_data import executed_rule_coverage
from .visual_assets import _cached_asset_uri, _file_version, _MAX_ASSET_BYTES

SCHEMA = "genotoxicity-dashboard.v1"
ASSET_PATH = Path(__file__).resolve().parents[1] / "assets" / "genotox-methods-guide-v1.png"
_LEGACY_LABELS = {
    "Aromatic Amine": ("방향족 아민", "Aromatic amine"),
    "Fused-Ring Aromatic Amine": ("융합고리 방향족 아민", "Fused-ring aromatic amine"),
    "Nitro Group": ("니트로기", "Nitro group"),
    "Epoxide / Aziridine": ("에폭사이드 · 아지리딘", "Epoxide / aziridine"),
    "Alkyl Halide / Acyl Halide": ("알킬 · 아실 할라이드", "Alkyl / acyl halide"),
}


def _text(value):
    return value if isinstance(value, str) else ""


def _localized(value, locale, fallback=""):
    if isinstance(value, Mapping):
        return _text(value.get(locale)) or _text(value.get("en")) or fallback
    return _text(value) or fallback


def _urls(value):
    return [v for v in value if isinstance(v, str) and v.startswith("https://")] if isinstance(value, list) else []


def _bound(record, structure):
    binding = record.get("input_binding")
    return bool(isinstance(binding, Mapping) and structure.get("status") == "passed" and all(
        isinstance(structure.get(k), str) and structure[k] and binding.get(k) == structure[k]
        for k in ("canonical_smiles", "graph_fingerprint")))


def _label(row, locale):
    name = _text(row.get("rule_name"))
    return _localized(row.get("label"), locale) or (
        _LEGACY_LABELS[name][locale == "en"] if name in _LEGACY_LABELS else
        ("규칙 원문: " if locale == "ko" else "Recorded rule: ") + name)


def _revalidated_model(assessment):
    """Replay the supported saved packet without running a model or changing input."""
    value = assessment.get("statistical_model")
    if not isinstance(value, Mapping) or not value:
        return {}
    from core.qsar_vega import SCHEMA as VEGA_SCHEMA

    if value.get("schema") != VEGA_SCHEMA:
        return {"run_status": "unsupported_input",
                "message": "The saved model schema is unsupported; its prediction is withheld."}
    try:
        from core.qsar import attach_statistical_result

        # Summary fields alone cannot establish the packet's endpoint, graph,
        # applicability or version binding. The adapter replays its raw output.
        return attach_statistical_result(deepcopy(dict(assessment)), deepcopy(dict(value)))["statistical_model"]
    except Exception:
        return {"run_status": "failed",
                "message": "The saved model packet could not be revalidated; its prediction is withheld."}


def _model_view(value, structure, locale):
    model = value if isinstance(value, Mapping) else {}
    state = _text(model.get("run_status")) or "not_performed"
    provenance = model.get("provenance")
    bound = _bound(model, structure)
    complete = bool(state == "completed" and bound and _text(model.get("model_version"))
                    and _text(model.get("endpoint")) and isinstance(provenance, Mapping) and provenance)
    if model.get("schema")=="vega-ames-qsar.v1" and model.get("graph_processing_verification") is not True:
        complete=False
    prediction = model.get("prediction")
    prediction = _text(prediction.get("label")) if isinstance(prediction, Mapping) else _text(prediction)
    names = {"positive": ("모델 보고 예측 · 양성", "Model-reported prediction · positive"),
             "negative": ("모델 보고 예측 · 음성", "Model-reported prediction · negative"),
             "equivocal": ("모델 보고 예측 · 불명확", "Model-reported prediction · equivocal"),
             "inconclusive": ("모델 보고 예측 · 결론 불가", "Model-reported prediction · inconclusive"),
             "indeterminate": ("모델 보고 예측 · 미확정", "Model-reported prediction · indeterminate")}
    names["undetermined"]=names["indeterminate"]
    interpreted = complete and prediction.casefold() in {"positive", "negative", "equivocal"}
    if interpreted:
        display = names[prediction.casefold()][locale == "en"]
    elif complete:
        display = "보고값 해석 보류" if locale == "ko" else "Reported value not interpreted"
    elif state == "completed":
        display = "입력·모델 연결 확인 필요" if locale == "ko" else "Input/model linkage needs review"
    elif state in {"failed", "error"}:
        display = "모델 실행 오류" if locale == "ko" else "Model execution failed"
    elif state=="unsupported_input":
        display = "모델 지원범위 밖 · 미수행" if locale=="ko" else "Unsupported input · not performed"
    elif state=="unavailable":
        display = "모델 실행 환경 미확인" if locale=="ko" else "Model runtime unavailable"
    else:
        display = "모델 분석 미수행" if locale == "ko" else "Model analysis not performed"
    applicability = model.get("applicability")
    applicability = applicability if isinstance(applicability, Mapping) else {}
    domain_supported=applicability.get("status")=="in_domain"
    if model.get("schema")=="vega-ames-qsar.v1":
        raw_adi=applicability.get("adi")
        domain_supported=bool(domain_supported and isinstance(raw_adi,Real) and not isinstance(raw_adi,bool)
                              and math.isfinite(float(raw_adi)) and .9<=raw_adi<=1)
    if complete and not domain_supported:
        interpreted=False
        display="적용범위 지원 미확인 · 예측 해석 보류" if locale=="ko" else "Domain support unconfirmed · prediction interpretation withheld"
    adi=applicability.get("adi")
    adi=float(adi) if complete and isinstance(adi,Real) and not isinstance(adi,bool) and math.isfinite(float(adi)) and 0<=adi<=1 else None
    neighbors=model.get("neighbors")
    neighbors=neighbors if isinstance(neighbors,Mapping) else {}
    count=neighbors.get("count")
    count=count if complete and type(count) is int and count>=0 else None
    return {"run_status": state, "display_status": display, "binding_status": "bound" if bound else "unconfirmed",
            "engine_graph_verified":model.get("graph_processing_verification") is True,
            "prediction_displayed": bool(interpreted), "prediction_raw": prediction if complete else None,
            "model_name": _text(model.get("model_name")) or _text(model.get("model_id")),
            "model_version": _text(model.get("model_version")), "endpoint": _text(model.get("endpoint")),
            "method_kind": _text(model.get("method_kind")),
            "applicability_status": _text(applicability.get("status")) or "not_established",
            "applicability_adi":adi,"neighbor_count":count,
            "applicability_validated": applicability.get("validated") is True,
            "reported_prediction":_text(model.get("reported_prediction")) if complete else None,
            "message":_text(model.get("message")),
            "limitations": deepcopy(model.get("limitations")) if isinstance(model.get("limitations"), list) else [],
            "source_urls": _urls(provenance.get("source_urls")) if isinstance(provenance, Mapping) else [],
            "score_interpretation": "No numeric probability or confidence conversion is made by this view."}


def _nitroso_view(value, structure):
    if not isinstance(value, Mapping) or not _bound(value, structure):
        return None
    if value.get("automated_cpca_performed") is not False or value.get("acceptable_intake") is not None:
        return None
    molecule, _ = canonical_molecule_from_smiles(structure.get("canonical_smiles"))
    if molecule is None:
        return None
    sites, precursors = value.get("n_nitroso_sites"), value.get("precursor_sites")
    if not isinstance(sites, list) or not isinstance(precursors, list):
        return None
    status=value.get("status")
    if status not in {"not_performed","n_nitroso_identified","other_cohort_context_identified","precursor_context_only","no_implemented_site"}:
        return None
    if (status=="n_nitroso_identified" and not sites) or (status=="precursor_context_only" and (sites or not precursors)) or (status in {"not_performed","no_implemented_site"} and (sites or precursors)):
        return None
    if status=="other_cohort_context_identified" and (sites or not isinstance(value.get("alkyl_azoxy_sites"),list) or not value["alkyl_azoxy_sites"]):
        return None
    try:
        for site in sites:
            for key, element in (("nitroso_n_index",7),("amine_n_index",7),("oxygen_index",8)):
                index = site[key]
                if type(index) is not int or not 0 <= index < molecule.GetNumAtoms() or molecule.GetAtomWithIdx(index).GetAtomicNum() != element:
                    return None
            if molecule.GetBondBetweenAtoms(site["nitroso_n_index"],site["amine_n_index"]) is None or molecule.GetBondBetweenAtoms(site["nitroso_n_index"],site["oxygen_index"]) is None:
                return None
            if not isinstance(site.get("alpha_carbons"),list):
                return None
            expected=sorted(a.GetIdx() for a in molecule.GetAtomWithIdx(site["amine_n_index"]).GetNeighbors() if a.GetAtomicNum()==6)
            if sorted(a.get("atom_index") for a in site["alpha_carbons"]) != expected:
                return None
            counts = []
            for carbon in site["alpha_carbons"]:
                index, count = carbon["atom_index"], carbon["hydrogen_count"]
                if type(index) is not int or not 0 <= index < molecule.GetNumAtoms() or type(count) is not int or count < 0:
                    return None
                atom = molecule.GetAtomWithIdx(index)
                if atom.GetAtomicNum() != 6 or molecule.GetBondBetweenAtoms(index,site["amine_n_index"]) is None or atom.GetTotalNumHs(includeNeighbors=True) != count:
                    return None
                counts.append(count)
            if sorted(counts) != site.get("alpha_hydrogen_counts"):
                return None
        for row in precursors:
            if not isinstance(row,Mapping) or row.get("context_kind") not in {"secondary_amine","tertiary_amine","nitrite"} or not isinstance(row.get("matched_atoms"),list):
                return None
            if any(type(i) is not int or not 0 <= i < molecule.GetNumAtoms() for i in row["matched_atoms"]):
                return None
    except (KeyError,TypeError,ValueError,AttributeError):
        return None
    return deepcopy(value)


def build_genotox_dashboard(assessment, locale="ko"):
    """Detach visual data from a stored result, never from the live catalogue."""
    locale = "en" if locale == "en" else "ko"
    assessment = assessment if isinstance(assessment, Mapping) else {}
    inventory = assessment.get("screening_inventory")
    inventory = inventory if isinstance(inventory, Mapping) else {}
    structure = assessment.get("structure_audit")
    structure = structure if isinstance(structure, Mapping) else {}
    coverage, audit = executed_rule_coverage(assessment), audit_rule_atoms(assessment)
    usable = not coverage.empty and audit.get("status") in {"passed", "partial"}
    checked = {r["rule_id"]: r for r in audit.get("rules", [])}
    sources = {r.get("rule_id"): r for r in inventory.get("rules", []) if isinstance(r, Mapping)} if isinstance(inventory.get("rules"), list) else {}
    rows, categories = [], OrderedDict()
    for source in coverage.to_dict("records") if usable else []:
        raw = sources.get(source["rule_id"], {})
        if raw.get("review_type") == "nitrosation_precursor_context":
            continue
        count = int(source["일치 수"]) if source["실행 상태"] == "completed" and checked.get(source["rule_id"], {}).get("status") == "passed" else None
        category_id = _text(raw.get("category_id")) or "not_recorded"
        category = _localized(raw.get("category_label"), locale, "분류 미기록" if locale == "ko" else "Category not recorded")
        row = {"rule_id": source["rule_id"], "rule_name": source["규칙"], "label": _label(raw, locale),
               "category_id": category_id, "category_label": category, "execution_status": source["실행 상태"],
               "match_count": count, "matched_atoms": deepcopy(source["matched_atoms"]) if count is not None else None,
               "scope": _localized(raw.get("scope"), locale), "limitations": _localized(raw.get("limitations"), locale),
               "exclusions": _localized(raw.get("exclusions"), locale), "source_urls": _urls(raw.get("source_urls")),
               "requires_compound_specific_intake_review": raw.get("requires_compound_specific_intake_review") is True}
        rows.append(row)
        group = categories.setdefault((category_id, category), {"category_id": category_id, "category_label": category,
            "total_rules": 0, "matched_rules": 0, "unmatched_rules": 0, "withheld_rules": 0, "recorded_matches": 0})
        group["total_rules"] += 1
        if count is None:
            group["withheld_rules"] += 1
        else:
            group["matched_rules" if count else "unmatched_rules"] += 1
            group["recorded_matches"] += count
    matches = [r for r in rows if r["match_count"] is not None and r["match_count"] > 0]
    quality = assessment.get("source_quality_issues")
    nitroso = _nitroso_view(assessment.get("nitrosamine_review"),structure)
    model = _model_view(_revalidated_model(assessment),structure,locale)
    relation = "no_overall_conclusion"
    if usable and model["prediction_displayed"] and model["prediction_raw"].casefold()=="negative" and matches:
        relation="rule_match_with_model_negative"
    return {"schema": SCHEMA, "locale": locale, "availability": "available" if usable else "unavailable",
            "audit_status": audit.get("status"), "execution_status": inventory.get("execution_status") if usable else "not_performed",
            "canonical_smiles": audit.get("canonical_smiles") if usable else None,
            "graph_fingerprint": audit.get("graph_fingerprint") if usable else None,
            "ruleset_version": _text(inventory.get("ruleset_version")), "ruleset_fingerprint": _text(inventory.get("ruleset_fingerprint")),
            "total_rules": len(rows) if usable else None, "completed_rules": sum(r["match_count"] is not None for r in rows) if usable else None,
            "matched_rules": len(matches) if usable else None, "recorded_matches": sum(r["match_count"] for r in matches) if usable else None,
            "rows": rows, "matched_rows": deepcopy(matches), "categories": list(categories.values()),
            "intake_review_required": any(r["requires_compound_specific_intake_review"] for r in matches),
            "excluded_reference_records": len([r for r in quality if isinstance(r, Mapping)]) if isinstance(quality, list) else None,
            "statistical_model": model, "nitrosamine_review": nitroso, "method_relation":relation,
            "count_scope": "Executed/matching rule counts with possible motif overlap; not studies, toxicity severity or probabilities.",
            "overall_genotoxicity_conclusion": None, "ich_m7_class_assigned": False}


def dashboard_asset_uri():
    try:
        candidate = ASSET_PATH.resolve(strict=True)
        if not candidate.is_relative_to((Path(__file__).resolve().parents[1] / "assets").resolve(strict=True)) or not candidate.is_file():
            return None
        info = candidate.stat()
        if not 45 <= info.st_size <= _MAX_ASSET_BYTES:
            return None
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    return _cached_asset_uri(str(candidate), _file_version(info))


_STYLE = """<style>
.tg-genotox{font-family:inherit;color:#173e4e;line-height:1.7;margin:18px 0 14px}
.tg-genotox-head{display:flex;align-items:center;justify-content:space-between;gap:22px;padding:23px 25px;border:1px solid #cbdfe6;border-radius:18px;background:linear-gradient(120deg,#f1f8fb,#fff)}
.tg-genotox-head h3{font-size:23px;line-height:1.4;margin:0 0 6px;padding:0;color:#163f51;letter-spacing:-.02em}
.tg-genotox-head p{font-size:15px;color:#365c6b;margin:0;max-width:690px}
.tg-genotox-art{width:clamp(180px,25vw,310px);flex:0 0 27%;max-width:310px;pointer-events:none}.tg-genotox-art img{width:100%;height:auto;object-fit:contain;display:block}
.tg-genotox-methods{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:16px}
.tg-genotox-method{position:relative;min-width:0;padding:20px 21px;border:1px solid #ccdce4;border-radius:16px;background:#fff;overflow:hidden}
.tg-genotox-method h4{font-size:17px;line-height:1.5;margin:0 0 12px;padding:0;color:#244d5d}
.tg-genotox-method strong{display:block;font-size:20px;line-height:1.5;font-weight:700;margin-bottom:9px;color:#234b5b;overflow-wrap:anywhere}
.tg-genotox-method p{font-size:15px;color:#42616f;line-height:1.7;margin:0;overflow-wrap:anywhere}
.tg-genotox-method::after{content:"";position:absolute;inset:0;border:2px solid #3b939e;border-radius:inherit;opacity:0;pointer-events:none}
.tg-genotox[data-motion-enabled="true"] .tg-genotox-method::after{animation:tg-genotox-orient 1.15s ease-out 1 both}
.tg-genotox[data-motion-enabled="true"] .tg-genotox-method[data-stage="2"]::after{animation-delay:1.15s}.tg-genotox[data-motion-enabled="true"] .tg-genotox-method[data-stage="3"]::after{animation-delay:2.3s}
@keyframes tg-genotox-orient{0%,100%{opacity:0}35%,60%{opacity:.7}}
.tg-genotox[data-motion-enabled="false"] .tg-genotox-method::after{animation:none!important;opacity:0!important}
.tg-genotox-molecule{min-height:240px;max-height:340px;border:1px solid #d4e2e8;background:#fff;border-radius:16px;padding:10px;overflow:hidden}.tg-genotox-molecule svg{width:100%;height:280px;display:block}
.tg-genotox-location{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 7px}.tg-genotox-atom{display:inline-flex;min-width:30px;height:30px;align-items:center;justify-content:center;border:1px solid #9bbcc9;border-radius:9px;background:#edf5f8;color:#254d5e;font-size:14px;font-weight:650}
.tg-genotox-qualification{font-size:14px;color:#4c6571;line-height:1.7;margin-top:13px}
@media(prefers-reduced-motion:reduce){.tg-genotox .tg-genotox-method::after{animation:none!important;opacity:0!important}}
@media(max-width:800px){.tg-genotox-methods{grid-template-columns:minmax(0,1fr)}.tg-genotox-method{padding:18px 19px}.tg-genotox-head{padding:20px}.tg-genotox-head h3{font-size:21px}.tg-genotox-art{flex:0 0 25%;min-width:130px}}
@media(max-width:560px){.tg-genotox-head{align-items:flex-start;gap:12px}.tg-genotox-art{display:none}.tg-genotox-head h3{font-size:20px}}
</style>"""


def dashboard_overview_html(view, *, enabled=True, asset_uri=None):
    l = lambda ko, en: en if view.get("locale") == "en" else ko
    rules = l(f"실행 {view['completed_rules']}/{view['total_rules']}개 · 일치 {view['matched_rules']}개", f"Executed {view['completed_rules']}/{view['total_rules']} · matched {view['matched_rules']}") if view.get("availability") == "available" else l("실행 기록 확인 필요", "Execution record needs review")
    model = view.get("statistical_model") or {}
    cards = [("rules", l("구조 경고 · 규칙 선별", "Structural alerts · rule screen"), rules,
              l("어떤 패턴이 어디에 일치했는지 확인합니다. 미일치는 음성 시험 결과가 아닙니다.", "Check which patterns matched and where. No match is not a negative assay result.")),
             ("model", l("QSAR 모델 · 별도 출력", "QSAR model · separate output"), _text(model.get("display_status")),
              l("모델·종말점·입력·적용범위를 확인합니다. 규칙 기반·통계·혼합 모델의 독립성은 별도 검토가 필요합니다.", "Review model, endpoint, input and applicability. Independence of rule, statistical and hybrid methods requires separate assessment.")),
             ("evidence", l("시험 근거 · 전문가 검토", "Study evidence · expert review"), l("시험·출처 확인 필요", "Study/source review needed"),
              l("실험 조건과 출처에서 판단합니다. 서로 다른 방법의 결과를 단순 합산해 최종 유전독성으로 확정하지 않습니다.", "Interpret conditions and sources. Different method outputs are not added into an overall genotoxicity verdict."))]
    content = ''.join('<article class="tg-genotox-method" data-stage="'+str(i)+'" data-method="'+kind+'"><h4>'+escape(title)+'</h4><strong>'+escape(state)+'</strong><p>'+escape(detail)+'</p></article>' for i,(kind,title,state,detail) in enumerate(cards,1))
    image = '<div class="tg-genotox-art" aria-hidden="true" data-decorative="true"><img src="'+escape(asset_uri,quote=True)+'" alt="" aria-hidden="true" draggable="false"></div>' if isinstance(asset_uri,str) and asset_uri.startswith('data:image/png;base64,') else ""
    return _STYLE+'<section class="tg-genotox" data-motion-enabled="'+('true' if enabled is True else 'false')+'" aria-label="'+escape(l("유전독성 검토 방법 지도","Genotoxicity review method map"),quote=True)+'"><div class="tg-genotox-head"><div><h3>'+escape(l("유전독성 검토 · 방법과 구조 경고","Genotoxicity review · methods and structural alerts"))+'</h3><p>'+escape(l("규칙 선별, 모델과 시험 근거를 나란히 읽습니다. 각각의 범위와 남은 공백은 별도로 유지합니다.","Read the rule screen, model and study evidence side by side. Each retains its own scope and remaining gaps."))+'</p></div>'+image+'</div><div class="tg-genotox-methods">'+content+'</div><p class="tg-genotox-qualification">'+escape(l("미수행·오류·적용범위 밖은 음성 결과가 아닙니다. 경고 수와 막대 길이는 위험·독성 강도·확률을 뜻하지 않습니다.","Not performed, errors and out-of-domain findings are not negative results. Alert counts and bar lengths do not indicate risk, toxicity severity or probability."))+'</p></section>'


def category_chart(view):
    l = lambda ko, en: en if view.get("locale") == "en" else ko
    states = [("matched_rules",l("패턴 일치","Pattern matched")),("unmatched_rules",l("패턴 미일치","No pattern match")),("withheld_rules",l("미완료·보류","Incomplete / withheld"))]
    rows = [{"category":g["category_label"],"category_id":g["category_id"],"state":label,"count":g[k],"total":g["total_rules"]} for g in view.get("categories",[]) for k,label in states if type(g.get(k)) is int and g[k]>0]
    if not rows:
        return None
    return (alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("count:Q",stack="zero",title=l("규칙 수","Number of rules"),axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("category:N",title=None,sort=list(dict.fromkeys(r["category"] for r in rows)),axis=alt.Axis(labelLimit=250)),
        color=alt.Color("state:N",title=None,scale=alt.Scale(domain=[v for _,v in states],range=["#397f9c","#d9e5eb","#c69a58"])),
        tooltip=[alt.Tooltip("category:N",title=l("기록된 범주","Recorded category")),alt.Tooltip("state:N",title=l("실행 결과","Execution result")),alt.Tooltip("count:Q",title=l("규칙 수","Rule count"),format="d")]
    ).properties(height=max(150,len(view.get("categories",[]))*37)).configure_view(stroke=None).configure_axis(labelColor="#254c5e",titleColor="#254c5e",labelFontSize=14,titleFontSize=14).configure_legend(labelFontSize=14,labelColor="#254c5e",orient="bottom"))


def _render_nitroso(view):
    review = view.get("nitrosamine_review")
    if review is None:
        return
    with st.container(border=True):
        st.markdown(t("#### 니트로소·고역가 문맥 · 구조 특징", "#### Nitroso / high-potency context · structural features"))
        sites, precursors = review["n_nitroso_sites"],review["precursor_sites"]
        if review["status"]=="not_performed":
            st.info(t("N-니트로소 구조 검토가 수행되지 않았습니다. 음성 결과로 해석하지 않습니다.","N-nitroso structure review was not performed. This is not a negative finding."))
        elif sites:
            st.warning(t("N-니트로소 결합 {count}곳이 기록됐습니다. 일반 TTC로 관리 가능 여부나 물질별 허용섭취량을 결정하지 않습니다.",
                         "{count} N-nitroso bond site(s) were recorded. A generic TTC does not establish control or a compound-specific acceptable intake.",count=len(sites)))
            context_names = {"nitrosamine_like":t("니트로사민형 문맥","Nitrosamine-like context"),"nitrosamide_like":t("니트로사마이드형 문맥","Nitrosamide-like context"),"other_n_nitroso":t("기타 N-니트로소 문맥","Other N-nitroso context")}
            for number,site in enumerate(sites,1):
                st.write(t("**부위 {number} · {kind}**", "**Site {number} · {kind}**",number=number,kind=context_names.get(site.get("context"),t("문맥 미확정","Context undetermined"))))
                carbons=site["alpha_carbons"]
                if carbons:
                    for column,carbon in zip(st.columns(len(carbons)),carbons):
                        with column:
                            st.metric(t("인접 α-탄소 #{index}의 H 수", "H count on adjacent alpha-carbon #{index}",index=carbon["atom_index"]),carbon["hydrogen_count"],border=True)
                else:
                    st.caption(t("기록된 인접 α-탄소가 없습니다. 이 정보만으로 비반응성이나 음성을 판단하지 않습니다.","No adjacent alpha-carbon was recorded. This does not establish non-reactivity or a negative finding."))
            st.caption(t("H 수는 동일 입력 그래프에서 재확인한 구조 기술값입니다. 자동 CPCA 분류·효력 점수·허용섭취량 계산은 수행하지 않습니다.",
                         "H counts are structural descriptors rechecked on the same input graph. Automated CPCA classification, potency scores and acceptable-intake calculation are not performed."))
        elif review["status"]=="other_cohort_context_identified":
            st.warning(t("알킬 아족시 고역가 문맥이 기록됐습니다. 일반 TTC를 물질별 허용섭취량으로 사용하지 않습니다.","An alkyl-azoxy high-potency context was recorded. A generic TTC is not used as a substance-specific acceptable intake."))
        elif precursors:
            st.info(t("니트로소화 전구체 문맥 {count}곳 · 니트로사민 검출 또는 유전독성 양성 결과가 아닙니다. 생성 여부는 반응물·환경·공정과 시험 자료에서 검토해야 합니다.",
                      "{count} nitrosation-precursor context site(s) · not nitrosamine detection or a positive genotoxicity result. Formation requires review of reactants, environment, process and experimental evidence.",count=len(precursors)))
        else:
            st.caption(t("구현한 부위가 일치하지 않습니다. 전체 N-니트로소 구조·전구체의 부재나 음성 결과를 뜻하지 않습니다.",
                         "No implemented site matched. This does not establish absence of all N-nitroso structures/precursors or a negative result."))


def _render_model_scope(model):
    st.markdown(t("#### QSAR 모델의 범위","#### QSAR-model scope"))
    with st.container(border=True):
        st.write(model["display_status"])
        for title,value in ((t("종말점(원문)","Endpoint (recorded)"),model["endpoint"]),(t("모델·버전(원문)","Model/version (recorded)"),model["model_name"]+" "+model["model_version"]),(t("방법 유형(원문)","Method kind (recorded)"),model["method_kind"])):
            if value.strip():
                st.caption(title+": "+value)
        st.caption(t("요청 입력 연결: 확인됨","Requested-input linkage: confirmed") if model["binding_status"]=="bound" else t("요청 입력 연결: 미확인","Requested-input linkage: unconfirmed"))
        st.caption(t("엔진 반환 구조 일치: 확인됨","Engine-returned graph preservation: confirmed") if model["engine_graph_verified"] else t("엔진 반환 구조 일치: 미확인","Engine-returned graph preservation: unconfirmed"))
        st.caption(t("적용영역 검증 근거: 모델 보고 자료 별도 확인 필요","Applicability-domain validation: review model supporting material separately") if model["applicability_validated"] else t("본 앱의 독립 적용영역 검증: 미확립","Independent applicability-domain validation by this app: not established"))
        if model["applicability_status"]!="not_established":
            st.caption(t("적용범위 기록(원문): {value}","Applicability record: {value}",value=model["applicability_status"]))
        if model["applicability_adi"] is not None:
            st.metric(t("모델 보고 ADI · 0–1 지수","Model-reported ADI · 0–1 index"),f"{model['applicability_adi']:.3f}",border=True)
            st.caption(t("ADI는 개발자가 보고한 적용범위 지원 지수입니다. 독성 발생 확률이나 안전성 백분율이 아닙니다.","ADI is the developer-reported applicability-support index, not a toxicity probability or safety percentage."))
        if model["neighbor_count"] is not None:
            st.caption(t("모델에 사용된 이웃 수: {count} · 독립적으로 검토한 시험 수가 아닙니다.","Model neighbors used: {count} · not a count of independently reviewed studies.",count=model["neighbor_count"]))
        st.caption(t("수치 점수를 독성 확률이나 안전성으로 변환하지 않습니다. 모델 예측은 실제 시험 관찰과 구분합니다.","Scores are not converted into toxicity probabilities or safety conclusions. Model predictions remain separate from experimental observations."))
        with st.expander(t("모델 원문·출처·실행 한계","Model records, sources and execution limits")):
            if model["reported_prediction"]:
                st.caption(t("보고된 출력 원문 · 적용범위에 따라 해석 보류: {value}","Reported output · interpretation may be withheld by domain: {value}",value=model["reported_prediction"]))
            if model["message"]:
                st.caption(t("실행 기록 원문: {value}","Recorded execution message: {value}",value=model["message"]))
            for item in model["limitations"]:
                if isinstance(item,str):
                    st.caption(t("원문 한계: {value}","Recorded limitation: {value}",value=item))
            for index,url in enumerate(model["source_urls"],1):
                st.link_button(t("모델 출처 {index}","Model source {index}",index=index),url)


def render_genotox_dashboard(assessment, *, key_prefix="genotox-dashboard"):
    """Render immutable display data and return it for optional review export."""
    view=build_genotox_dashboard(assessment,language())
    st.html(dashboard_overview_html(view,enabled=motion_enabled(),asset_uri=dashboard_asset_uri()))
    if view["method_relation"]=="rule_match_with_model_negative":
        st.warning(t("구조 경고는 일치하지만 모델은 음성으로 예측했습니다. 두 방법의 범위가 다르므로 전문가 검토가 필요합니다. 규칙 일치는 양성 시험이 아니며, 모델의 음성 예측이 구조 경고를 없애지 않습니다.",
                     "A structural rule matched while the model predicted negative. The methods have different scopes and require expert review. A rule match is not a positive assay, and a model-negative prediction does not cancel the structural alert."))
    if view["intake_review_required"]:
        st.warning(t("물질별 허용섭취량 검토가 필요한 구조 경고가 있습니다. N-니트로소·알킬 아족시 등의 고역가 예외를 일반 TTC 환산값으로 관리할 수 있다고 판단하지 마세요. 물질 동일성·현재 공식 자료·전문가 평가가 필요합니다.",
                     "A matched alert requires compound-specific intake review. Do not use a generic TTC conversion to establish control of high-potency exceptions such as N-nitroso or alkyl-azoxy compounds. Identity, current authoritative sources and expert assessment are required."))
    left,right=st.columns([1.2,1],gap="large")
    with left:
        st.markdown(t("#### 경고 유형별 실행 지도","#### Execution map by alert category"))
        chart=category_chart(view)
        if chart is not None:
            st.altair_chart(chart,width="stretch",key=key_prefix+":categories",alt=t("기록된 범주별 일치·미일치·미완료 규칙 수. 위험·독성 강도·확률이 아닌 실제 규칙 건수입니다.","Actual matched, unmatched and incomplete rule counts by recorded category; not risk, toxicity severity or probability."))
        else:
            st.info(t("확인된 실행 기록이 없어 분포 그래프를 표시하지 않습니다. 0건·음성으로 바꾸지 않습니다.","No confirmed execution snapshot is available for a distribution chart. Missing output is not converted into zero or a negative finding."))
        st.caption(t("막대는 실제 규칙 건수입니다. 겹치는 모티프가 포함될 수 있으며 독립 시험 수나 전체 유전독성 평가 범위를 뜻하지 않습니다. 과거 기록의 미기록 범주는 추론하지 않습니다.","Bars count actual rules. Motifs can overlap; these are not independent studies or overall genotoxicity coverage. Missing categories in older snapshots are not inferred."))
    with right:
        _render_model_scope(view["statistical_model"])
    _render_nitroso(view)
    st.markdown(t("#### 일치한 구조 위치","#### Matched structural locations"))
    if not view["matched_rows"]:
        st.info(t("기록된 규칙 안에서 표시할 일치 위치가 없습니다. 실행 미확인·미일치는 구조 경고 부재나 유전독성 음성을 입증하지 않습니다.","No matched location is available in the recorded rules. Unconfirmed execution or no match does not establish absence of alerts or negative genotoxicity."))
    else:
        choices={row["rule_id"]:row for row in view["matched_rows"]}
        key=key_prefix+":motif:"+str(view["graph_fingerprint"])+":"+str(view["ruleset_fingerprint"])
        selected=selectbox(t("강조할 구조 경고","Structural alert to highlight"),list(choices),format_func=lambda identifier:choices[identifier]["label"]+" · "+str(choices[identifier]["match_count"]),key=key)
        row=choices[selected]; atoms=sorted({atom for match in row["matched_atoms"] for atom in match})
        image_col,text_col=st.columns([1.1,1],gap="large")
        with image_col:
            molecule,_=canonical_molecule_from_smiles(view["canonical_smiles"])
            svg=render_molecule_svg(molecule,atoms,width=600,height=320,show_atom_indices=True)
            if svg:
                st.html('<div class="tg-genotox-molecule">'+svg+'</div>')
            else:
                st.info(t("표준 분자 그림을 표시하지 못해 구조 그림을 보류했습니다.","The structure image is withheld because the standard molecular depiction is unavailable."))
            st.caption(t("같은 입력 그래프의 규칙 위치 · 0부터 시작하는 원자 번호 · 물질 동일성·독성 확증 아님","Rule locations on the same input graph · zero-based atom indices · not confirmation of material identity or toxicity"))
        with text_col:
            st.write("**"+row["label"]+"**")
            st.caption(t("기록된 범주: {category} · 일치 위치 {count}곳","Recorded category: {category} · {count} matched location(s)",category=row["category_label"],count=row["match_count"]))
            st.html('<div class="tg-genotox-location" aria-label="'+escape(t("강조한 원자 번호","Highlighted atom indices"),quote=True)+'">'+''.join('<span class="tg-genotox-atom">'+str(atom)+'</span>' for atom in atoms)+'</div>')
            for value in (row["scope"],row["limitations"],row["exclusions"]):
                if value:
                    st.write(value)
            for index,url in enumerate(row["source_urls"],1):
                st.link_button(t("규칙 근거·범위 {index}","Rule source/scope {index}",index=index),url)
    with st.expander(t("기록된 규칙별 상태·원자 위치","Recorded rule states and atom locations"),icon=":material/fact_check:"):
        st.caption(t("원본 스냅샷에서 읽습니다. 현재 규칙을 과거 결과에 덧붙이지 않으며, 같은 방법의 기술적 일치는 과학적 예측 성능 검증이 아닙니다.","Read from the original snapshot. Current rules are not retrofitted onto older results; same-method technical consistency is not predictive-performance validation."))
        if view["rows"]:
            rows=[{t("규칙","Rule"):r["label"],t("범주","Category"):r["category_label"],t("실행 기록","Execution record"):r["execution_status"],t("일치 위치 수","Matched locations"):r["match_count"],t("원자 번호 · 0부터","Atom indices · zero-based"):r["matched_atoms"]} for r in view["rows"]]
            st.dataframe(pd.DataFrame(rows),hide_index=True,width="stretch")
        st.caption(t("규칙 집합: {version} · 전체 유전독성 결론·ICH M7 분류 미확정","Ruleset: {version} · overall genotoxicity and ICH M7 classification remain undetermined",version=view["ruleset_version"] or t("미기록","Not recorded")))
    return deepcopy(view)
