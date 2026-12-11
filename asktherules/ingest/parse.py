"""Parse HTML and PDF documents into blocks that keep their section and page.

HTML: h1 is the title; h2 and h3 open sections (id attribute or slug of the heading);
paragraphs, list items and table rows become blocks. A table row is written as
"header: value; header: value" so it can be cited on its own.

PDF: text is read page by page. A line that looks like a numbered heading ("3. GPA and
CGPA") opens a section. Lines between headings are joined and split into sentences,
because PDF line breaks are layout, not meaning.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

from bs4 import BeautifulSoup, Tag
from pypdf import PdfReader

from asktherules.language.normalize import normalize_text
from asktherules.types import Block

MAX_BYTES = 20 * 1024 * 1024


def slugify(text: str) -> str:
    text = normalize_text(text).lower()
    text = re.sub(r"^\d+(\.\d+)*\.?\s*", "", text)
    slug = re.sub(r"[^a-z0-9ঀ-৿]+", "-", text).strip("-")
    return slug or "section"


def parse_document(data: bytes, filename: str) -> tuple[str, list[Block]]:
    """Return (title, blocks). The type is decided from the bytes, not only the name."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"document is larger than {MAX_BYTES // (1024 * 1024)} MB")
    if data[:5] == b"%PDF-":
        return parse_pdf(data, Path(filename).stem)
    head = data[:2048].lower()
    if b"<html" in head or b"<!doctype html" in head or b"<h1" in head or b"<p" in head:
        return parse_html(data.decode("utf-8-sig", errors="replace"))
    if filename.lower().endswith((".txt", ".md")):
        return parse_text(data.decode("utf-8-sig", errors="replace"), Path(filename).stem)
    raise ValueError("unsupported document type: only PDF, HTML, Markdown and text are accepted")


def parse_html(html: str) -> tuple[str, list[Block]]:
    soup = BeautifulSoup(html, "html.parser")
    for bad in soup(["script", "style", "noscript", "iframe", "object", "embed", "form"]):
        bad.decompose()
    h1 = soup.find("h1")
    title_tag = soup.find("title")
    title = (
        normalize_text(h1.get_text(" "))
        if h1
        else (normalize_text(title_tag.get_text(" ")) if title_tag else "Untitled")
    )
    body = soup.body or soup
    blocks: list[Block] = []
    section_id, section_title = "intro", "Introduction"
    seen_ids: dict[str, int] = {}

    def add(text: str, kind: str = "paragraph") -> None:
        text = normalize_text(text)
        if text:
            blocks.append(Block(len(blocks), section_id, section_title, None, text, kind))  # type: ignore[arg-type]

    for el in body.find_all(["h2", "h3", "p", "li", "tr"]):
        if not isinstance(el, Tag):
            continue
        if el.name in ("h2", "h3"):
            section_title = normalize_text(el.get_text(" "))
            raw_id = el.get("id")
            base = raw_id if isinstance(raw_id, str) and raw_id else slugify(section_title)
            n = seen_ids.get(base, 0)
            seen_ids[base] = n + 1
            section_id = base if n == 0 else f"{base}-{n + 1}"
        elif el.name == "tr":
            row = _table_row(el)
            if not row.startswith("#header"):
                add(row, "table_row")
        elif el.name == "li" or el.find_parent("li") is None:
            add(el.get_text(" "))
    return title, blocks


def _table_row(row: Tag) -> str:
    cells = [normalize_text(c.get_text(" ")) for c in row.find_all(["td", "th"])]
    if row.find("th") is not None and row.find("td") is None:
        return "#header " + " | ".join(cells)
    table = row.find_parent("table")
    headers: list[str] = []
    if table is not None:
        first = table.find("tr")
        if first is not None and first.find("th") is not None:
            headers = [normalize_text(c.get_text(" ")) for c in first.find_all("th")]
    if headers and len(headers) == len(cells):
        return "; ".join(f"{h}: {c}" for h, c in zip(headers, cells, strict=True))
    return "; ".join(cells)


_PDF_HEADING = re.compile(r"^(\d{1,2})\.\s+([A-Z][A-Za-z ,'()/]{2,80})$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def parse_pdf(data: bytes, fallback_title: str) -> tuple[str, list[Block]]:
    reader = PdfReader(io.BytesIO(data))
    blocks: list[Block] = []
    title = ""
    section_id, section_title = "intro", "Introduction"
    buffer: list[str] = []
    buffer_page = 1

    def flush() -> None:
        nonlocal buffer
        text = normalize_text(" ".join(buffer))
        buffer = []
        if not text:
            return
        # One block per line group; split long text into sentences grouped in pairs.
        for sentence in _split_lines_to_paragraphs(text):
            blocks.append(Block(len(blocks), section_id, section_title, buffer_page, sentence))

    for page_no, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        for raw_line in text.splitlines():
            line = normalize_text(raw_line)
            if not line:
                continue
            if not title and page_no == 1:
                title = line
                continue
            m = _PDF_HEADING.match(line)
            if m:
                flush()
                section_title = line
                section_id = slugify(m.group(2))
                buffer_page = page_no
                continue
            if not buffer:
                buffer_page = page_no
            buffer.append(line)
        flush()
    return title or fallback_title, blocks


def _split_lines_to_paragraphs(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def parse_text(text: str, fallback_title: str) -> tuple[str, list[Block]]:
    blocks: list[Block] = []
    title = fallback_title
    section_id, section_title = "intro", "Introduction"
    for para in re.split(r"\n\s*\n", text):
        para = normalize_text(para.replace("\n", " "))
        if not para:
            continue
        if para.startswith("# "):
            title = para[2:].strip()
            continue
        if para.startswith("## "):
            section_title = para[3:].strip()
            section_id = slugify(section_title)
            continue
        blocks.append(Block(len(blocks), section_id, section_title, None, para))
    return title, blocks
