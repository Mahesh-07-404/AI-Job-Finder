from io import BytesIO
from zipfile import ZipFile

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from sdk.storage.adapters.supabase import DOCX, PDF
from sdk.storage.processing import DocumentProcessingError, process_document


def test_docx_locator_and_reject_declarations() -> None:
    def docx(xml: str) -> bytes:
        data = BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", xml)
        return data.getvalue()

    word = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    valid = docx(
        word + "<w:body><w:p><w:r><w:t>Research</w:t></w:r></w:p></w:body></w:document>"
    )
    result = process_document(valid, DOCX, max_bytes=10000, max_pages=5)
    assert result.sections[0].locator == "docx:paragraph:1:offset:0"
    assert result.sections[0].text == "Research"
    with pytest.raises(DocumentProcessingError):
        process_document(
            docx("<!DOCTYPE document>" + word + "</w:document>"),
            DOCX,
            max_bytes=10000,
            max_pages=5,
        )


def test_pdf_page_bound_and_no_text_status() -> None:
    data = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_blank_page(width=100, height=100)
    writer.write(data)
    result = process_document(data.getvalue(), PDF, max_bytes=10000, max_pages=1)
    assert result.page_count == 2 and not result.sections
    assert len(result.limitations) == 2


@pytest.mark.parametrize(
    ("kind", "content", "locator"),
    [
        ("text/plain", b"Hello", "text:line:1"),
        ("text/markdown", b"# Heading", "text:line:1"),
        ("application/json", b'{"field":true}', "json:/"),
        ("text/csv", b"col,another", "csv:row:1"),
    ],
)
def test_structured_text(kind: str, content: bytes, locator: str) -> None:
    result = process_document(content, kind, max_bytes=1000, max_pages=1)
    assert result.sections[0].locator.startswith(locator)


def test_text_pdf_locator() -> None:
    data = BytesIO()
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {
                    NameObject("/F1"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Font"),
                            NameObject("/Subtype"): NameObject("/Type1"),
                            NameObject("/BaseFont"): NameObject("/Helvetica"),
                        }
                    ),
                }
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 100 Td (Fictional policy) Tj ET")
    page[NameObject("/Contents")] = stream
    writer.write(data)
    result = process_document(data.getvalue(), PDF, max_bytes=10000, max_pages=2)
    assert result.sections[0].locator == "pdf:page:1:offset:0"
    assert result.sections[0].text == "Fictional policy"


def test_docx_cell_locator() -> None:
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cell</w:t></w:r></w:p>"
            "</w:tc></w:tr></w:tbl></w:body></w:document>",
        )
    result = process_document(data.getvalue(), DOCX, max_bytes=10000, max_pages=2)
    assert result.sections[0].locator == "docx:table:1:row:1:cell:1:offset:0"


@pytest.mark.parametrize(
    ("kind", "data", "cap"),
    [
        ("application/json", b"{invalid", 100),
        ("application/octet-stream", b"unknown", 100),
        (DOCX, b"not a ZIP", 100),
        ("text/plain", b"oversized", 5),
    ],
)
def test_malformed_unsupported_and_oversized(kind: str, data: bytes, cap: int) -> None:
    with pytest.raises(DocumentProcessingError):
        process_document(data, kind, max_bytes=cap, max_pages=1)
