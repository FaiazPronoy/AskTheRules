"""Document store interface and the SQLite implementation (no-Docker mode).

SQLite holds documents, versions, blocks, chunks, vectors, ingestion jobs and traces.
Keyword search uses FTS5 BM25 over pre-tokenized, folded text. Vector search is exact
cosine similarity in numpy over the newest version of every document.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from asktherules.language.normalize import index_tokens
from asktherules.types import Amendment, Block, Chunk, DocumentMeta

_TOKENCHARS = "".join(chr(i) for i in range(0x980, 0xA00))


def now_iso() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


class Store(Protocol):
    """What the rest of AskTheRules needs from a store. SQLiteStore is the only one."""

    def corpus_version(self) -> str: ...
    def upsert_document(
        self,
        meta: DocumentMeta,
        sha256: str,
        title: str,
        blocks: list[Block],
        chunks: list[Chunk],
        index_texts: list[str],
    ) -> tuple[int, bool]: ...
    def next_version(self, doc_id: str, sha256: str) -> tuple[int, bool]: ...
    def set_vectors(
        self, embedder: str, chunk_ids: list[str], vectors: npt.NDArray[np.float32]
    ) -> None: ...
    def missing_vectors(self, embedder: str) -> list[tuple[str, str]]: ...
    def keyword_search(self, query: str, limit: int) -> list[tuple[str, float]]: ...
    def vector_search(
        self, embedder: str, query_vec: npt.NDArray[np.float32], limit: int
    ) -> list[tuple[str, float]]: ...
    def get_chunks(self, ids: list[str]) -> dict[str, Chunk]: ...
    def chunks_for_section(self, doc_id: str, section_id: str) -> list[Chunk]: ...
    def documents(self) -> list[dict[str, Any]]: ...
    def document(self, doc_id: str) -> dict[str, Any] | None: ...
    def document_meta(self, doc_id: str) -> DocumentMeta | None: ...
    def all_meta(self) -> dict[str, DocumentMeta]: ...
    def blocks(self, doc_id: str, version: int | None = None) -> list[Block]: ...


class SQLiteStore:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._traces_added = 0
        self._matrix_cache: dict[str, tuple[str, list[str], npt.NDArray[np.float32]]] = {}
        self._meta_cache: tuple[str, dict[str, DocumentMeta]] | None = None
        self._migrate()

    # schema ---------------------------------------------------------------
    def _migrate(self) -> None:
        with self._tx() as c:
            c.executescript(
                f"""
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL,
                    language TEXT NOT NULL, effective_date TEXT NOT NULL, source TEXT NOT NULL,
                    amends TEXT NOT NULL DEFAULT '[]', adversarial TEXT,
                    latest_version INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS versions (
                    doc_id TEXT NOT NULL, version INTEGER NOT NULL, sha256 TEXT NOT NULL,
                    title TEXT NOT NULL, ingested_at TEXT NOT NULL, blocks INTEGER NOT NULL,
                    chunks INTEGER NOT NULL, effective_date TEXT NOT NULL,
                    PRIMARY KEY (doc_id, version));
                CREATE TABLE IF NOT EXISTS blocks (
                    doc_id TEXT NOT NULL, version INTEGER NOT NULL, idx INTEGER NOT NULL,
                    section_id TEXT NOT NULL, section_title TEXT NOT NULL, page INTEGER,
                    kind TEXT NOT NULL, text TEXT NOT NULL, PRIMARY KEY (doc_id, version, idx));
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, version INTEGER NOT NULL,
                    section_id TEXT NOT NULL, section_title TEXT NOT NULL, page INTEGER,
                    text TEXT NOT NULL, block_start INTEGER NOT NULL, block_end INTEGER NOT NULL,
                    index_text TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id, version);
                CREATE TABLE IF NOT EXISTS vectors (
                    chunk_id TEXT NOT NULL, embedder TEXT NOT NULL, dim INTEGER NOT NULL,
                    vec BLOB NOT NULL, PRIMARY KEY (chunk_id, embedder));
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED, tokens,
                    tokenize="unicode61 remove_diacritics 0 tokenchars '{_TOKENCHARS}'");
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
                    doc_id TEXT, filename TEXT, detail TEXT, error TEXT, progress REAL NOT NULL
                    DEFAULT 0, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT);
                CREATE TABLE IF NOT EXISTS traces (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, route TEXT NOT NULL,
                    data TEXT NOT NULL);
                """
            )

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise

    def _q(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, args).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # versions -------------------------------------------------------------
    def corpus_version(self) -> str:
        """Hash of every document's content and metadata.

        Version numbers alone are not enough: a deleted document uploaded again starts at v1,
        and a metadata change (effective date, amends) keeps the version number. Both must
        change the hash so cached answers stop matching.
        """
        rows = self._q(
            """SELECT d.id, d.latest_version, d.title, d.kind, d.language, d.effective_date,
                      d.amends, d.adversarial, v.sha256
               FROM documents d LEFT JOIN versions v
                 ON v.doc_id=d.id AND v.version=d.latest_version
               ORDER BY d.id"""
        )
        raw = json.dumps([list(r) for r in rows], ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()[:12]

    def next_version(self, doc_id: str, sha256: str) -> tuple[int, bool]:
        """Return (version, is_new). Same content as the latest version is not new."""
        rows = self._q(
            "SELECT version, sha256 FROM versions WHERE doc_id=? ORDER BY version DESC LIMIT 1",
            (doc_id,),
        )
        if rows and rows[0]["sha256"] == sha256:
            return int(rows[0]["version"]), False
        return (int(rows[0]["version"]) + 1 if rows else 1), True

    def upsert_document(
        self,
        meta: DocumentMeta,
        sha256: str,
        title: str,
        blocks: list[Block],
        chunks: list[Chunk],
        index_texts: list[str],
    ) -> tuple[int, bool]:
        version, is_new = self.next_version(meta.id, sha256)
        if not is_new:
            # Metadata such as the effective date may still change.
            self._write_document_row(meta, title, version)
            return version, False
        with self._tx() as c:
            # Old versions stay for history, but only the newest is searchable.
            old = [r[0] for r in c.execute("SELECT id FROM chunks WHERE doc_id=?", (meta.id,))]
            c.executemany("DELETE FROM chunks_fts WHERE chunk_id=?", [(i,) for i in old])
            c.execute(
                "INSERT INTO versions VALUES (?,?,?,?,?,?,?,?)",
                (
                    meta.id,
                    version,
                    sha256,
                    title,
                    now_iso(),
                    len(blocks),
                    len(chunks),
                    meta.effective_date,
                ),
            )
            c.executemany(
                "INSERT INTO blocks VALUES (?,?,?,?,?,?,?,?)",
                [
                    (
                        meta.id,
                        version,
                        b.index,
                        b.section_id,
                        b.section_title,
                        b.page,
                        b.kind,
                        b.text,
                    )
                    for b in blocks
                ],
            )
            for ch, itext in zip(chunks, index_texts, strict=True):
                c.execute(
                    "INSERT OR REPLACE INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        ch.id,
                        ch.doc_id,
                        version,
                        ch.section_id,
                        ch.section_title,
                        ch.page,
                        ch.text,
                        ch.block_start,
                        ch.block_end,
                        itext,
                    ),
                )
                c.execute(
                    "INSERT INTO chunks_fts (chunk_id, tokens) VALUES (?, ?)",
                    (ch.id, " ".join(index_tokens(itext))),
                )
            # Same transaction: searches never see the new chunks without the new version.
            self._document_row(c, meta, title, version)
        self._meta_cache = None
        return version, True

    def _write_document_row(self, meta: DocumentMeta, title: str, version: int) -> None:
        with self._tx() as c:
            self._document_row(c, meta, title, version)
        self._meta_cache = None

    @staticmethod
    def _document_row(
        c: sqlite3.Connection, meta: DocumentMeta, title: str, version: int
    ) -> None:
        amends = json.dumps([{"doc": a.doc, "section": a.section} for a in meta.amends])
        c.execute(
            """INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET title=excluded.title, kind=excluded.kind,
               language=excluded.language, effective_date=excluded.effective_date,
               source=excluded.source, amends=excluded.amends,
               adversarial=excluded.adversarial, latest_version=excluded.latest_version,
               updated_at=excluded.updated_at""",
            (
                meta.id,
                meta.title or title,
                meta.kind,
                meta.language,
                meta.effective_date,
                meta.source,
                amends,
                meta.adversarial,
                version,
                now_iso(),
            ),
        )

    # vectors --------------------------------------------------------------
    def set_vectors(
        self, embedder: str, chunk_ids: list[str], vectors: npt.NDArray[np.float32]
    ) -> None:
        with self._tx() as c:
            c.executemany(
                "INSERT OR REPLACE INTO vectors VALUES (?,?,?,?)",
                [
                    (cid, embedder, int(v.shape[0]), v.astype(np.float32).tobytes())
                    for cid, v in zip(chunk_ids, vectors, strict=True)
                ],
            )
        self._matrix_cache.pop(embedder, None)

    def missing_vectors(self, embedder: str) -> list[tuple[str, str]]:
        rows = self._q(
            """SELECT c.id, c.index_text FROM chunks c
               JOIN documents d ON d.id=c.doc_id AND d.latest_version=c.version
               LEFT JOIN vectors v ON v.chunk_id=c.id AND v.embedder=?
               WHERE v.chunk_id IS NULL ORDER BY c.id""",
            (embedder,),
        )
        return [(r["id"], r["index_text"]) for r in rows]

    def _matrix(self, embedder: str) -> tuple[list[str], npt.NDArray[np.float32]]:
        version = self.corpus_version()
        cached = self._matrix_cache.get(embedder)
        if cached and cached[0] == version:
            return cached[1], cached[2]
        rows = self._q(
            """SELECT v.chunk_id, v.dim, v.vec FROM vectors v
               JOIN chunks c ON c.id=v.chunk_id
               JOIN documents d ON d.id=c.doc_id AND d.latest_version=c.version
               WHERE v.embedder=? ORDER BY v.chunk_id""",
            (embedder,),
        )
        ids = [r["chunk_id"] for r in rows]
        if rows:
            m = np.stack([np.frombuffer(r["vec"], dtype=np.float32) for r in rows])
        else:
            m = np.zeros((0, 1), dtype=np.float32)
        self._matrix_cache[embedder] = (version, ids, m)
        return ids, m

    def vector_search(
        self, embedder: str, query_vec: npt.NDArray[np.float32], limit: int
    ) -> list[tuple[str, float]]:
        ids, m = self._matrix(embedder)
        if not ids:
            return []
        scores = m @ query_vec.astype(np.float32)
        top = np.argsort(-scores)[:limit]
        return [(ids[i], float(scores[i])) for i in top]

    # keyword --------------------------------------------------------------
    def keyword_search(self, query: str, limit: int) -> list[tuple[str, float]]:
        tokens = list(dict.fromkeys(index_tokens(query)))
        if not tokens:
            return []
        match = " OR ".join('"' + t.replace('"', "") + '"' for t in tokens)
        rows = self._q(
            """SELECT f.chunk_id, bm25(chunks_fts) AS s FROM chunks_fts f
               JOIN chunks c ON c.id=f.chunk_id
               JOIN documents d ON d.id=c.doc_id AND d.latest_version=c.version
               WHERE chunks_fts MATCH ? ORDER BY s LIMIT ?""",
            (match, limit),
        )
        # FTS5 bm25 is lower-is-better; flip the sign so higher is better everywhere.
        return [(r["chunk_id"], -float(r["s"])) for r in rows]

    # reads ----------------------------------------------------------------
    @staticmethod
    def _chunk(r: sqlite3.Row) -> Chunk:
        return Chunk(
            r["id"],
            r["doc_id"],
            r["version"],
            r["section_id"],
            r["section_title"],
            r["page"],
            r["text"],
            r["block_start"],
            r["block_end"],
        )

    def get_chunks(self, ids: list[str]) -> dict[str, Chunk]:
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        rows = self._q(f"SELECT * FROM chunks WHERE id IN ({marks})", tuple(ids))  # noqa: S608
        return {r["id"]: self._chunk(r) for r in rows}

    def chunks_for_section(self, doc_id: str, section_id: str) -> list[Chunk]:
        rows = self._q(
            """SELECT c.* FROM chunks c JOIN documents d ON d.id=c.doc_id
               AND d.latest_version=c.version WHERE c.doc_id=? AND c.section_id=?
               ORDER BY c.block_start""",
            (doc_id, section_id),
        )
        return [self._chunk(r) for r in rows]

    def chunks_for_doc(self, doc_id: str) -> list[Chunk]:
        rows = self._q(
            """SELECT c.* FROM chunks c JOIN documents d ON d.id=c.doc_id
               AND d.latest_version=c.version WHERE c.doc_id=? ORDER BY c.block_start""",
            (doc_id,),
        )
        return [self._chunk(r) for r in rows]

    def all_chunks(self) -> list[Chunk]:
        rows = self._q(
            """SELECT c.* FROM chunks c JOIN documents d ON d.id=c.doc_id
               AND d.latest_version=c.version ORDER BY c.id"""
        )
        return [self._chunk(r) for r in rows]

    def documents(self) -> list[dict[str, Any]]:
        rows = self._q("SELECT * FROM documents ORDER BY effective_date DESC, id")
        out = []
        for r in rows:
            versions = self._q(
                "SELECT version, sha256, ingested_at, chunks, title FROM versions WHERE doc_id=? "
                "ORDER BY version DESC",
                (r["id"],),
            )
            out.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "kind": r["kind"],
                    "language": r["language"],
                    "effective_date": r["effective_date"],
                    "latest_version": r["latest_version"],
                    "amends": json.loads(r["amends"]),
                    "adversarial": r["adversarial"],
                    "updated_at": r["updated_at"],
                    "versions": [dict(v) for v in versions],
                }
            )
        return out

    def document(self, doc_id: str) -> dict[str, Any] | None:
        for d in self.documents():
            if d["id"] == doc_id:
                return d
        return None

    def all_meta(self) -> dict[str, DocumentMeta]:
        version = self.corpus_version()
        if self._meta_cache and self._meta_cache[0] == version:
            return self._meta_cache[1]
        out: dict[str, DocumentMeta] = {}
        for r in self._q("SELECT * FROM documents"):
            out[r["id"]] = DocumentMeta(
                id=r["id"],
                title=r["title"],
                kind=r["kind"],
                language=r["language"],
                effective_date=r["effective_date"],
                source=r["source"],
                amends=[Amendment(a["doc"], a["section"]) for a in json.loads(r["amends"])],
                adversarial=r["adversarial"],
            )
        self._meta_cache = (version, out)
        return out

    def document_meta(self, doc_id: str) -> DocumentMeta | None:
        return self.all_meta().get(doc_id)

    def blocks(self, doc_id: str, version: int | None = None) -> list[Block]:
        if version is None:
            rows = self._q("SELECT latest_version FROM documents WHERE id=?", (doc_id,))
            if not rows:
                return []
            version = int(rows[0][0])
        rows = self._q(
            "SELECT * FROM blocks WHERE doc_id=? AND version=? ORDER BY idx", (doc_id, version)
        )
        return [
            Block(r["idx"], r["section_id"], r["section_title"], r["page"], r["text"], r["kind"])
            for r in rows
        ]

    def delete_document(self, doc_id: str) -> bool:
        with self._tx() as c:
            ids = [r[0] for r in c.execute("SELECT id FROM chunks WHERE doc_id=?", (doc_id,))]
            c.executemany("DELETE FROM chunks_fts WHERE chunk_id=?", [(i,) for i in ids])
            c.executemany("DELETE FROM vectors WHERE chunk_id=?", [(i,) for i in ids])
            for table in ("chunks", "blocks", "versions"):
                c.execute(f"DELETE FROM {table} WHERE doc_id=?", (doc_id,))  # noqa: S608
            n = c.execute("DELETE FROM documents WHERE id=?", (doc_id,)).rowcount
        self._meta_cache = None
        self._matrix_cache.clear()
        return n > 0

    # jobs and traces ------------------------------------------------------
    def add_job(self, job_id: str, kind: str, doc_id: str | None, filename: str | None) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO jobs (id, kind, status, doc_id, filename, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (job_id, kind, "queued", doc_id, filename, now_iso()),
            )

    def update_job(self, job_id: str, **fields: Any) -> None:
        allowed = {"status", "detail", "error", "progress", "started_at", "finished_at", "doc_id"}
        keys = [k for k in fields if k in allowed]
        if not keys:
            return
        sets = ", ".join(f"{k}=?" for k in keys)
        with self._tx() as c:
            c.execute(
                f"UPDATE jobs SET {sets} WHERE id=?",  # noqa: S608
                (*[fields[k] for k in keys], job_id),
            )

    def jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self._q(
                "SELECT * FROM jobs ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            )
        ]

    def fail_unfinished_jobs(self, statuses: tuple[str, ...]) -> int:
        """Mark jobs a previous worker left behind as failed, so none stays "running"."""
        marks = ",".join("?" * len(statuses))
        with self._tx() as c:
            n = c.execute(
                f"UPDATE jobs SET status='error', finished_at=?, "  # noqa: S608
                f"error='the worker stopped before this job finished; upload it again' "
                f"WHERE status IN ({marks})",
                (now_iso(), *statuses),
            ).rowcount
        return int(n)

    def job(self, job_id: str) -> dict[str, Any] | None:
        rows = self._q("SELECT * FROM jobs WHERE id=?", (job_id,))
        return dict(rows[0]) if rows else None

    TRACES_KEPT = 10_000

    def add_trace(self, trace_id: str, route: str, data: dict[str, Any]) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO traces VALUES (?,?,?,?)",
                (trace_id, now_iso(), route, json.dumps(data, ensure_ascii=False)),
            )
            self._traces_added += 1
            if self._traces_added % 100 == 0:  # keep the table bounded, checked now and then
                c.execute(
                    "DELETE FROM traces WHERE rowid NOT IN "
                    "(SELECT rowid FROM traces ORDER BY created_at DESC, rowid DESC LIMIT ?)",
                    (self.TRACES_KEPT,),
                )

    def traces(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._q(
            "SELECT * FROM traces ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
        )
        return [
            {
                "id": r["id"],
                "created_at": r["created_at"],
                "route": r["route"],
                **json.loads(r["data"]),
            }
            for r in rows
        ]

    def meta_get(self, key: str) -> str | None:
        rows = self._q("SELECT value FROM meta WHERE key=?", (key,))
        return rows[0][0] if rows else None

    def meta_set(self, key: str, value: str) -> None:
        with self._tx() as c:
            c.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
