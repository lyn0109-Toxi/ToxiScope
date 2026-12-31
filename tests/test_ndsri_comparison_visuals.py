"""Source-derived graphics and UI boundaries, not biological validation."""
from copy import deepcopy
import json
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from core.ndsri_comparison import build_ndsri_comparison
from core.intake_review import build_intake_classification_review, load_intake_catalogue
from core.qsar import assess_mutagenicity
from presentation.ndsri_comparison import (
    build_ndsri_comparison_visuals, comparison_alert_chart, comparison_ai_chart,
    comparison_ich_chart, comparison_dashboard_chart, comparison_hero_html, _focus_defaults,
)


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Graphics must not transmit queries or run/download a model")
    for target in ("requests.sessions.Session.request", "core.qsar_vega.run_vega", "core.qsar_vega.ensure_runtime"):
        monkeypatch.setattr(target, forbidden)


def _package():
    row = next(r for r in load_intake_catalogue()["records"] if r["name"] == "N-nitroso-diclofenac" and r["jurisdiction"] == "EMA")
    parent = assess_mutagenicity(row["smiles"], daily_dose_mg=10)
    request = {"jurisdiction": "EMA", "reviewer": "Synthetic software example", "human_review_confirmed": True,
        "bacterial_result": "positive", "bacterial_source_url": "https://example.org/synthetic-bacterial-source",
        "bacterial_study_adequacy_confirmed": True, "carcinogenicity_result": "not_available",
        "carcinogenicity_source_url": "https://example.org/synthetic-source-absence", "carcinogenicity_study_adequacy_confirmed": True}
    return {"assessment": parent, "intake_classification_review": build_intake_classification_review(parent, request)}


def _app(locale="en", package=None, query="diclofenac"):
    app = AppTest.from_string("""
import streamlit as st
from presentation.ndsri_comparison import render_ndsri_comparison
st.session_state['returned'] = render_ndsri_comparison(st.session_state['query'],current_package=st.session_state['package'])
""")
    app.session_state["ui_language"] = locale
    app.session_state["ui_motion_enabled"] = False
    app.session_state["query"] = query
    app.session_state["package"] = package
    app.session_state["results"] = {"sentinel": "Preserve existing assessment"}
    app.session_state["smiles"] = "CCO"
    app.run(timeout=45)
    assert not app.exception
    return app


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_real_corpus_all_rows_keep_source_values_and_unique_graph_counts(locale):
    source = build_ndsri_comparison()
    view = build_ndsri_comparison_visuals(locale=locale)
    assert view["status"] == "current" and view["total_compound_count"] == 37
    assert view["total_reference_count"] == view["displayed_count"] == len(view["ai_points"]) == 48
    assert len(view["compounds"]) == len(view["graph_order"]) == 37
    sources = {r["id"]: r for r in source["records"]}
    assert {r["reference_id"] for r in view["ai_points"]} == set(sources)
    for row in view["ai_points"]:
        original = sources[row["reference_id"]]
        assert row["ai_ng_day"] == original["ai_ng_day"] > 0
        assert row["authority"] == original["jurisdiction"]
        assert row["source_date"] == original["source_date"] and row["source_url"] == original["source_url"]
    assert len({c["axis_label"] for c in view["compounds"]}) == 37
    assert all(c["alert_status"] == "completed" and c["matched_rule_count"] >= 1 for c in view["compounds"])
    assert all(c["highlight_atoms"] for c in view["compounds"])
    assert view["unreviewed_reference_count"] == 48
    assert len(view["ich_cells"]) == 48 * 7


def test_official_ai_log_chart_keeps_different_agency_values_and_cpca_out_of_ich():
    view = build_ndsri_comparison_visuals("diclofenac", locale="en")
    chart = comparison_ai_chart(view).to_dict()
    assert chart["encoding"]["x"]["scale"]["type"] == "log"
    assert chart["encoding"]["x"]["title"] == "Official AI · ng/day (log scale)"
    assert chart["encoding"]["color"]["field"] == chart["encoding"]["shape"]["field"] == "authority"
    rows = next(iter(chart["datasets"].values()))
    assert {r["authority"]: r["ai_ng_day"] for r in rows} == {"EMA": 78000.0, "FDA": 1500.0}
    assert {r["authority"]: r["cpca_category"] for r in rows} == {"EMA": "Not recorded", "FDA": "5"}
    assert all(r["candidate"] == r["final"] == "Unassigned" for r in view["ich_cells"])
    assert all(r["state"] == "not_reviewed" for r in view["ich_cells"] if r["lane"].startswith("C") and r["lane"] != "Candidate")


def test_charts_share_alphabetic_graph_order_without_risk_ranking():
    view = build_ndsri_comparison_visuals(locale="en")
    chosen = view["graph_order"][:8]
    chart = comparison_dashboard_chart(view, chosen).to_dict()
    sorts = [entry["encoding"]["y"]["sort"] for entry in chart["hconcat"]]
    assert sorts[0] == sorts[1] == sorts[2]
    assert len(sorts[0]) == 8 and chart["resolve"]["scale"]["y"] == "shared"
    assert "probability" not in json.dumps(chart["datasets"]).lower()
    assert "risk_score" not in json.dumps(chart["datasets"]).lower()
    assert _focus_defaults(view) == chosen


def test_attested_review_is_only_shown_for_its_graph_and_ema_authority():
    package = _package(); original = deepcopy(package)
    view = build_ndsri_comparison_visuals("diclofenac", current_package=package, locale="en")
    ema = [r for r in view["ich_cells"] if r["authority"] == "EMA"]
    fda = [r for r in view["ich_cells"] if r["authority"] == "FDA"]
    assert {r["review_state"] for r in ema} == {"current"}
    assert {r["candidate"] for r in ema} == {"Class 2"}
    assert {r["review_state"] for r in fda} == {"not_reviewed"}
    assert {r["candidate"] for r in fda} == {"Unassigned"}
    assert {r["final"] for r in view["ich_cells"]} == {"Unassigned"}
    assert package == original
    all_view = build_ndsri_comparison_visuals(current_package=package, locale="en")
    bound = {r["graph_id"] for r in all_view["ich_cells"] if r["review_state"] == "current"}
    assert len(bound) == 1 and bound <= set(_focus_defaults(all_view))


def test_forged_candidate_and_stale_review_never_become_final_graphic_results():
    package = _package()
    package["intake_classification_review"]["classification"]["candidate_class"] = 5
    package["intake_classification_review"]["classification"]["final_class"] = 5
    view = build_ndsri_comparison_visuals("diclofenac", current_package=package, locale="en")
    assert {r["candidate"] for r in view["ich_cells"] if r["authority"] == "EMA"} == {"Class 2"}
    assert {r["final"] for r in view["ich_cells"]} == {"Unassigned"}
    package["intake_classification_review"]["catalogue_fingerprint"] = "stale"
    stale = build_ndsri_comparison_visuals("diclofenac", current_package=package, locale="en")
    assert {r["review_state"] for r in stale["ich_cells"] if r["authority"] == "EMA"} == {"withheld"}
    assert {r["candidate"] for r in stale["ich_cells"]} == {"Unassigned"}


@pytest.mark.parametrize("value", [None, 0, -1, True, float("nan"), float("inf")])
def test_missing_invalid_ai_is_withheld_and_never_drawn_at_zero(value):
    source = build_ndsri_comparison("diclofenac", "EMA")
    source["records"][0]["ai_ng_day"] = value
    with patch("core.ndsri_comparison.build_ndsri_comparison", return_value=source):
        view = build_ndsri_comparison_visuals("diclofenac", "EMA", locale="en")
    assert view["ai_points"][0]["ai_ng_day"] is None and view["ai_points"][0]["value_status"] == "withheld"
    chart = comparison_ai_chart(view).to_dict()
    assert chart["mark"]["type"] == "text" and chart["mark"]["text"] == "—"
    assert chart["encoding"]["x"] == {"value": 12}


@pytest.mark.parametrize("parameters", [{"query": "x" * 121}, {"jurisdiction": "foreign"}])
def test_invalid_query_is_not_a_zero_count_or_empty_safe_chart(parameters):
    view = build_ndsri_comparison_visuals(**parameters)
    assert view["status"] == "invalid_query" and view["matched_count"] is None
    assert view["compounds"] == [] and comparison_dashboard_chart(view) is None


def test_valid_empty_and_source_failure_are_distinct():
    empty = build_ndsri_comparison_visuals("Synthetic no match 78429")
    assert empty["status"] == "current" and empty["matched_count"] == 0
    with patch("core.ndsri_comparison.build_ndsri_comparison", side_effect=ValueError("Synthetic source unavailable")):
        failed = build_ndsri_comparison_visuals()
    assert failed["status"] == "unavailable" and failed["matched_count"] is None
    assert comparison_dashboard_chart(empty) is comparison_dashboard_chart(failed) is None


def test_decoration_does_not_animate_data_or_hide_reading_content():
    html = comparison_hero_html("en", enabled=True)
    assert 'data-motion-enabled="true"' in html and 'prefers-reduced-motion:reduce' in html
    assert '.tg-ndsri-compare::after' in html and 'infinite' not in html
    assert 'data-motion-enabled="false"' in comparison_hero_html("ko", enabled=False)
    assert 'opacity:0' not in html.split('</style>')[1]


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_ui_focus_changes_only_graphics_preserving_analysis_package_and_smiles(locale):
    package = _package(); original = deepcopy(package)
    app = _app(locale, package, query="")
    assert app.session_state["returned"] is None and app.session_state["results"] == {"sentinel": "Preserve existing assessment"}
    assert app.session_state["smiles"] == "CCO" and app.session_state["package"] == original
    focus = app.multiselect[0]
    assert len(focus.options) == 37 and len(focus.value) == 8
    focus.set_value(focus.value[:2]).run(timeout=45)
    assert not app.exception and len(app.multiselect[0].value) == 2
    assert app.session_state["package"] == original and app.session_state["results"] == {"sentinel": "Preserve existing assessment"}
    assert not app.success and not app.get("progress")


def test_language_cycles_and_later_reruns_keep_frozen_widget_labels_and_scope():
    package = _package(); original = deepcopy(package)
    app = _app("ko", package)
    for locale in ["en", "ko", "en", "ko"]:
        app.session_state["ui_language"] = locale; app.run(timeout=45); app.run(timeout=45)
        assert not app.exception and app.session_state["package"] == original
        assert len(app.multiselect[0].value) == 1
    assert app.session_state["smiles"] == "CCO"


def test_ui_empty_selection_does_not_synthesize_a_new_analysis():
    app = _app("en")
    app.multiselect[0].set_value([]).run(timeout=45)
    assert not app.exception and app.session_state["returned"] is None
    assert any("Select graphs" in x.value for x in app.info)
    assert app.session_state["results"] == {"sentinel": "Preserve existing assessment"}


def test_failed_structural_execution_is_withheld_not_zero_and_does_not_draw_no_highlights():
    source = build_ndsri_comparison("diclofenac")
    for row in source["records"]:
        row["alerts"] = {"status": "withheld", "matched_rule_count": None, "matched_site_count": None, "rules": []}
    with patch("core.ndsri_comparison.build_ndsri_comparison", return_value=source):
        view = build_ndsri_comparison_visuals("diclofenac", locale="en")
        app = _app("en")
    assert view["matched_graph_count"] is None and view["withheld_alert_graph_count"] == 1
    assert {r["state"] for r in view["alert_cells"]} == {"withheld"}
    assert any(m.value == "Withheld" for m in app.metric)
    assert any("Atom highlights are withheld" in w.value for w in app.warning)
    assert not any("<svg" in m.value for m in app.markdown)


def test_technically_linked_empty_review_is_not_described_as_human_review_completed():
    package = _package()
    package["intake_classification_review"] = build_intake_classification_review(package["assessment"], {"jurisdiction": "EMA"})
    view = build_ndsri_comparison_visuals(current_package=package, locale="en")
    assert view["review_state_counts"]["current"] == 1 and view["unlinked_reference_count"] == 47
    app = _app("en", package)
    assert any(m.label == "Records without linked review · authority" for m in app.metric)
    assert any("not completion of human evidence review" in c.value for c in app.caption)
    assert not app.success


def test_all_37_highlighted_structure_previews_bind_real_canonical_atoms():
    from xml.etree import ElementTree as ET
    from core.structure import canonical_molecule_from_smiles
    from presentation.molecule import render_molecule_svg

    view = build_ndsri_comparison_visuals(locale="en"); original = deepcopy(view)
    for row in view["compounds"]:
        mol, audit = canonical_molecule_from_smiles(row["canonical_smiles"])
        assert audit["status"] == "passed" and audit["graph_fingerprint"] == row["graph_id"]
        assert row["highlight_atoms"] and all(atom < mol.GetNumAtoms() for atom in row["highlight_atoms"])
        svg = render_molecule_svg(mol, highlight_atoms=row["highlight_atoms"], show_atom_indices=True, width=760, height=300)
        root = ET.fromstring(svg); description = root.find("{http://www.w3.org/2000/svg}desc")
        assert row["canonical_smiles"] in description.text
        assert "Highlighted submitted atom indices: " + ", ".join(map(str, row["highlight_atoms"])) in description.text
        ellipses = {x.get("class") for x in root.iter() if x.tag.endswith("ellipse")}
        assert ellipses == {"atom-" + str(i) for i in row["highlight_atoms"]}
    assert view == original


def test_full_width_chart_dimensions_preserve_labels_and_all_ich_lanes():
    view = build_ndsri_comparison_visuals("diclofenac", locale="en")
    chart = comparison_dashboard_chart(view).to_dict()
    assert chart["spacing"] == 12
    assert chart["hconcat"][0]["encoding"]["y"]["axis"]["labelLimit"] == 210
    assert chart["hconcat"][1]["width"] == 205 and chart["hconcat"][2]["width"] == 230
    assert chart["hconcat"][2]["encoding"]["x"]["sort"] == ["C1", "C2", "C3", "C4", "C5", "Candidate", "Final"]


@pytest.mark.parametrize("locale", ["ko", "en"])
def test_compact_entry_skips_all_core_work_and_only_opens_presentation_state(locale):
    app = AppTest.from_string("""
import streamlit as st
from presentation.ndsri_comparison import render_ndsri_comparison
render_ndsri_comparison(current_package=st.session_state['package'],key_prefix='ndsri_comparison',compact=True)
""")
    package = {"sentinel": "No scientific mutation"}
    app.session_state["ui_language"] = locale
    app.session_state["package"] = deepcopy(package)
    app.session_state["results"] = {"sentinel": "Existing assessment"}
    app.session_state["smiles"] = "CCO"
    with patch("presentation.ndsri_comparison.build_ndsri_comparison_visuals", side_effect=AssertionError("Compact mode cannot build comparisons")), patch("subprocess.Popen", side_effect=AssertionError("Compact mode cannot run Java or another process")):
        app.run(timeout=30)
        assert not app.exception and not app.get("arrow_vega_lite_chart")
        assert "_ndsri_comparison_open" not in app.session_state
        app.button(key="ndsri_comparison_open").click().run(timeout=30)
    assert not app.exception and app.session_state["_ndsri_comparison_open"] is True
    assert app.session_state["_ndsri_comparison_activate"] is True
    assert app.session_state["package"] == package and app.session_state["results"] == {"sentinel": "Existing assessment"}
    assert app.session_state["smiles"] == "CCO"
    assert any("#ndsri-comparison-board" in m.value for m in app.markdown)


def test_new_bound_graph_refreshes_default_focus_but_same_graph_attestations_keep_user_focus():
    app = _app("en", query="")
    old_key = app.multiselect[0].key
    package = _package()
    bound = package["assessment"]["structure_audit"]["graph_fingerprint"]
    assert bound not in app.multiselect[0].value
    app.session_state["package"] = package
    app.run(timeout=45)
    assert not app.exception and app.multiselect[0].key != old_key
    assert bound in app.multiselect[0].value
    chosen = [bound, next(fp for fp in app.multiselect[0].value if fp != bound)]
    app.multiselect[0].set_value(chosen).run(timeout=45)
    key = app.multiselect[0].key
    request = deepcopy(package["intake_classification_review"]["request"])
    request["bacterial_result"] = "not_available"
    changed = {"assessment": package["assessment"], "intake_classification_review": build_intake_classification_review(package["assessment"], request)}
    app.session_state["package"] = changed
    app.run(timeout=45)
    assert not app.exception and app.multiselect[0].key == key
    assert app.multiselect[0].value == chosen
