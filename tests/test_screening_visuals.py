"""Presentation boundaries for actual execution, records, units and icons."""
import base64
import copy
import re
from xml.etree import ElementTree as ET

from streamlit.testing.v1 import AppTest

from core.qsar import assess_mutagenicity, calculate_ttc_limit


def _html(app):
    return "\n".join(item.proto.body for item in app.get("html"))


def _component(body, result):
    app = AppTest.from_string(body)
    app.session_state.fixture = copy.deepcopy(result)
    app.run(timeout=30)
    assert not app.exception
    return app


def test_heading_icons_survive_html_image_profile_and_escape_dynamic_labels():
    app = _component("""
import streamlit as st
from presentation.icons import icon_heading
icon_heading(st.session_state.fixture, 'molecule')
""", '</h3><script>alert(1)</script>')
    markup = _html(app)
    assert '<script>' not in markup
    assert '&lt;script&gt;' in markup
    assert 'alt="" aria-hidden="true"' in markup
    encoded = re.search(r'data:image/svg\+xml;base64,([^" ]+)', markup).group(1)
    svg = ET.fromstring(base64.b64decode(encoded))
    assert svg.tag == '{http://www.w3.org/2000/svg}svg'
    assert svg.attrib['viewBox'] == '0 0 24 24'
    assert not any('href' in attribute or attribute.startswith('on') for item in svg.iter() for attribute in item.attrib)


def test_partial_rule_execution_cannot_look_like_a_completed_zero_hit_screen():
    result = assess_mutagenicity('CC(=O)Nc1ccc(O)cc1')
    body = """
import streamlit as st
from presentation.screening_visuals import render_screening_banner
render_screening_banner(st.session_state.fixture)
"""
    app = _component(body, result)
    assert '실행 규칙 5개 · 일치 0개' in _html(app)
    result['screening_inventory']['rules'][0].update(
        execution_status='failed', match_count=None, matched_atoms=None, error='Synthetic failure')
    result['screening_inventory'].update(execution_status='partial', executed_rule_count=4)
    app = _component(body, result)
    assert '규칙 실행 4/5개 · 추가 확인 필요' in _html(app)
    assert '실행 규칙 5개 · 일치 0개' not in _html(app)
    del result['screening_inventory']
    assert '실행 범위 확인이 필요합니다' in _html(_component(body, result))


def test_amide_explanation_comes_from_structure_and_recorded_rule_not_name():
    body = """
import streamlit as st
from presentation.screening_data import executed_rule_coverage, structural_feature_counts
from presentation.screening_visuals import render_rule_coverage
result=st.session_state.fixture
render_rule_coverage(executed_rule_coverage(result), structural_feature_counts(result['canonical_smiles']))
"""
    amide = assess_mutagenicity('CC(=O)Nc1ccc(O)cc1', compound_name='Synthetic arbitrary label')
    nitro = assess_mutagenicity('O=[N+]([O-])c1ccccc1', compound_name='acetaminophen')
    assert 'NC=O 질소를 제외' in _html(_component(body, amide))
    markup = _html(_component(body, nitro))
    assert 'NC=O 질소를 제외' not in markup
    assert '일치 · 1' in markup


def test_known_empty_record_inventory_and_unavailable_inventory_are_distinct():
    body = """
import streamlit as st
from presentation.screening_visuals import render_record_inventory
render_record_inventory(st.session_state.fixture)
"""
    known = _component(body, {'evidence_objects': []})
    assert _html(known).count('<strong>0</strong>') == 3
    unknown = _component(body, {})
    assert '<strong>0</strong>' not in _html(unknown)
    assert any('확인할 수 없습니다' in item.value for item in unknown.info)


def test_reference_graphic_rejects_legacy_or_inconsistent_ppm_instead_of_relabelling():
    body = """
import streamlit as st
from core.qsar import TTC_CALCULATION_VERSION
from presentation.screening_visuals import render_reference_calculation
render_reference_calculation(st.session_state.fixture, TTC_CALCULATION_VERSION)
"""
    current = calculate_ttc_limit(500)
    app = _component(body, current)
    assert any(item.label == '단위 환산값' and item.value == '20 ppm' for item in app.metric)
    assert any('500 mg/day' in item.value and '20' in item.value for item in app.code)
    inconsistent = dict(current, limit_ppm_unrounded=0.02, limit_ppm=0.02)
    app = _component(body, inconsistent)
    assert not app.metric
    assert any('일치하지 않습니다' in item.value for item in app.warning)
    legacy = {'limit_ug_day': 10, 'limit_ppm': 0.02, 'duration_days': 3650}
    app = _component(body, legacy)
    assert not app.metric
    assert any('다시 분석' in item.value for item in app.info)
