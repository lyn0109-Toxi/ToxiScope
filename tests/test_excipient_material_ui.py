"""The browser receives form-specific masses, structures and qualified sources."""
import hashlib
from pathlib import Path

from streamlit.testing.v1 import AppTest
from core.excipient_materials import load_material_profiles

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PREFIX = "excipients:" + hashlib.sha256(b"TXS-2026-001").hexdigest()[:16] + ":"


def start():
    app = AppTest.from_file(APP).run(timeout=45)
    app.segmented_control(key="analysis_view").set_value("부형제 검토").run(timeout=45)
    assert not app.exception
    return app


def text(app):
    return "\n".join(str(item.value) for group in (app.markdown, app.caption, app.info, app.warning) for item in group)


def export(app):
    return app.session_state["_excipient_workspaces"][app.session_state["_excipient_active_project"]]["export"]


def test_hydrate_form_selection_updates_mass_structure_and_reference_export():
    app = start()
    assert any(item.value == "360.31 g/mol" for item in app.metric)
    assert {"물리화학적 특성", "환경 취약성"} <= {tab.label for tab in app.get("tab")}
    app.selectbox(key=PREFIX + "material_variant:lactose").set_value(1).run(timeout=30)
    assert not app.exception
    assert any(item.value == "342.30 g/mol" for item in app.metric)
    assert export(app)["reference_view"]["identity_variant_index"] == 1
    assert export(app)["reference_view"]["material_identity_verified"] is False
    assert "pubchem.ncbi.nlm.nih.gov" in text(app)
    app.radio(key="ui_language").set_value("en").run(timeout=30)
    assert not app.exception
    assert any(item.value == "342.30 g/mol" for item in app.metric)
    assert "Source references" in text(app)


def test_pvp_general_polymer_and_grade_specific_mw_range_are_not_repeat_mass():
    app = start()
    app.selectbox(key=PREFIX + "selected").set_value("polyvinylpyrrolidone").run(timeout=30)
    assert not app.exception
    assert any(item.value == "고정값 없음" for item in app.metric)
    app.selectbox(key=PREFIX + "material_variant:polyvinylpyrrolidone").set_value(4).run(timeout=30)
    assert not app.exception
    assert any(item.value == "38,000–56,000 g/mol" for item in app.metric)
    assert "repeat-backbone" in text(app) or "반복 골격" in text(app)
    assert "SEC/MALLS" in text(app)
    assert export(app)["reference_view"]["structure_scope"] == "repeat_unit_schematic"


def test_comparison_preserves_special_formulation_conditions_and_primary_sources():
    app = start()
    app.multiselect(key=PREFIX + "compare").set_value(["sodium-stearyl-fumarate", "microcrystalline-cellulose"]).run(timeout=30)
    assert not app.exception
    app.selectbox(key=PREFIX + "material_comparison_field").set_value("ph").run(timeout=30)
    assert not app.exception
    table = next(item.value for item in app.markdown if "AZD7986" in str(item.value) and "|" in str(item.value))
    ph = next(item for item in load_material_profiles()["sodium-stearyl-fumarate"]["vulnerabilities"]
              if item["factor"] == "ph")
    assert ph["conditions"]["ko"] in table
    assert ph["handling"]["ko"] in table
    assert "29860182" in table or "10.1016" in table
    assert "자료 미확인" in table
