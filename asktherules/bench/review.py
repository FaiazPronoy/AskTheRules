"""A small local page for hand-checking bench/review_sample.csv one question at a time.

Each mark is written straight back to the CSV, so the file stays the record. The page
binds to localhost only and accepts JSON posts only, which a cross-site form cannot send.
"""

from __future__ import annotations

import csv
import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from asktherules.retrieval.store import SQLiteStore

OK = "reviewer_ok (y/n)"
NOTE = "reviewer_note"
MARKS = ("y", "n", "")


def _read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def load_items(path: Path, store: SQLiteStore) -> list[dict[str, Any]]:
    """The sample rows, each with the whole text of its gold sections."""
    _, rows = _read(path)
    items: list[dict[str, Any]] = []
    for row in rows:
        passages = []
        for key in filter(None, row["gold_sections"].split(";")):
            doc_id, section_id = key.split("#", 1)
            chunks = store.chunks_for_section(doc_id, section_id)
            passages.append(
                {
                    "key": key,
                    "title": chunks[0].section_title if chunks else section_id,
                    "text": " ".join(c.text for c in chunks),
                }
            )
        items.append(
            {**row, "ok": row.get(OK, ""), "note": row.get(NOTE, ""), "passages": passages}
        )
    return items


def save_mark(path: Path, item_id: str, ok: str, note: str) -> None:
    """Set one row's mark and note; every other row is written back unchanged."""
    if ok not in MARKS:
        raise ValueError(f"mark must be y, n or empty, not {ok!r}")
    fields, rows = _read(path)
    hits = [r for r in rows if r["id"] == item_id]
    if not hits:
        raise ValueError(f"no question {item_id!r} in {path.name}")
    hits[0][OK] = ok
    hits[0][NOTE] = note.strip()[:500]
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def serve(path: Path, store: SQLiteStore, port: int = 8770) -> ThreadingHTTPServer:
    page = (Path(__file__).with_name("review_page.html")).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: Any) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def do_GET(self) -> None:
            if self.path == "/":
                self._send(200, page, "text/html; charset=utf-8")
            elif self.path == "/api/items":
                self._json(200, load_items(path, store))
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path != "/api/mark" or not self.headers.get("Content-Type", "").startswith(
                "application/json"
            ):
                self._json(400, {"error": "expected a JSON post to /api/mark"})
                return
            try:
                size = min(int(self.headers.get("Content-Length", "0")), 10_000)
                body = json.loads(self.rfile.read(size) or b"{}")
                save_mark(path, str(body["id"]), str(body.get("ok", "")), str(body.get("note", "")))
            except (ValueError, KeyError) as e:
                self._json(400, {"error": str(e)})
                return
            self._json(200, {"saved": True})

        def log_message(self, *args: Any) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
