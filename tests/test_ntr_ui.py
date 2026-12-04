import hashlib
from pathlib import Path
from streamlit.testing.v1 import AppTest
APP = str(Path(__file__).resolve().parents[1] / 'streamlit_app.py')

def _consent_key(query):
    return 'structure_external_consent:' + hashlib.sha256(('name\0' + query).encode()).hexdigest()

def test_ntr_navigation_evaluate_reset_and_return():
    app = AppTest.from_file(APP).run(timeout=30)
    assert not app.exception
    assert app.checkbox(key=_consent_key('')).value is False
    app.radio(key='workspace').set_value('Toxicity Evidence Review').run()
    assert not app.exception
    next(b for b in app.button if str(b.key).startswith('ntr_evaluate:')).click().run()
    assert not app.exception
    assert any(m.value == 'R0' for m in app.metric)
    app.button(key='ntr_clear').click().run()
    assert not app.exception
    app.radio(key='workspace').set_value('Strategy Dashboard').run()
    assert app.segmented_control(key='analysis_view').value == '구조 신호'
    app.segmented_control(key='analysis_view').set_value('용출 비교').run()
    assert any(b.key == 'be_calculate' for b in app.button)
    app.radio(key='workspace').set_value('Toxicity Evidence Review').run()
    assert not app.exception
    assert len(app.session_state['ntr_docs']) == 0

def test_invalid_manual_input_and_query_consent_reset():
    app = AppTest.from_file(APP).run(timeout=30)
    app.checkbox(key=_consent_key('')).check().run()
    app.text_input(key='structure_search_query').set_value('PRIVATE-NEW').run()
    assert not app.checkbox(key=_consent_key('PRIVATE-NEW')).value
    app.radio(key='workspace').set_value('Toxicity Evidence Review').run()
    next(t for t in app.text_area if str(t.key).startswith('ntr_input:')).set_value('{bad')
    next(b for b in app.button if str(b.key).startswith('ntr_evaluate:')).click().run()
    assert not app.exception
    assert any(e.value.startswith('평가 차단:') for e in app.error)

def test_existing_qsar_be_and_mismatched_context():
    app = AppTest.from_file(APP).run(timeout=30)
    app.text_input(key='compound_name_input').set_value('Synthetic public aspirin')
    app.text_area(key='smiles').set_value('CC(=O)OC1=CC=CC=C1C(=O)O')
    app.button(key='sar_run_assessment').click().run()
    assert not app.exception
    assert app.session_state['evidence_package']['assessment']
    app.segmented_control(key='analysis_view').set_value('용출 비교').run()
    app.button(key='be_calculate').click().run()
    assert not app.exception
    assert app.session_state['be_result'].f2 > 50
    app.radio(key='workspace').set_value('Toxicity Evidence Review').run()
    app.text_input(key='ntr_compound_name').set_value('Different project').run()
    assert any('구조 맥락을 제외했습니다' in w.value for w in app.warning)
    assert not app.exception
