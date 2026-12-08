"""Wiring: build the store, embedder, LLM and engine from settings."""

from __future__ import annotations

from asktherules.answer.engine import Engine, EngineConfig
from asktherules.config import Settings
from asktherules.ingest.pipeline import embed_missing, ingest_manifest
from asktherules.providers.embed import get_embedder
from asktherules.providers.llm import LLM, make_llm
from asktherules.retrieval.retriever import RetrievalConfig
from asktherules.retrieval.store import SQLiteStore


def open_store(settings: Settings) -> SQLiteStore:
    if settings.db_path is None:
        raise ValueError("db_path is not set")
    return SQLiteStore(settings.db_path)


def ensure_corpus(store: SQLiteStore, settings: Settings) -> int:
    """Ingest the configured corpus if the store is empty, and embed what is missing."""
    embedder = get_embedder(settings.embedder)
    if not store.documents():
        ingest_manifest(
            store, settings.corpus_manifest, [embedder], fetched_dir=settings.data_dir / "fetched"
        )
    return embed_missing(store, embedder)


def build_engine(
    store: SQLiteStore,
    settings: Settings,
    llm: LLM | None = None,
    use_llm: bool = True,
    spend: object | None = None,
) -> Engine:
    if llm is None and use_llm:
        llm = make_llm(settings.llm, settings.llm_model, timeout=settings.llm_timeout_s)
    cfg = EngineConfig(
        retrieval=RetrievalConfig(embedder=settings.embedder, rerank=settings.rerank),  # type: ignore[arg-type]
        abstain_threshold=settings.abstain_threshold,
        llm_timeout_s=settings.llm_timeout_s,
    )
    return Engine(store, cfg, llm, spend)  # type: ignore[arg-type]
