"""Compatible source values, nominal environment states and review-state isolation."""
from copy import deepcopy
import json
import math

import pytest
from streamlit.testing.v1 import AppTest

from core.excipients import load_catalogue
from presentation.excipient_charts import (
    environment_rows, environmental_chart, numeric_chart, numeric_comparison,
)


def records(*identifiers):
    catalogue = {r['id']: r for r in load_catalogue()['records']}
    return [deepcopy(catalogue[i]) for i in identifiers]


def group(model, measure):
    return next(g for g in model['groups'] if g['measure'] == measure)


def property_records(value_a, value_b, *, name='Water solubility', conditions='Measured in water at 20°C'):
    result = records('mannitol', 'sorbitol')
    for r, value in zip(result, [value_a, value_b]):
        sid = r['material_profile']['sources'][0]['id']
        r['material_profile']['physicochemical'] = [{
            'property': {'ko': '시험 물성', 'en': name},
            'value': {'ko': value, 'en': value},
            'conditions': {'ko': conditions, 'en': conditions}, 'source_ids': [sid],
        }]
    return result


def test_real_source_formula_masses_and_ph_ranges_preserve_forms_values_and_sources():
    selected = records('mannitol', 'sorbitol')
    before = deepcopy(selected)
    model = numeric_comparison(selected, 'en')
    mass, ph = group(model, 'molecular_weight'), group(model, 'aqueous_ph')
    assert [(r['low'], r['high'], r['unit']) for r in mass['rows']] == [(182.17, 182.17, 'g/mol')] * 2
    assert [(r['low'], r['high']) for r in ph['rows']] == [(5, 6.5), (5, 7)]
    assert all('25°C' in r['scope'] and '182 g/L' in r['scope'] for r in ph['rows'])
    assert all(r['sources'] and 'https://' in r['source_text'] for r in mass['rows'] + ph['rows'])
    assert selected == before
    spec = numeric_chart(ph, 'en').to_dict()
    encoded = json.dumps(spec, ensure_ascii=False)
    assert all(key in encoded for key in ['original_value', 'unit', 'conditions', 'source_text'])
    assert 'aggregate' not in encoded and 'calculate' not in encoded
    assert spec['layer'][0]['mark']['type'] == 'rule'


def test_constant_mass_axis_includes_zero_without_changing_values_or_general_ranges():
    model = numeric_comparison(records('mannitol', 'sorbitol'), 'en')
    mass = group(model, 'molecular_weight')
    original = deepcopy(mass)
    spec = numeric_chart(mass, 'en').to_dict()
    for layer in spec['layer']:
        assert layer['encoding']['x']['scale']['zero'] is True
        assert layer['encoding']['x']['axis'] == {'tickCount': 4, 'labelOverlap': True}
    values = [row for dataset in spec['datasets'].values() for row in dataset]
    assert [(row['low'], row['high']) for row in values] == [(182.17, 182.17)] * 2
    assert mass == original
    ph = group(model, 'aqueous_ph')
    range_spec = numeric_chart(ph, 'en').to_dict()
    assert all(layer['encoding']['x']['scale']['zero'] is False for layer in range_spec['layer'])
    assert [(r['low'], r['high']) for r in ph['rows']] == [(5, 6.5), (5, 7)]


def test_mw_methods_nominal_mass_and_missing_mixture_mass_never_share_a_scale():
    selected = records('polyvinylpyrrolidone', 'copovidone')
    model = numeric_comparison(selected, 'en', {'polyvinylpyrrolidone': 4, 'copovidone': 1})
    mw = group(model, 'molecular_weight')
    assert [(r['low'], r['high']) for r in mw['rows']] == [(38000, 56000), (28000, 40000)]
    assert all(r['kind'] == 'mw' and r['scope'] == 'SEC-MALLS' for r in mw['rows'])
    incompatible = numeric_comparison(records('polyvinylpyrrolidone', 'polyethylene-glycol-400'), 'en',
                                       {'polyvinylpyrrolidone': 4, 'polyethylene-glycol-400': 1})
    assert not any(g['measure'] == 'molecular_weight' for g in incompatible['groups'])
    nominal = group(numeric_comparison(records('polyethylene-glycol-400', 'polyethylene-glycol-4000-6000'), 'en',
                    {'polyethylene-glycol-400': 1, 'polyethylene-glycol-4000-6000': 1}), 'molecular_weight')
    assert [r['low'] for r in nominal['rows']] == [400, 4000]
    missing = numeric_comparison(records('isomalt', 'maltodextrin'), 'en')
    assert not any(g['measure'] == 'molecular_weight' for g in missing['groups'])
    assert all(r['low'] is None for r in missing['rows'] if r['measure'] == 'molecular_weight')
    unspecified = numeric_comparison(records('hydroxypropyl-beta-cyclodextrin'), 'en',
                                    {'hydroxypropyl-beta-cyclodextrin': 1}, minimum_materials=1)
    assert next(r for r in unspecified['rows'] if r['measure'] == 'molecular_weight')['reason'] == 'mass_kind'


def test_unit_conversion_keeps_original_values_and_only_matches_identical_conditions():
    selected = property_records('100 g/L at 20°C', '10 g/100 mL at 20°C')
    compatible = group(numeric_comparison(selected, 'en'), 'water_solubility')
    assert [r['low'] for r in compatible['rows']] == [100, 100]
    assert [r['original_value'] for r in compatible['rows']] == ['100 g/L at 20°C', '10 g/100 mL at 20°C']
    selected[1]['material_profile']['physicochemical'][0]['conditions']['en'] += '; centrifuged sample'
    assert not any(g['measure'] == 'water_solubility' for g in numeric_comparison(selected, 'en')['groups'])


@pytest.mark.parametrize('conditions,reason', [
    ('Measured at 20–25°C', 'temperature'), ('Measured at 20-25°C', 'temperature'),
    ('Measured at 20 to 25°C', 'temperature'), ('Temperature unstated', 'temperature'),
    ('Product QC dissolution test at 20°C; not saturation solubility', 'qc'),
])
def test_temperature_ranges_and_qc_solution_concentrations_are_not_plotted(conditions, reason):
    selected = property_records('10 g/L', '20 g/L', conditions=conditions)
    model = numeric_comparison(selected, 'en')
    assert not any(g['measure'] == 'water_solubility' for g in model['groups'])
    assert {r['reason'] for r in model['rows'] if r['measure'] == 'water_solubility'} == {reason}


def test_qualitative_bounds_zero_and_unlinked_sources_are_distinct():
    model = numeric_comparison(property_records('<10 g/L at 20°C', 'Insoluble'), 'en')
    assert not any(g['measure'] == 'water_solubility' for g in model['groups'])
    ph = property_records('0', '1', name='pH', conditions='0.1 M aqueous solution at 25°C')
    assert [r['low'] for r in group(numeric_comparison(ph, 'en'), 'aqueous_ph')['rows']] == [0, 1]
    ph[0]['material_profile']['physicochemical'][0]['source_ids'] = ['not-a-loaded-source']
    row = next(r for r in numeric_comparison(ph, 'en')['rows'] if r['record_id'] == 'mannitol' and r['measure'] == 'aqueous_ph')
    assert row['reason'] == 'source' and row['original_value'] == '0'
    concentration = property_records('5', '6', name='pH', conditions='50–100 g/L aqueous solution at 25°C')
    assert {r['reason'] for r in numeric_comparison(concentration, 'en')['rows'] if r['measure'] == 'aqueous_ph'} == {'concentration'}


def test_environment_is_six_nominal_states_per_material_and_localization_keeps_original_sources():
    selected = records('mannitol', 'isomalt')
    before = deepcopy(selected)
    ko, en = environment_rows(selected, 'ko'), environment_rows(selected, 'en')
    assert len(ko) == len(en) == 12
    assert [r['status'] for r in ko] == [r['status'] for r in en]
    unknown = [r for r in en if r['status'] == 'not_established']
    assert unknown and all(r['glyph'] == '?' and not any(k in r for k in ['score', 'value']) for r in unknown)
    assert {r['factor_axis'] for r in en} == {'Water', 'Heat', 'Light', 'O₂', 'pH', 'Shear'}
    spec = environmental_chart(en, 'en').to_dict()
    assert spec['layer'][0]['encoding']['color']['type'] == 'nominal'
    assert 'Not established' in json.dumps(spec)
    assert selected == before
    assert ko[0]['source_text'] == en[0]['source_text']
    assert numeric_comparison(records('mannitol', 'sorbitol'), 'ko')['groups'][0]['id'] == numeric_comparison(records('mannitol', 'sorbitol'), 'en')['groups'][0]['id']


def _component():
    import streamlit as st
    from core.excipients import load_catalogue
    from presentation.excipients import _comparison
    from presentation.i18n import render_language_selector
    render_language_selector()
    w = st.session_state.setdefault('fixture_workspace', {
        'selected': 'lactose', 'compare': [], 'material_variants': {'lactose': 1},
        'export': {'reference_view': {'identity_variant_index': 1}, 'review': {'notes': 'Keep original note', 'checklist': {'identity_grade': True}}},
    })
    _comparison(load_catalogue()['records'], w, 'chart-test:')


def charts(app):
    return [*app.get('vega_lite_chart'), *app.get('arrow_vega_lite_chart')]


def test_component_default_single_chart_five_selections_localization_and_export_isolation():
    app = AppTest.from_function(_component).run(timeout=45)
    assert not app.exception and charts(app)
    assert app.multiselect(key='chart-test:compare').value == []
    assert app.multiselect(key='chart-test:compare').proto.max_selections == 5
    original_export = deepcopy(app.session_state['fixture_workspace']['export'])
    assert app.selectbox(key='chart-test:charts:chart_variant:lactose').value == 1
    app.selectbox(key='chart-test:charts:chart_variant:lactose').set_value(0).run(timeout=45)
    selected = ['lactose', 'mannitol', 'sorbitol', 'isomalt', 'polyvinylpyrrolidone']
    app.multiselect(key='chart-test:compare').set_value(selected).run(timeout=45)
    assert not app.exception
    assert app.session_state['fixture_workspace']['material_variants'] == {'lactose': 1}
    assert app.session_state['fixture_workspace']['export'] == original_export
    assert len(app.dataframe[0].value) == 5 and '출처' in app.dataframe[0].value.columns
    chosen_group = app.selectbox(key='chart-test:charts:numeric_group').value
    app.radio(key='ui_language').set_value('en').run(timeout=45)
    assert not app.exception
    assert app.multiselect(key='chart-test:compare').value == selected
    assert app.selectbox(key='chart-test:charts:chart_variant:lactose').value == 0
    assert app.selectbox(key='chart-test:charts:numeric_group').value == chosen_group
    assert app.session_state['fixture_workspace']['export'] == original_export
    assert any('Sources' in frame.value.columns for frame in app.dataframe)
    assert 'Original sources' in '\n'.join(str(x.value) for x in app.markdown)
