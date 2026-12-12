"""Bounded parsing with stable document locators and no rendering or execution."""

import csv
import json
from collections.abc import Iterable
from hashlib import sha256
from io import BytesIO, StringIO
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from sdk.core.models.base import DomainModel
from sdk.research.content import TextSection
from sdk.storage.adapters.supabase import DOCX, PDF, TEXT

MARKDOWN = "text/markdown"
JSON = "application/json"
CSV = "text/csv"
MEDIA = {
    "pdf": PDF,
    "docx": DOCX,
    "txt": TEXT,
    "md": MARKDOWN,
    "json": JSON,
    "csv": CSV,
}
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAX_TEXT = 100_000


class DocumentProcessingError(ValueError):
    """Invalid, unsupported, or over-limit document."""


class ParsedDocument(DomainModel):
    media_type: str
    content_hash: str
    size_bytes: int
    page_count: int | None = None
    parser_version: str = "1"
    sections: tuple[TextSection, ...] = ()
    limitations: tuple[str, ...] = ()


def _docx(data: bytes, maximum: int) -> Iterable[tuple[str, str]]:
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if (
            len(entries) > 2048
            or sum(item.file_size for item in entries) > maximum
            or len(set(archive.namelist())) != len(entries)
            or any(
                item.flag_bits & 1
                or "vbaproject" in item.filename.lower()
                or item.filename.startswith("word/embeddings/")
                for item in entries
            )
        ):
            raise DocumentProcessingError(
                "DOCX archive exceeds the safe processing policy."
            )
        for member in ("[Content_Types].xml", "word/document.xml"):
            if member not in archive.namelist():
                raise DocumentProcessingError("DOCX structure is incomplete.")
        raw = archive.read("word/document.xml")
    decoded = raw.decode("utf-8-sig")
    if "<!DOCTYPE" in decoded.upper() or "<!ENTITY" in decoded.upper():
        raise DocumentProcessingError("Document markup declarations are unsupported.")
    root = ElementTree.fromstring(decoded)
    if root.tag != f"{{{WORD}}}document":
        raise DocumentProcessingError("DOCX document root is invalid.")
    body = root.find(f"{{{WORD}}}body")
    if body is None:
        raise DocumentProcessingError("Document body is missing.")
    paragraphs = tables = 0
    for item in body:
        if item.tag == f"{{{WORD}}}p":
            paragraphs += 1
            yield (
                f"docx:paragraph:{paragraphs}",
                "".join(n.text or "" for n in item.iter(f"{{{WORD}}}t")),
            )
        elif item.tag == f"{{{WORD}}}tbl":
            tables += 1
            for row, node in enumerate(item.findall(f"{{{WORD}}}tr"), 1):
                for col, cell in enumerate(node.findall(f"{{{WORD}}}tc"), 1):
                    yield (
                        f"docx:table:{tables}:row:{row}:cell:{col}",
                        " ".join(n.text or "" for n in cell.iter(f"{{{WORD}}}t")),
                    )


def _text(data: bytes, media_type: str) -> Iterable[tuple[str, str]]:
    decoded = data.decode("utf-8-sig")
    if any(not (char.isprintable() or char in "\n\r\t") for char in decoded):
        raise DocumentProcessingError(
            "Unsupported control characters in text document."
        )
    if media_type == JSON:
        payload = json.loads(decoded)
        yield ("json:/", json.dumps(payload, ensure_ascii=False, indent=2))
    elif media_type == CSV:
        for i, row in enumerate(
            csv.reader(StringIO(decoded, newline=""), strict=True), 1
        ):
            # Serialize cells as data. No spreadsheet formula evaluation.
            yield (f"csv:row:{i}", json.dumps(row, ensure_ascii=False))
    else:
        for i, line in enumerate(decoded.splitlines(), 1):
            yield (f"text:line:{i}", line)


def process_document(
    data: bytes, media_type: str, *, max_bytes: int, max_pages: int
) -> ParsedDocument:
    if not data or len(data) > max_bytes or media_type not in MEDIA.values():
        raise DocumentProcessingError("Document type or size is unsupported.")
    limitations: list[str] = []
    pages = None
    collected = 0
    sections: list[TextSection] = []
    parts: Iterable[tuple[str, str]]
    try:
        if media_type == PDF:
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
                raise DocumentProcessingError("Invalid PDF content.")
            reader = PdfReader(BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise DocumentProcessingError("Encrypted PDF files are unsupported.")
            pages = len(reader.pages)
            if pages > max_pages:
                limitations.append("Page processing limit reached.")
            parts = (
                (f"pdf:page:{i + 1}", reader.pages[i].extract_text() or "")
                for i in range(min(pages, max_pages))
            )
        elif media_type == DOCX:
            parts = _docx(data, min(max_bytes * 5, 40_000_000))
        else:
            parts = _text(data, media_type)
        for locator, value in parts:
            value = value.strip()
            if not value:
                continue
            if len(sections) >= 500 or collected >= MAX_TEXT:
                limitations.append("Text processing limit reached.")
                break
            for offset in range(0, min(len(value), MAX_TEXT - collected), 2000):
                fragment = value[offset : offset + min(2000, MAX_TEXT - collected)]
                sections.append(
                    TextSection(locator=f"{locator}:offset:{offset}", text=fragment)
                )
                collected += len(fragment)
                if len(sections) >= 500 or collected >= MAX_TEXT:
                    limitations.append("Text processing limit reached.")
                    break
    except DocumentProcessingError:
        raise
    except (
        PdfReadError,
        BadZipFile,
        ElementTree.ParseError,
        UnicodeError,
        csv.Error,
        OSError,
        ValueError,
        RecursionError,
        KeyError,
    ):
        raise DocumentProcessingError(
            "Document contents could not be safely parsed."
        ) from None
    if not sections:
        limitations.append("No extractable text. Scanned pages require OCR.")
    return ParsedDocument(
        media_type=media_type,
        content_hash=sha256(data).hexdigest(),
        size_bytes=len(data),
        page_count=pages,
        sections=tuple(sections),
        limitations=tuple(dict.fromkeys(limitations)),
    )
