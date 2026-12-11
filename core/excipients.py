"""Source-linked excipient references and user-authored review records.

The catalogue combines historical book summaries and sourced material profiles.
Neither a reference hit nor a
completed checklist establishes compatibility, a permitted dose or safety.
Uploaded source files are parsed on the app server without external requests.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path
import unicodedata

from .excipient_materials import SCHEMA as MATERIAL_SCHEMA, load_material_profiles, profile_fingerprint

MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 1000
MAX_PDF_TEXT = 8_000_000
CATALOGUE_PATH = Path(__file__).parent / "data" / "excipients_gibson_2009.json"
REVIEW_SCHEMA = "excipient-source-review.v1"

CHECKLIST = {
    "identity_grade": {"ko": "명칭·등급·공급사 자료 확인", "en": "Review identity, grade and supplier documentation"},
    "route_form": {"ko": "투여경로·제형·사용 목적 확인", "en": "Review route, dosage form and intended function"},
    "compatibility": {"ko": "API·다른 부형제와의 배합 조건 검토", "en": "Review compatibility conditions with the API and other excipients"},
    "quality": {"ko": "규격·불순물·수분 등 품질 자료 검토", "en": "Review specifications, impurities, moisture and other quality data"},
    "regulatory": {"ko": "현재 규제·약전 자료와 사용 맥락 확인", "en": "Check current regulatory and compendial sources in context"},
    "study_plan": {"ko": "필요한 배합·안정성 시험 계획 검토", "en": "Review the required compatibility and stability study plan"},
}


def load_catalogue() -> dict:
    """Read fresh source data so deployments cannot retain an older snapshot."""
    catalogue = json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
    profiles = load_material_profiles()
    for record in catalogue["records"]:
        record["reference_basis"] = "historical_book"
    historical_ids = {record["id"] for record in catalogue["records"]}
    for identifier, profile in profiles.items():
        if identifier in historical_ids:
            continue
        metadata = deepcopy(profile.get("catalogue"))
        if not metadata:
            raise ValueError(f"Missing catalogue metadata: {identifier}")
        metadata["id"] = identifier
        metadata["reference_basis"] = "external_material_sources"
        metadata["review_points"] = metadata.pop("formulation_notes")
        metadata["references"] = [
            {"kind": "external", "source_id": source["id"], "title": source["title"],
             "url": source["url"], "accessed": source["accessed"]}
            for source in profile["sources"]
        ]
        catalogue["records"].append(metadata)
    identifiers = {record["id"] for record in catalogue["records"]}
    if set(profiles) != identifiers:
        raise ValueError("Material-profile coverage does not match the excipient catalogue")
    catalogue["material_profile_schema"] = MATERIAL_SCHEMA
    for record in catalogue["records"]:
        record["material_profile"] = profiles[record["id"]]
        record["material_profile_fingerprint"] = profile_fingerprint(record["material_profile"])
    return catalogue


def source_matches_reference(source_info: dict | None, source: dict | None = None) -> bool:
    """Bind a parsed file to the current catalogue, never a cached match flag."""
    if not isinstance(source_info, dict):
        return False
    reference = source if source is not None else load_catalogue()["source"]
    return bool(
        source_info.get("sha256") == reference["sha256"]
        and source_info.get("page_count") == reference["pages"]
    )


def _normalise(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _translations(value: dict) -> list[str]:
    return [value[locale] for locale in ("ko", "en") if isinstance(value.get(locale), str)]


def search_excipients(query: str = "", function: str = "") -> list[dict]:
    """Search authored names, aliases and descriptive reference fields locally."""
    terms = _normalise(query).split()
    selected_function = _normalise(function)
    matches = []
    for record in load_catalogue()["records"]:
        functions = [value for item in record["functions"] for value in _translations(item)]
        if selected_function and selected_function not in {_normalise(value) for value in functions}:
            continue
        searchable = [record["name_ko"], record["name_en"], *record["aliases"], *functions]
        searchable += _translations(record["summary"])
        searchable += [value for item in record["dosage_forms"] for value in _translations(item)]
        profile = record["material_profile"]
        for variant in profile["identity_variants"]:
            searchable += _translations(variant["name"]) + [variant["formula"]]
        for item in profile["physicochemical"]:
            searchable += _translations(item["property"]) + _translations(item["value"])
        for item in profile["vulnerabilities"]:
            searchable += _translations(item["effect"])
        haystack = _normalise(" ".join(searchable))
        if all(term in haystack for term in terms):
            matches.append(record)
    return matches


def extract_source_pdf(data: bytes) -> dict:
    """Extract a bounded PDF and identify an exact match to the cited edition.

    Page references in the catalogue can only be bound to an exact file match.
    An unrelated or revised PDF remains independently searchable.
    """
    from pypdf import PdfReader

    if not isinstance(data, bytes) or not data:
        raise ValueError("empty_pdf")
    if len(data) > MAX_PDF_BYTES:
        raise ValueError("pdf_too_large")
    if not data.lstrip().startswith(b"%PDF-"):
        raise ValueError("invalid_pdf")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("encrypted_pdf")
        count = len(reader.pages)
        if not 0 < count <= MAX_PDF_PAGES:
            raise ValueError("pdf_page_limit")
        pages, total = [], 0
        for page in reader.pages:
            content = page.extract_text() or ""
            total += len(content)
            if total > MAX_PDF_TEXT:
                raise ValueError("pdf_text_limit")
            pages.append(content)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("pdf_parse_failed") from exc
    digest = hashlib.sha256(data).hexdigest()
    source = load_catalogue()["source"]
    return {
        "sha256": digest,
        "page_count": count,
        "matches_reference": source_matches_reference({"sha256": digest, "page_count": count}, source),
        "pages": pages,
        "extraction": "pypdf-text-no-ocr",
        "external_requests": False,
    }


def search_pdf_pages(pages: list[str], query: str, limit: int = 25) -> list[dict]:
    """Return bounded source excerpts; a zero hit is not absence of evidence."""
    terms = _normalise(query).split()
    if not terms:
        return []
    limit = max(0, min(int(limit), MAX_PDF_PAGES))
    matches = []
    for number, text in enumerate(pages, start=1):
        if len(matches) >= limit:
            break
        normalised = _normalise(text)
        if all(term in normalised for term in terms):
            # Keep the excerpt readable and near the first hit. Text is original,
            # while matching tolerates Unicode and whitespace differences.
            folded = unicodedata.normalize("NFKC", text).casefold()
            position = max(0, folded.find(terms[0]) - 160)
            matches.append({"pdf_page": number, "text": text[position:position + 1400]})
    return matches


def build_review_export(project_id: str, excipient_ids: list[str], context: dict,
                        notes: str, checks: dict, source_info: dict | None = None) -> dict:
    """Preserve reference facts separately from user-entered review statements."""
    catalogue = load_catalogue()
    requested = list(dict.fromkeys(excipient_ids))
    by_id = {record["id"]: record for record in catalogue["records"]}
    if not requested or any(identifier not in by_id for identifier in requested):
        raise ValueError("unknown_excipient")
    source_binding = None
    if source_info is not None:
        # Raw textbook text does not belong in a portable review export.
        source_binding = {key: deepcopy(source_info[key]) for key in
                          ("sha256", "page_count", "extraction", "external_requests") if key in source_info}
        source_binding["matches_reference"] = source_matches_reference(source_info, catalogue["source"])
    return {
        "schema": REVIEW_SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "project_id": str(project_id),
        "source": deepcopy(catalogue["source"]),
        "source_scope": {
            "meaning": "The source field and uploaded PDF match identify the historical book only; external material records retain their own sources.",
            "book_reference_record_ids": [identifier for identifier in requested
                                          if by_id[identifier]["reference_basis"] == "historical_book"],
        },
        "material_profile_schema": catalogue["material_profile_schema"],
        "reference_records": [deepcopy(by_id[identifier]) for identifier in requested],
        "review": {
            "kind": "user_authored_review",
            "context": deepcopy(context),
            "notes": str(notes),
            "checklist": {key: checks.get(key) is True for key in CHECKLIST},
            "checklist_meaning": "User-recorded review actions; not scientific validation or approval.",
        },
        "uploaded_source": source_binding,
        "limitations": [
            "Curated historical book summaries and source-linked material profiles are not a complete grade-specific monograph database.",
            "Grade, route, formulation, exposure and experimental conditions require case-specific review.",
            "No compatibility verdict, permitted dose, safety assessment or regulatory acceptance is established.",
            "FDA IID maximum potency and maximum daily exposure are distinct records, not permitted-dose limits.",
        ],
    }
