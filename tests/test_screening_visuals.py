"""Presentation boundaries for actual execution, records, units and icons."""
import base64
import copy
import hashlib
import json
import re
from xml.etree import ElementTree as ET

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from core import qsar
from core.qsar import assess_mutagenicity, calculate_ttc_limit
from presentation.screening_data import executed_rule_coverage
from presentation.screening_visuals import _rule_label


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
    inventory = result['screening_inventory']
    assert inventory['rule_count'] == inventory['executed_rule_count'] == len(qsar.ASHBY_ALERTS)
    assert inventory['ruleset_version'] == qsar.SCREENING_RULESET_VERSION
    complete_label = f"실행 규칙 {inventory['rule_count']}개 · 일치 0개"
    assert complete_label in _html(app)
    result['screening_inventory']['rules'][0].update(
        execution_status='failed', match_count=None, matched_atoms=None, error='Synthetic failure')
    result['screening_inventory'].update(execution_status='partial', executed_rule_count=inventory['rule_count'] - 1)
    app = _component(body, result)
    assert f"규칙 실행 {inventory['executed_rule_count']}/{inventory['rule_count']}개 · 추가 확인 필요" in _html(app)
    assert complete_label not in _html(app)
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


_RULE_BODY = """
import pandas as pd
import streamlit as st
from presentation.screening_visuals import render_rule_coverage
st.session_state['ui_language'] = st.session_state.fixture['locale']
render_rule_coverage(st.session_state.fixture['coverage'], pd.DataFrame())
"""


@pytest.mark.parametrize('locale', ['ko', 'en'])
def test_all_recorded_rule_labels_localize_graphic_and_table_without_changing_six_columns(locale):
    result = assess_mutagenicity('CN(C)N=O')
    before = copy.deepcopy(result)
    coverage = executed_rule_coverage(result)
    frame_before = coverage.copy(deep=True)
    assert len(coverage) == 20
    assert list(coverage.columns) == ['규칙', '실행 상태', '일치 수', 'rule_id', 'SMARTS', 'matched_atoms']
    labels = [row['label'][locale] for row in result['screening_inventory']['rules']]
    assert coverage.attrs['rule_labels'] == {row['rule_id']: row['label'] for row in result['screening_inventory']['rules']}
    app = _component(_RULE_BODY, {'coverage': coverage, 'locale': locale})
    assert list(app.dataframe[0].value['규칙']) == labels
    assert all(label in _html(app) for label in labels)
    assert result == before
    pd.testing.assert_frame_equal(coverage, frame_before)
    assert coverage.attrs == frame_before.attrs


@pytest.mark.parametrize('locale', ['ko', 'en'])
def test_legacy_five_rule_snapshot_without_labels_keeps_recorded_names(locale):
    result = assess_mutagenicity('CCO')
    inventory = result['screening_inventory']
    inventory['rules'] = inventory['rules'][:5]
    for row in inventory['rules']:
        row.pop('label', None)
    inventory['rule_count'] = inventory['executed_rule_count'] = 5
    inventory['ruleset_version'] = 'stored-five-rule-fixture'
    identities = [[row['rule_name'], row['smarts']] for row in inventory['rules']]
    inventory['ruleset_fingerprint'] = hashlib.sha256(json.dumps(identities, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    coverage = executed_rule_coverage(result)
    assert len(coverage) == 5
    app = _component(_RULE_BODY, {'coverage': coverage, 'locale': locale})
    recorded_names = [row['rule_name'] for row in inventory['rules']]
    assert list(app.dataframe[0].value['규칙']) == recorded_names
    assert all(name in _html(app) for name in recorded_names)


def test_saved_rule_id_label_wins_over_current_catalogue_and_is_escaped(monkeypatch):
    result = assess_mutagenicity('CCO')
    original = copy.deepcopy(result)
    coverage = executed_rule_coverage(result)
    identifier = coverage.iloc[0]['rule_id']
    saved_label = '저장 레이블 </span><script>alert(1)</script>'
    coverage.attrs['rule_labels'][identifier] = {'ko': saved_label, 'en': 'Saved prior label'}
    monkeypatch.setattr(qsar, 'ASHBY_ALERTS', {})
    app = _component(_RULE_BODY, {'coverage': coverage, 'locale': 'ko'})
    assert app.dataframe[0].value.iloc[0]['규칙'] == saved_label
    assert '<script>' not in _html(app) and '&lt;script&gt;' in _html(app)
    assert result == original


@pytest.mark.parametrize('label', [None, 'untyped label', {'ko': '', 'en': 'Recorded'}, {'ko': '기록', 'en': []}])
def test_invalid_saved_bilingual_label_is_not_exported_as_coverage_metadata(label):
    result = assess_mutagenicity('CCO')
    rule = result['screening_inventory']['rules'][0]
    rule['label'] = label
    before = copy.deepcopy(result)
    coverage = executed_rule_coverage(result)
    assert len(coverage) == 20 and len(coverage.columns) == 6
    assert rule['rule_id'] not in coverage.attrs['rule_labels']
    assert _rule_label(rule['rule_name'], rule_id=rule['rule_id'], rule_labels=coverage.attrs['rule_labels']) == rule['rule_name']
    assert result == before


@pytest.mark.parametrize('metadata', [None, 'name-only label', {'wrong-rule-id': {'ko': '잘못 연결된 레이블'}}, {'stored-id': None}, {'stored-id': {'ko': [], 'en': ''}}])
def test_missing_or_malformed_snapshot_labels_keep_the_recorded_name(metadata):
    assert _rule_label('Recorded name', rule_id='stored-id', rule_labels=metadata) == 'Recorded name'
