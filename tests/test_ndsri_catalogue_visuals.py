"""Source-current browsing is descriptive and never implicitly applies a graph."""
from copy import deepcopy
from contextlib import ExitStack
import json
from unittest.mock import patch

import pytest
from rdkit import Chem
from streamlit.testing.v1 import AppTest

from core.ndsri_catalogue import search_ndsri_catalogue
from presentation.ndsri_catalogue import (
    build_ndsri_catalogue_visuals, catalogue_authority_chart, catalogue_hero_html,
    catalogue_record_html, catalogue_table, resolve_catalogue_graph,
)
from presentation.molecule import render_molecule_svg


def _snapshot():
    return search_ndsri_catalogue('62-75-9', 'FDA', False)


def _no_execution():
    context = ExitStack()
    for name in ('requests.sessions.Session.request', 'subprocess.Popen', 'core.qsar_vega.ensure_runtime', 'core.qsar_vega.run_vega'):
        context.enter_context(patch(name, side_effect=AssertionError('Local catalogue browsing must not call a network/model runtime')))
    return context


def _app(locale='en', *, query='62-75-9', include_small=True):
    app = AppTest.from_string("""
import streamlit as st
from presentation.ndsri_catalogue import render_ndsri_catalogue
st.session_state['chosen'] = render_ndsri_catalogue(st.session_state['initial_query'])
""")
    app.session_state['initial_query'] = query
    app.session_state['ui_language'] = locale
    app.session_state['ui_motion_enabled'] = False
    app.session_state['results'] = {'sentinel': 'Existing analysis must remain unchanged'}
    app.session_state['smiles'] = 'CCO'
    with _no_execution():
        app.run(timeout=40)
        assert not app.exception
        if include_small:
            app.toggle(key='ndsri_catalogue_only').set_value(False).run(timeout=40)
    assert not app.exception
    return app


@pytest.mark.parametrize('locale', ['ko', 'en'])
def test_fresh_source_counts_and_bounded_table_are_not_risk_or_study_counts(locale):
    with _no_execution():
        view = build_ndsri_catalogue_visuals('', 'all', False, locale=locale)
        source = search_ndsri_catalogue('', 'all', False)
    assert view['status'] == 'current'
    for field in ('total_reference_count', 'total_compound_count', 'ndsri_reference_count', 'ndsri_compound_count', 'matched_count', 'displayed_count'):
        assert view[field] == source[field]
    assert len(catalogue_table(view)) <= 25
    assert view['page_withheld_count'] == sum(row['selection_allowed'] is not True for row in source['items'])
    assert view['excluded_reference_count'] is None
    spec = catalogue_authority_chart(view).to_dict()
    rows = next(iter(spec['datasets'].values()))
    assert {r['authority']: r['count'] for r in rows} == source['authority_counts']
    assert all(type(r['count']) is int for r in rows)
    assert 'risk' not in json.dumps(rows).lower()


@pytest.mark.parametrize('query,jurisdiction,only', [('x'*121,'all',True), ('','foreign',True), ('','all','true')])
def test_invalid_search_parameters_never_create_zero_reference_counts_or_a_chart(query,jurisdiction,only):
    view = build_ndsri_catalogue_visuals(query,jurisdiction,only)
    assert view['status'] == 'invalid_query'
    assert view['total_reference_count'] is view['matched_count'] is None
    assert view['items'] == [] and catalogue_authority_chart(view) is None


def test_valid_empty_search_results_are_distinct_from_an_unavailable_catalogue():
    view = build_ndsri_catalogue_visuals('SYNTHETIC-NO-MATCH-48921','all',False)
    assert view['status'] == 'current' and view['matched_count'] == 0
    assert view['total_reference_count'] > 0 and view['items'] == []
    with patch('core.ndsri_catalogue.search_ndsri_catalogue', side_effect=ValueError('Synthetic unavailable source')):
        unavailable = build_ndsri_catalogue_visuals()
    assert unavailable['status'] == 'unavailable' and unavailable['matched_count'] is None


def test_fresh_graph_preview_ignores_forged_derived_display_items_and_preserves_originals():
    snapshot = _snapshot(); identifier = snapshot['items'][0]['id']
    expected = deepcopy(snapshot['items'][0])
    snapshot['items'][0].update(name='Forged name',api_parent='Inferred API',smiles='CCO',ai_ng_day=12345)
    original = deepcopy(snapshot)
    with _no_execution():
        record, molecule, audit = resolve_catalogue_graph(snapshot,identifier)
    assert record['name'] == expected['name'] and record['ai_ng_day'] == expected['ai_ng_day']
    assert record.get('api_parent') == expected.get('api_parent')
    assert audit['canonical_smiles'] == expected['canonical_smiles'] == Chem.MolToSmiles(molecule,isomericSmiles=True)
    assert snapshot == original
    svg = render_molecule_svg(molecule,width=620,height=300)
    assert 'Isomeric SMILES: '+expected['canonical_smiles'] in svg
    assert 'No atom highlights' in svg


@pytest.mark.parametrize('damage', ['fingerprint','schema','foreign_id','outside_filter'])
def test_stale_or_out_of_scope_selection_cannot_apply_a_record(damage):
    snapshot = _snapshot(); identifier = snapshot['items'][0]['id']
    if damage=='fingerprint': snapshot['catalogue_fingerprint']='stale'
    if damage=='schema': snapshot['schema']='foreign'
    if damage=='foreign_id': identifier='foreign-record'
    if damage=='outside_filter': snapshot['query']['jurisdiction']='EMA'
    assert resolve_catalogue_graph(snapshot,identifier) == (None,None,None)


@pytest.mark.parametrize('damage', ['canonical_smiles','graph_fingerprint','source_url','jurisdiction'])
def test_even_a_claimed_resolved_record_needs_exact_graph_and_authority_binding(damage):
    snapshot = _snapshot(); row = deepcopy(snapshot['items'][0])
    row[damage] = 'CCO' if damage=='canonical_smiles' else 'http://example.invalid' if damage=='source_url' else 'foreign'
    with patch('core.ndsri_catalogue.resolve_ndsri_selection', return_value=row):
        assert resolve_catalogue_graph(snapshot,row['id']) == (None,None,None)


def test_missing_official_api_relation_is_not_inferred_from_substance_name():
    view = build_ndsri_catalogue_visuals('62-75-9','FDA',False,locale='en')
    assert not view['items'][0].get('api_parent')
    assert catalogue_table(view).iloc[0]['Related API · recorded'] == 'Not recorded'
    record,_,_ = resolve_catalogue_graph(view['snapshot'],view['selectable_ids'][0])
    assert 'No separate relationship recorded' in catalogue_record_html(record,locale='en')


def test_html_escapes_source_names_and_only_decorative_edges_can_animate():
    row = deepcopy(_snapshot()['items'][0]); row['name']='<script>source-name</script>'
    enabled = catalogue_record_html(row,locale='en',enabled=True)
    disabled = catalogue_record_html(row,locale='en',enabled=False)
    assert '<script>' not in enabled and '&lt;script&gt;' in enabled
    assert 'data-motion-enabled="true"' in enabled and 'data-motion-enabled="false"' in disabled
    style = catalogue_hero_html('en')
    assert 'prefers-reduced-motion:reduce' in style and 'animation:none!important' in style
    assert '.tg-ndsri-record::after' in style and 'infinite' not in style


@pytest.mark.parametrize('locale', ['ko','en'])
def test_browsing_preserves_analysis_and_only_explicit_click_returns_a_record(locale):
    app = _app(locale)
    assert app.session_state['chosen'] is None
    assert app.session_state['smiles'] == 'CCO'
    assert app.session_state['results'] == {'sentinel':'Existing analysis must remain unchanged'}
    assert any(metric.value.endswith(' ng/day') for metric in app.metric)
    assert not app.success and not app.get('progress')
    assert 'Isomeric SMILES: CN(C)N=O' in '\n'.join(item.value for item in app.markdown)
    with _no_execution():
        app.selectbox(key='ndsri_catalogue_jurisdiction').set_value('FDA').run(timeout=40)
    assert not app.exception and app.session_state['chosen'] is None
    with _no_execution():
        app.button(key='ndsri_catalogue_apply').click().run(timeout=40)
    assert not app.exception
    chosen = app.session_state['chosen']
    assert chosen['cas'] == '62-75-9' and chosen['jurisdiction'] == 'FDA'
    assert chosen['canonical_smiles'] == 'CN(C)N=O' and chosen['catalogue_fingerprint']
    assert app.session_state['smiles'] == 'CCO'
    assert app.session_state['results'] == {'sentinel':'Existing analysis must remain unchanged'}


def test_apply_rechecks_fresh_binding_and_rejects_source_change_after_preview():
    from core.ndsri_catalogue import resolve_ndsri_selection
    app = _app()
    snapshot = search_ndsri_catalogue('62-75-9','all',False)
    identifier = snapshot['items'][0]['id']
    record = resolve_ndsri_selection(snapshot,identifier)
    with _no_execution(),patch('core.ndsri_catalogue.resolve_ndsri_selection',side_effect=[record,None]) as resolver:
        app.button(key='ndsri_catalogue_apply').click().run(timeout=40)
    assert not app.exception and resolver.call_count == 2
    assert app.session_state['chosen'] is None
    assert any('catalogue changed' in item.value.lower() for item in app.warning)
    assert app.session_state['results'] == {'sentinel':'Existing analysis must remain unchanged'}


def test_returned_view_items_are_detached_from_the_fresh_catalogue():
    view = build_ndsri_catalogue_visuals('62-75-9','FDA',False)
    original = deepcopy(_snapshot())
    view['items'][0]['ai_ng_day'] = 12345
    view['snapshot']['items'][0]['name'] = 'Forged copied name'
    assert _snapshot() == original


def test_korean_english_cycles_keep_native_values_and_survive_the_next_widget_rerun():
    app = _app('en')
    for locale in ('ko','en','ko','en'):
        app.session_state['ui_language'] = locale
        with _no_execution():
            app.run(timeout=40)
            assert not app.exception
            app.text_input(key='ndsri_catalogue_query').set_value('62-75-9').run(timeout=40)
        assert not app.exception
        assert app.selectbox(key='ndsri_catalogue_jurisdiction').value == 'all'
        assert app.session_state['chosen'] is None
    with _no_execution():
        app.selectbox(key='ndsri_catalogue_jurisdiction').set_value('FDA').run(timeout=40)
        app.run(timeout=40)
    assert not app.exception and app.selectbox(key='ndsri_catalogue_jurisdiction').value == 'FDA'


def test_actual_ndsri_corpus_has_bounded_alphabetical_pages_and_official_api_values():
    view = build_ndsri_catalogue_visuals('', 'all', True, locale='en')
    source = search_ndsri_catalogue('', 'all', True)
    assert view['status'] == 'current' and view['ndsri_compound_count'] > 6
    assert view['matched_count'] == source['ndsri_reference_count'] > 25
    assert view['displayed_count'] == len(view['items']) == 25 and view['truncated'] is True
    assert all(row['group'] == 'ndsri' for row in view['items'])
    assert [row['name'].casefold() for row in view['items']] == sorted(row['name'].casefold() for row in view['items'])
    frame = catalogue_table(view)
    assert frame['Related API · recorded'].tolist() == [row.get('api_parent') or 'Not recorded' for row in view['items']]


def test_actual_api_query_previews_and_explicitly_selects_an_ndsri_without_running_analysis():
    app = _app(query='mitapivat', include_small=False)
    assert app.session_state['chosen'] is None
    assert app.toggle(key='ndsri_catalogue_only').value is True
    assert 'mitapivat' in '\n'.join(item.proto.body for item in app.get('html')).casefold()
    assert 'NDSRI' in app.button(key='ndsri_catalogue_apply').label
    assert any(metric.value == '400 ng/day' for metric in app.metric)
    with _no_execution():
        app.selectbox(key='ndsri_catalogue_jurisdiction').set_value('FDA').run(timeout=40)
        app.button(key='ndsri_catalogue_apply').click().run(timeout=40)
    assert not app.exception
    row = app.session_state['chosen']
    assert row['group'] == 'ndsri' and row['api_parent'].casefold() == 'mitapivat'
    assert row['jurisdiction'] == 'FDA' and row['ai_ng_day'] == 400
    assert app.session_state['smiles'] == 'CCO'
    assert app.session_state['results'] == {'sentinel':'Existing analysis must remain unchanged'}
