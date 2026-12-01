"""Turn an exchange attachment into text. The text is data, never instructions."""

from __future__ import annotations

import io
import zipfile
from html.parser import HTMLParser


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.parts.append(data.strip())


def extract_text(content: bytes, filename: str = "") -> str:
    """Extract readable text from a PDF, a zip of PDFs, HTML, or plain bytes.

    Returns an empty string when the bytes are not a format this build can read.
    It does not guess the missing words.
    """
    name = filename.lower()
    if content[:4] == b"%PDF" or name.endswith(".pdf"):
        return _pdf_text(content)
    if content[:2] == b"PK" or name.endswith(".zip"):
        return _zip_text(content)
    if content.lstrip()[:1] == b"<" or name.endswith(".htm") or name.endswith(".html"):
        parser = _TextExtractor()
        parser.feed(content.decode("utf-8", errors="replace"))
        return "\n".join(parser.parts)
    if _looks_text(content):
        return content.decode("utf-8", errors="replace")
    return ""


def _pdf_text(content: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception:
        return ""
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(pages)


def _zip_text(content: bytes) -> str:
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        return ""
    chunks = []
    for info in archive.infolist():
        if info.is_dir() or info.file_size > 8_000_000:
            continue
        try:
            payload = archive.read(info)
        except Exception:
            continue
        text = extract_text(payload, info.filename)
        if text:
            chunks.append(text)
    return "\n".join(chunks)


def _looks_text(content: bytes) -> bool:
    sample = content[:200]
    if not sample:
        return False
    textish = sum(32 <= byte < 127 or byte in (9, 10, 13) for byte in sample)
    return textish / len(sample) > 0.9
