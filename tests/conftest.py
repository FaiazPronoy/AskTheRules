from __future__ import annotations

from pathlib import Path

import pytest

from asktherules.ingest.pipeline import ingest_manifest
from asktherules.providers.embed import get_embedder
from asktherules.retrieval.store import SQLiteStore

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "corpus" / "demo" / "manifest.json"
AS_OF = "2026-12-08"


@pytest.fixture(scope="session")
def demo_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("db") / "demo.db"
    store = SQLiteStore(path)
    ingest_manifest(store, MANIFEST, [get_embedder("hashing")])
    store.close()
    return path


@pytest.fixture()
def store(demo_db: Path, tmp_path: Path) -> SQLiteStore:
    """A private copy of the ingested demo corpus for each test."""
    copy = tmp_path / "demo.db"
    copy.write_bytes(demo_db.read_bytes())
    s = SQLiteStore(copy)
    yield s  # type: ignore[misc]
    s.close()
