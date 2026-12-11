"""Excipient references retain source identity and separate manual review."""
from copy import deepcopy
import hashlib
from io import BytesIO
import unicodedata

import pytest
from pypdf import PdfWriter

from core import excipients


def test_catalogue_has_traceable_bilingual_records_and_unique_identifiers():
    catalogue = excipients.load_catalogue()
    assert catalogue["source"]["year"] == 2009
    assert catalogue["source"]["pages"] == 559
    assert len(catalogue["source"]["sha256"]) == 64
    records = catalogue["records"]
    assert len(records) >= 12
    assert len({record["id"] for record in records}) == len(records)
    for record in records:
        assert record["name_ko"] and record["name_en"]
        assert record["summary"]["ko"] and record["summary"]["en"]
        assert record["grade_note"]["ko"] and record["grade_note"]["en"]
        assert record["functions"] and record["references"]
        for reference in record["references"]:
            if record["reference_basis"] == "historical_book":
                assert 1 <= reference["pdf_page"] <= catalogue["source"]["pages"]
                assert reference["printed_page"] > 0
                assert reference["chapter"]
            else:
                assert reference["kind"] == "external"
                assert reference["url"].startswith("https://")
                assert reference["source_id"]
                assert "pdf_page" not in reference


def test_local_search_handles_korean_unicode_english_alias_and_function():
    records = excipients.load_catalogue()["records"]
    record = next(item for item in records if "lactose" in item["name_en"].lower())
    for query in (record["name_en"].upper(), unicodedata.normalize("NFD", record["name_ko"])):
        assert record["id"] in {item["id"] for item in excipients.search_excipients(query)}
    for locale in ("ko", "en"):
        function = record["functions"][0][locale]
        results = excipients.search_excipients(function=function)
        assert record["id"] in {item["id"] for item in results}
        assert all(any(function == item[locale] for item in result["functions"]) for result in results)
    assert excipients.search_excipients("unknown-excipient-fixture") == []
    assert excipients.search_excipients(function="unknown-function") == []


def test_export_retains_notes_but_omits_pdf_text_and_rechecks_binding():
    catalogue = excipients.load_catalogue()
    record = catalogue["records"][0]
    context = {"api_name": "Synthetic API", "grade": "User-entered grade"}
    export = excipients.build_review_export(
        "PROJECT-A", [record["id"]], context, "원문 검토 필요", {"identity_grade": True},
        {"sha256": "different-file", "page_count": 559, "matches_reference": True,
         "pages": ["Private source text"], "filename": "private.pdf"},
    )
    assert export["project_id"] == "PROJECT-A"
    assert export["reference_records"] == [record]
    assert export["review"]["kind"] == "user_authored_review"
    assert export["review"]["notes"] == "원문 검토 필요"
    assert export["review"]["checklist"]["identity_grade"] is True
    assert export["review"]["checklist"]["quality"] is False
    assert export["uploaded_source"]["matches_reference"] is False
    assert "pages" not in export["uploaded_source"]
    assert "filename" not in export["uploaded_source"]
    context["grade"] = "changed later"
    assert export["review"]["context"]["grade"] == "User-entered grade"
    with pytest.raises(ValueError, match="unknown_excipient"):
        excipients.build_review_export("A", ["unknown"], {}, "", {})


def test_pdf_extraction_requires_exact_hash_to_bind_catalogue_pages(monkeypatch):
    stream = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(stream)
    data = stream.getvalue()
    catalogue = deepcopy(excipients.load_catalogue())
    catalogue["source"]["sha256"] = hashlib.sha256(data).hexdigest()
    catalogue["source"]["pages"] = 1
    monkeypatch.setattr(excipients, "load_catalogue", lambda: catalogue)
    parsed = excipients.extract_source_pdf(data)
    assert parsed["matches_reference"] is True
    assert parsed["pages"] == [""]
    assert parsed["external_requests"] is False
    catalogue["source"]["sha256"] = "other"
    assert excipients.extract_source_pdf(data)["matches_reference"] is False


@pytest.mark.parametrize("data,error", [(b"", "empty_pdf"), (b"not a PDF", "invalid_pdf")])
def test_pdf_invalid_input_is_not_treated_as_missing_evidence(data, error):
    with pytest.raises(ValueError, match=error):
        excipients.extract_source_pdf(data)


def test_pdf_size_limit_applies_before_parsing(monkeypatch):
    monkeypatch.setattr(excipients, "MAX_PDF_BYTES", 5)
    with pytest.raises(ValueError, match="pdf_too_large"):
        excipients.extract_source_pdf(b"%PDF-1.7")


def test_pdf_page_search_preserves_original_text_and_bounds_results():
    pages = ["Original Lactose\nmonohydrate reference", "LACTOSE example", "unrelated"]
    assert excipients.search_pdf_pages(pages, "lactose", limit=1) == [
        {"pdf_page": 1, "text": pages[0]}
    ]
    assert excipients.search_pdf_pages(pages, "lactose monohydrate")[0]["pdf_page"] == 1
    assert excipients.search_pdf_pages(pages, "") == []
    assert excipients.search_pdf_pages(pages, "absent") == []
    assert excipients.search_pdf_pages(pages, "lactose", limit=0) == []


def test_citation_binding_follows_current_catalogue_instead_of_cached_match_flag():
    source = excipients.load_catalogue()["source"]
    parsed = {"sha256": source["sha256"], "page_count": source["pages"], "matches_reference": False}
    assert excipients.source_matches_reference(parsed, source)
    revised = {**source, "sha256": "different-edition"}
    parsed["matches_reference"] = True
    assert not excipients.source_matches_reference(parsed, revised)
    assert not excipients.source_matches_reference({**parsed, "page_count": 1}, source)
    assert not excipients.source_matches_reference(None, source)


def test_cross_referenced_grade_statements_include_their_actual_source_pages():
    records = {record["id"]: record for record in excipients.load_catalogue()["records"]}
    assert any(ref["pdf_page"] == 414 and ref["table"] == "Table 12"
               for ref in records["starch"]["references"])
    assert any(ref["pdf_page"] == 411 and ref["table"] == "Table 11"
               for ref in records["polyvinylpyrrolidone"]["references"])


def _synthetic_pdf(*, page_count=1, password=None, text=None):
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    for _ in range(page_count):
        page = writer.add_blank_page(width=200, height=200)
        if text:
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                     NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
            })
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 10 10 Td ({text}) Tj ET".encode("ascii"))
            page[NameObject("/Contents")] = writer._add_object(stream)
    if password:
        writer.encrypt(password)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize("data,error", [
    (b"%PDF-1.7\ntruncated", "pdf_parse_failed"),
    (_synthetic_pdf(page_count=0), "pdf_page_limit"),
    (_synthetic_pdf(password="validation-fixture"), "encrypted_pdf"),
])
def test_pdf_failure_modes_remain_explicit_and_do_not_bind_source(data, error):
    with pytest.raises(ValueError, match=error):
        excipients.extract_source_pdf(data)


def test_pdf_page_and_text_limits_and_no_ocr_are_enforced(monkeypatch):
    monkeypatch.setattr(excipients, "MAX_PDF_PAGES", 1)
    with pytest.raises(ValueError, match="pdf_page_limit"):
        excipients.extract_source_pdf(_synthetic_pdf(page_count=2))
    blank = excipients.extract_source_pdf(_synthetic_pdf())
    assert blank["pages"] == [""]
    assert blank["matches_reference"] is False
    assert blank["extraction"] == "pypdf-text-no-ocr"
    monkeypatch.setattr(excipients, "MAX_PDF_TEXT", 5)
    with pytest.raises(ValueError, match="pdf_text_limit"):
        excipients.extract_source_pdf(_synthetic_pdf(text="Validation fixture text"))
