"""Offline, source-bound exports of the existing NDSRI comparison chart.

Display values never supply the scientific record. Current core and visual
models are recomputed before bytes are released. These checks establish
software/source reproducibility, not biological or regulatory validation.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from threading import RLock

SCHEMA = "ndsri-export-snapshot.v1"
VERSION = "ndsri-export.2026-12-31.v1"
PNG_SCHEMA = "ndsri-comparison-png.v1"
FONT_FAMILY = "Noto Sans KR"
DEFAULT_FONT_PATH = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "NotoSansKR-Regular.ttf"
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 12 * 1024 * 1024
MAX_PNG_BYTES = 32 * 1024 * 1024
MAX_IMAGE_PIXELS = 32_000_000
MAX_IMAGE_DIMENSION = 8192
_FONT_LOCK = RLock()


class NdsriExportError(ValueError):
    """A bounded export could not be verified or rendered."""


def _json(value, maximum=MAX_SNAPSHOT_BYTES):
    try:
        value = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise NdsriExportError("Export inputs must contain finite JSON data.") from exc
    if len(value.encode("utf-8")) > maximum:
        raise NdsriExportError("Export input exceeds the bounded snapshot size.")
    return value


def _sha(value):
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def _policies():
    from .intake_review import VERSION as intake_version
    from .ndsri_comparison import VERSION as comparison_version
    from .qsar import GENOTOX_REVIEW_VERSION, SCREENING_RULESET_VERSION
    from .structure import PARSER_POLICY_VERSION
    return {"comparison": comparison_version, "genotox_review": GENOTOX_REVIEW_VERSION,
            "screening_ruleset": SCREENING_RULESET_VERSION, "parser_policy": PARSER_POLICY_VERSION,
            "intake_review": intake_version, "export": VERSION}


@dataclass(frozen=True, slots=True)
class NdsriExportSnapshot:
    """Immutable JSON values; validators rebuild scientific values from inputs."""
    schema: str
    version: str
    request_json: str
    comparison_json: str
    visual_json: str
    metadata_json: str
    package_json: str = field(repr=False)
    fingerprint: str

    @property
    def metadata(self):
        return json.loads(self.metadata_json)


def _source_is_current(fingerprint, policy_versions):
    from .intake_review import load_intake_catalogue
    source = load_intake_catalogue()
    if (source.get("status") != "current" or source.get("fingerprint") != fingerprint
            or _policies() != policy_versions):
        raise NdsriExportError("Source snapshot or scientific policy changed; refresh the comparison.")


def _focused(view, graph_ids):
    order = view.get("graph_order")
    if not isinstance(order, list) or not order or len(order) != len(set(order)):
        raise NdsriExportError("There are no verified graphs to export.")
    if graph_ids is None:
        from presentation.ndsri_comparison import _focus_defaults
        graph_ids = _focus_defaults(view)
    if (not isinstance(graph_ids, (tuple, list)) or not 1 <= len(graph_ids) <= 12
            or any(not isinstance(fp, str) or not re.fullmatch(r"[0-9a-f]{64}", fp) for fp in graph_ids)
            or len(graph_ids) != len(set(graph_ids)) or not set(graph_ids).issubset(order)):
        raise NdsriExportError("Select one to twelve unique graphs from the current comparison.")
    return [fp for fp in order if fp in graph_ids]


def _review_request(comparison, package):
    if comparison.get("current_review", {}).get("status") != "current" or not isinstance(package, dict):
        return None
    from .intake_review import replay_intake_review
    review = replay_intake_review(package.get("assessment"), package.get("intake_classification_review"))
    context = comparison["current_review"]
    request = review.get("request", {})
    if (review.get("status") != "current" or review.get("catalogue_fingerprint") != comparison["catalogue_fingerprint"]
            or request.get("jurisdiction") != context.get("jurisdiction")
            or request.get("input_binding", {}).get("graph_fingerprint") != context.get("graph_fingerprint")):
        raise NdsriExportError("The linked user review could not be replayed.")
    return request


def build_ndsri_export_snapshot(query="", jurisdiction="all", *, current_package=None,
                                locale="ko", graph_ids=None, limit=50, expected_view=None):
    """Freeze query/focus/review and compare the complete displayed view fresh.

    ``expected_view`` is the current UI model. It never supplies AI, alerts,
    evidence or class values; changed counts/truncation also invalidate export.
    """
    if (not isinstance(query, str) or len(query) > 120 or jurisdiction not in ("all", "FDA", "EMA")
            or locale not in ("ko", "en") or type(limit) is not int or not 1 <= limit <= 50):
        raise NdsriExportError("Invalid comparison export filters.")
    if current_package is not None and not isinstance(current_package, Mapping):
        raise NdsriExportError("The current review package must be a mapping.")
    package_json = _json(dict(current_package) if current_package is not None else None, MAX_PACKAGE_BYTES)
    package = json.loads(package_json)
    from .ndsri_comparison import build_ndsri_comparison
    from presentation.ndsri_comparison import build_ndsri_comparison_visuals
    comparison = build_ndsri_comparison(query, jurisdiction, current_package=package, limit=limit)
    view = build_ndsri_comparison_visuals(query, jurisdiction, current_package=package, locale=locale, limit=limit)
    if (comparison.get("status") != "current" or view.get("status") != "current"
            or not comparison.get("catalogue_fingerprint")
            or view.get("catalogue_fingerprint") != comparison["catalogue_fingerprint"]
            or any(view.get(key) != comparison.get(key) for key in
                   ("total_reference_count", "total_compound_count", "matched_count", "displayed_count", "displayed_compound_count", "truncated"))):
        raise NdsriExportError("A source-current comparison is required for export.")
    if expected_view is not None and (not isinstance(expected_view, Mapping) or _json(dict(expected_view)) != _json(view)):
        raise NdsriExportError("The displayed comparison changed; refresh before exporting.")
    focus = _focused(view, graph_ids)
    rows = [r for r in comparison["records"] if r["graph_fingerprint"] in focus]
    policies = _policies()
    request = {"query": query, "jurisdiction": jurisdiction, "locale": locale, "limit": limit, "graph_ids": focus}
    request_json, comparison_json, visual_json = _json(request), _json(comparison), _json(view)
    fingerprint = _sha(_json([SCHEMA, VERSION, request_json, comparison_json, visual_json, _sha(package_json), policies]))
    metadata = {"schema": SCHEMA, "version": VERSION, "snapshot_fingerprint": fingerprint,
        "catalogue_fingerprint": comparison["catalogue_fingerprint"], "catalogue_version": comparison["catalogue_version"],
        "snapshot_date": comparison["snapshot_date"], "query": query, "jurisdiction": jurisdiction, "locale": locale, "limit": limit,
        "focus_graph_ids": focus, "focus_graph_count": len(focus), "focus_reference_count": len(rows),
        **{k: comparison[k] for k in ("total_reference_count", "total_compound_count", "matched_count", "displayed_count", "displayed_compound_count", "truncated")},
        "policy_versions": policies, "current_review": comparison["current_review"],
        "current_package_fingerprint": _sha(package_json) if package is not None else None,
        "selected_reference_ids": [r["id"] for r in rows],
        "selected_compounds": [{k: c[k] for k in ("graph_id", "name", "api_parent", "axis_label")} for c in view["compounds"] if c["graph_id"] in focus],
        "selected_sources": [{k: r.get(k) for k in ("id", "name", "jurisdiction", "source_url", "source_section", "source_date", "retrieved_on", "basis", "ai_ng_day", "ai_reference_status", "potency_category")} for r in rows],
        "axis_labels_abbreviated": True, "scope": comparison["scope"], "limitations": comparison["limitations"]}
    _source_is_current(comparison["catalogue_fingerprint"], policies)
    return NdsriExportSnapshot(SCHEMA, VERSION, request_json, comparison_json, visual_json,
                              _json(metadata), package_json, fingerprint)


def validate_ndsri_export_snapshot(snapshot):
    """Return detached authoritative data only after a full current replay."""
    if not isinstance(snapshot, NdsriExportSnapshot) or snapshot.schema != SCHEMA or snapshot.version != VERSION:
        raise NdsriExportError("Unsupported NDSRI export snapshot.")
    try:
        for value, bound in ((snapshot.request_json, MAX_SNAPSHOT_BYTES), (snapshot.comparison_json, MAX_SNAPSHOT_BYTES),
                             (snapshot.visual_json, MAX_SNAPSHOT_BYTES), (snapshot.metadata_json, MAX_SNAPSHOT_BYTES),
                             (snapshot.package_json, MAX_PACKAGE_BYTES)):
            if not isinstance(value, str) or len(value.encode("utf-8")) > bound:
                raise NdsriExportError("Invalid or oversized export snapshot.")
        request = json.loads(snapshot.request_json)
        package = json.loads(snapshot.package_json)
        fresh = build_ndsri_export_snapshot(request["query"], request["jurisdiction"], current_package=package,
            locale=request["locale"], graph_ids=request["graph_ids"], limit=request["limit"],
            expected_view=json.loads(snapshot.visual_json))
    except NdsriExportError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise NdsriExportError("Malformed NDSRI export snapshot.") from exc
    if fresh != snapshot:
        raise NdsriExportError("Export snapshot changed or contains unverified values; refresh the comparison.")
    comparison = json.loads(fresh.comparison_json)
    return {"comparison": comparison, "view": json.loads(fresh.visual_json),
            "graph_ids": json.loads(fresh.request_json)["graph_ids"], "metadata": json.loads(fresh.metadata_json),
            "review_request": _review_request(comparison, package)}


def _font(font_path):
    path = Path(font_path) if font_path is not None else DEFAULT_FONT_PATH
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise NdsriExportError("The bundled Korean/English export font is unavailable.") from exc
    if not 1000 <= len(payload) <= 32 * 1024 * 1024 or payload[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"ttcf"):
        raise NdsriExportError("The export font could not be verified.")
    return str(path.resolve()), _sha(payload)


def _chart_spec(data):
    from presentation.ndsri_comparison import comparison_dashboard_chart
    chart = comparison_dashboard_chart(data["view"], data["graph_ids"])
    if chart is None:
        raise NdsriExportError("No complete comparison chart is available.")
    spec = chart.to_dict()
    metadata = data["metadata"]
    ko = metadata["locale"] == "ko"
    spec.setdefault("config", {})["font"] = FONT_FAMILY
    # Automatic canvas bounds retain panels, Candidate/Final, labels and legends.
    spec["padding"] = 20
    spec["background"] = "white"
    spec["title"] = {"text": "NDSRI 비교 · 구조 경고 / 기관별 AI / ICH M7 근거" if ko else "NDSRI comparison · structural alerts / authority AI / ICH M7 evidence",
        "subtitle": [
            (("출처 기준일: " if ko else "Source snapshot: ") + str(metadata["snapshot_date"]) + " · " +
             (f"선택 {metadata['focus_graph_count']}개 구조 / {metadata['focus_reference_count']}개 기관 기록" if ko else f"Selected {metadata['focus_graph_count']} graphs / {metadata['focus_reference_count']} authority records")),
            ("기관별 평생 AI 참고값 · 단위 ng/day · 최종 분류/채택 AI 미결정" if ko else "Authority-specific lifetime references · ng/day · final class / adopted AI unassigned"),
            "Source SHA-256: " + metadata["catalogue_fingerprint"],
            ("생물학적 예측력·규제 승인 검증이 아닌 소프트웨어/출처 재현 자료" if ko else "Software/source reproducibility evidence; not biological predictive validation or regulatory acceptance")],
        "anchor": "start", "font": FONT_FAMILY, "fontSize": 17,
        "subtitleFont": FONT_FAMILY, "subtitleFontSize": 10, "subtitleColor": "#526c79", "offset": 18}
    # An official source_url is a tooltip string; resource `url` is prohibited.
    def inspect(value):
        if isinstance(value, dict):
            if "url" in value:
                raise NdsriExportError("External resources are not allowed in chart exports.")
            for item in value.values():
                inspect(item)
        elif isinstance(value, list):
            for item in value:
                inspect(item)
    inspect(spec)
    _json(spec)
    return spec


@lru_cache(maxsize=4)
def _render_png_cached(spec_json, metadata_json, scale, font_path, font_fingerprint, renderer_version, vl_version):
    import vl_convert as vlc
    from PIL import Image, PngImagePlugin
    try:
        # Font registration is process-global; serialize discovery and rendering.
        with _FONT_LOCK:
            vlc.register_font_directory(str(Path(font_path).parent))
            raw = bytes(vlc.vegalite_to_png(json.loads(spec_json), vl_version=vl_version,
                scale=scale, ppi=72, show_warnings=False, allowed_base_urls=[]))
        if len(raw) > MAX_PNG_BYTES or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise NdsriExportError("The renderer did not return a bounded PNG image.")
        with Image.open(BytesIO(raw)) as image:
            width, height = image.size
            if (not 200 <= width <= MAX_IMAGE_DIMENSION or not 100 <= height <= MAX_IMAGE_DIMENSION
                    or width * height > MAX_IMAGE_PIXELS):
                raise NdsriExportError("The chart image exceeds supported dimensions.")
            image.load()
            info = PngImagePlugin.PngInfo()
            info.add_text("Title", "ToxiScope NDSRI comparison")
            info.add_itxt("ToxiScope.NDSRI.Export", metadata_json)
            output = BytesIO()
            image.save(output, format="PNG", pnginfo=info, compress_level=6)
            result = output.getvalue()
        if len(result) > MAX_PNG_BYTES:
            raise NdsriExportError("The chart PNG exceeds the supported file size.")
        return result, width, height
    except NdsriExportError:
        raise
    except Exception as exc:
        raise NdsriExportError("The offline chart renderer could not create a verified PNG.") from exc


def render_ndsri_comparison_png(snapshot, scale=2, *, font_path=None):
    """Render the same Vega-Lite panels; return bytes and detached metadata."""
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or scale not in (1, 2, 3):
        raise NdsriExportError("PNG scale must be 1, 2 or 3.")
    data = validate_ndsri_export_snapshot(snapshot)
    path, font_fingerprint = _font(font_path)
    try:
        import vl_convert as vlc
        from importlib.metadata import version
        renderer_version = version("vl-convert-python")
        supported = vlc.get_vegalite_versions()
    except (ImportError, ValueError) as exc:
        raise NdsriExportError("The offline PNG renderer is unavailable.") from exc
    spec = _chart_spec(data)
    major = re.search(r"/v(\d+)(?:\.\d+)*\.json$", spec.get("$schema", ""))
    candidates = [v for v in supported if major and v.split(".")[0] == major.group(1)]
    if not candidates:
        raise NdsriExportError("The installed renderer does not support the current chart schema.")
    compiler = max(candidates, key=lambda v: tuple(int(x) for x in v.split(".")))
    spec_json = _json(spec)
    metadata = {**data["metadata"], "image_schema": PNG_SCHEMA, "renderer": "vl-convert-python",
        "renderer_version": renderer_version, "vegalite_version": compiler, "font_family": FONT_FAMILY,
        "font_fingerprint": font_fingerprint, "scale": scale, "chart_spec_fingerprint": _sha(spec_json)}
    raw, width, height = _render_png_cached(spec_json, _json(metadata), scale, path, font_fingerprint, renderer_version, compiler)
    _source_is_current(metadata["catalogue_fingerprint"], metadata["policy_versions"])
    return {"data": raw, "mime_type": "image/png", "filename": f"ToxiScope_NDSRI_{metadata['locale']}_{snapshot.fingerprint[:12]}.png",
            "metadata": {**metadata, "width": width, "height": height, "png_fingerprint": _sha(raw)}, "width": width, "height": height}
