from __future__ import annotations

from pathlib import Path

import pytest

from asktherules.ingest.chunk import chunk_blocks
from asktherules.ingest.parse import parse_document
from asktherules.ingest.pipeline import ingest_bytes, meta_from_manifest
from asktherules.providers.embed import get_embedder
from asktherules.retrieval.store import SQLiteStore

DOCS = Path(__file__).resolve().parent.parent / "corpus" / "demo" / "docs"


def test_html_keeps_sections_and_table_rows() -> None:
    title, blocks = parse_document((DOCS / "fee-rules-2025.html").read_bytes(), "x.html")
    assert title == "Demo University Fee Rules 2025"
    rows = [b for b in blocks if b.kind == "table_row"]
    assert len(rows) == 3
    assert (
        rows[1].text
        == "When the course is dropped: During week 1 or week 2; Tuition refunded: 50 percent"
    )
    assert {b.section_id for b in blocks} >= {"tuition", "retake-fee", "refund"}


def test_pdf_keeps_pages_and_numbered_headings() -> None:
    _, blocks = parse_document((DOCS / "grading-policy-2024.pdf").read_bytes(), "g.pdf")
    appeals = [b for b in blocks if b.section_id == "grade-appeals"]
    assert appeals and all(b.page == 2 for b in appeals)
    assert any("500 BDT" in b.text for b in appeals)
    first = [b for b in blocks if b.section_id == "letter-grades-and-grade-points"]
    assert first[0].page == 1


def test_bangla_html_parses_with_digits_normalized() -> None:
    title, blocks = parse_document((DOCS / "notice-2025-11-library-bn.html").read_bytes(), "n.html")
    assert "লাইব্রেরি" in title
    assert any("4টি বই 14 দিনের" in b.text for b in blocks)


def test_chunks_never_cross_sections() -> None:
    _, blocks = parse_document((DOCS / "student-handbook-2025.html").read_bytes(), "h.html")
    chunks = chunk_blocks("handbook", 1, blocks)
    for c in chunks:
        sections = {b.section_id for b in blocks[c.block_start : c.block_end + 1]}
        assert sections == {c.section_id}


def test_rejects_unknown_types_and_large_files() -> None:
    with pytest.raises(ValueError):
        parse_document(b"\x89PNG\r\n", "image.png")
    with pytest.raises(ValueError):
        parse_document(b"%PDF-" + b"0" * (21 * 1024 * 1024), "big.pdf")


def test_reingest_changed_document_creates_a_new_version(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "v.db")
    emb = get_embedder("hashing")
    meta = meta_from_manifest(
        {"id": "rules", "title": "Rules", "effective_date": "2025-01-01"}, "rules.html"
    )
    v1 = ingest_bytes(
        store, meta, b"<h1>Rules</h1><h2>Fees</h2><p>The fee is 100 BDT.</p>", "r.html", emb
    )
    same = ingest_bytes(
        store, meta, b"<h1>Rules</h1><h2>Fees</h2><p>The fee is 100 BDT.</p>", "r.html", emb
    )
    v2 = ingest_bytes(
        store, meta, b"<h1>Rules</h1><h2>Fees</h2><p>The fee is 200 BDT.</p>", "r.html", emb
    )
    assert (v1.version, v1.new_version) == (1, True)
    assert (same.version, same.new_version) == (1, False)
    assert (v2.version, v2.new_version) == (2, True)
    hits = store.keyword_search("fee", 5)
    chunks = store.get_chunks([h[0] for h in hits])
    assert all(c.version == 2 for c in chunks.values())
    assert "200 BDT" in next(iter(chunks.values())).text
    doc = store.document("rules")
    assert doc is not None and [v["version"] for v in doc["versions"]] == [2, 1]
    store.close()


def test_corpus_version_changes_when_content_or_metadata_changes(tmp_path: Path) -> None:
    """Cached answers are keyed on the corpus version, so it must never repeat for a
    different corpus. A deleted document uploaded again restarts at v1, and a metadata
    change keeps the version number."""
    store = SQLiteStore(tmp_path / "cv.db")
    entry = {"id": "rules", "title": "Rules", "effective_date": "2025-01-01"}
    old = b"<h1>Rules</h1><h2>Fees</h2><p>The fee is 100 BDT.</p>"
    new = b"<h1>Rules</h1><h2>Fees</h2><p>The fee is 300 BDT.</p>"

    ingest_bytes(store, meta_from_manifest(entry, "r.html"), old, "r.html")
    before = store.corpus_version()
    assert store.delete_document("rules")
    again = ingest_bytes(store, meta_from_manifest(entry, "r.html"), new, "r.html")
    assert again.version == 1
    after_reupload = store.corpus_version()
    assert after_reupload != before

    later = {**entry, "effective_date": "2026-01-01"}
    same = ingest_bytes(store, meta_from_manifest(later, "r.html"), new, "r.html")
    assert (same.version, same.new_version) == (1, False)
    assert store.corpus_version() != after_reupload
    store.close()
