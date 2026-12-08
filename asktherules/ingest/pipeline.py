"""Ingestion: manifest -> bytes -> parse -> chunk -> version -> index -> embed."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from asktherules.ingest.chunk import chunk_blocks, index_text
from asktherules.ingest.parse import parse_document
from asktherules.providers.embed import Embedder
from asktherules.retrieval.store import SQLiteStore
from asktherules.types import Amendment, DocumentMeta

Progress = Callable[[float, str], None]


@dataclass(slots=True)
class IngestResult:
    doc_id: str
    version: int
    new_version: bool
    chunks: int
    title: str


def meta_from_manifest(entry: dict[str, Any], source: str) -> DocumentMeta:
    return DocumentMeta(
        id=entry["id"],
        title=entry.get("title", ""),
        kind=entry.get("kind", "policy"),
        language=entry.get("language", "en"),
        effective_date=entry["effective_date"],
        source=source,
        amends=[Amendment(a["doc"], a["section"]) for a in entry.get("amends", [])],
        adversarial=entry.get("adversarial"),
    )


def ingest_bytes(
    store: SQLiteStore,
    meta: DocumentMeta,
    data: bytes,
    filename: str,
    embedder: Embedder | None = None,
    progress: Progress | None = None,
) -> IngestResult:
    def report(p: float, msg: str) -> None:
        if progress is not None:
            progress(p, msg)

    sha = hashlib.sha256(data).hexdigest()
    report(0.1, "parsing")
    title, blocks = parse_document(data, filename)
    if not blocks:
        raise ValueError("no text found in the document")
    version, is_new = store.next_version(meta.id, sha)
    report(0.4, "chunking")
    chunks = chunk_blocks(meta.id, version, blocks)
    doc_title = meta.title or title
    texts = [index_text(doc_title, c) for c in chunks]
    report(0.6, "indexing")
    version, is_new = store.upsert_document(meta, sha, title, blocks, chunks, texts)
    if embedder is not None:
        report(0.8, f"embedding with {embedder.name}")
        embed_missing(store, embedder)
    report(1.0, "done")
    return IngestResult(meta.id, version, is_new, len(chunks), doc_title)


def embed_missing(store: SQLiteStore, embedder: Embedder, batch: int = 64) -> int:
    missing = store.missing_vectors(embedder.name)
    for start in range(0, len(missing), batch):
        part = missing[start : start + batch]
        vecs = embedder.embed_passages([t for _, t in part])
        store.set_vectors(embedder.name, [i for i, _ in part], vecs)
    return len(missing)


def ingest_manifest(
    store: SQLiteStore,
    manifest_path: Path,
    embedders: list[Embedder],
    fetched_dir: Path | None = None,
) -> list[IngestResult]:
    """Ingest every document of a manifest. Local files are read relative to the manifest;
    URL entries are read from the fetched folder (see asktherules.ingest.fetch)."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results = []
    for entry in manifest["documents"]:
        if "file" in entry:
            path = manifest_path.parent / entry["file"]
        else:
            if fetched_dir is None:
                continue
            matches = sorted(fetched_dir.glob(f"{entry['id']}.*"))
            if not matches:
                continue
            path = matches[0]
        meta = meta_from_manifest(entry, str(entry.get("url") or entry.get("file")))
        results.append(ingest_bytes(store, meta, path.read_bytes(), path.name))
    for embedder in embedders:
        embed_missing(store, embedder)
    return results
