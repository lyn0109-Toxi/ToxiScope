"""Chart controls use the assessment snapshot and preserve exported evidence."""
from copy import deepcopy
import json
from unittest.mock import patch

import pyarrow as pa

from test_language_ui import _download_capture, _named_assessment


FILES = (
    "toxiguard-evidence.json", "toxiguard-review.txt",
    "toxiguard-structure-review.json", "impurity-evidence-inventory.json",
)


def _property_chart(app):
    charts = [*app.get("vega_lite_chart"), *app.get("arrow_vega_lite_chart")]
    matches = [item for item in charts if item.proto.alt.startswith(
        ("구조 기반 계산 물성 비교", "Graph-derived property comparison"))]
    assert len(matches) == 1
    return matches[0]


def _data(chart):
    return {
        item.name: pa.ipc.open_stream(item.data.data).read_all().to_pandas().to_json(
            orient="split", force_ascii=False, double_precision=15)
        for item in chart.proto.datasets
    }


def test_chart_metric_locale_and_pending_input_edits_preserve_snapshot_and_exact_exports(monkeypatch):
    downloads = _download_capture(monkeypatch)
    with patch("requests.sessions.Session.request", side_effect=AssertionError("Charts must stay local")) as network:
        app = _named_assessment()
        scientific_keys = ("results", "evidence_package", "structure_review_export",
                           "impurity_inventory_export", "pharmacopoeial_review_export")
        scientific = {key: deepcopy(app.session_state[key]) for key in scientific_keys}
        payloads = {name: downloads[name] for name in FILES}
        assert _property_chart(app).proto.alt
        app.selectbox(key="sar-properties:metric").set_value("logp").run(timeout=45)
        assert not app.exception and "logp" in _property_chart(app).proto.alt
        chosen = list(app.multiselect(key="sar-properties:compounds").value)
        assert chosen  # The public acetaminophen example supplies reference graphs.
        app.multiselect(key="sar-properties:compounds").set_value(chosen[:2]).run(timeout=45)
        assert not app.exception
        for locale in ("en", "ko"):
            app.radio(key="ui_language").set_value(locale).run(timeout=45)
            assert not app.exception
            assert app.selectbox(key="sar-properties:metric").value == "logp"
            assert app.multiselect(key="sar-properties:compounds").value == chosen[:2]
            assert {key: app.session_state[key] for key in scientific_keys} == scientific
            assert {name: downloads[name] for name in FILES} == payloads
            spec = json.loads(_property_chart(app).proto.spec)
            assert "http://" not in json.dumps(spec.get("data", {}))

        before = _data(_property_chart(app))
        app.text_input(key="compound_name_input").set_value("Pending different compound")
        app.text_area(key="smiles").set_value("CCO").run(timeout=45)
        assert not app.exception
        assert any("마지막 분석 스냅샷" in item.value for item in app.warning)
        assert _data(_property_chart(app)) == before
        assert app.session_state["results"] == scientific["results"]
        assert app.session_state["evidence_package"] == scientific["evidence_package"]
        assert app.session_state["impurity_inventory_export"] == scientific["impurity_inventory_export"]
        assert {name: downloads[name] for name in FILES} == payloads
        assert network.call_count == 0
