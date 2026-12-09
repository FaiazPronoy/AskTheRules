"""Retrieval pipeline: rewrite -> keyword + vector -> fusion -> rerank -> freshness."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

from asktherules.language.rewrite import RewrittenQuery, rewrite_query
from asktherules.providers.embed import Embedder, get_embedder
from asktherules.retrieval.freshness import apply_freshness
from asktherules.retrieval.rerank import (
    IdfTable,
    LexicalReranker,
    Reranker,
    apply_rerank,
    concept_coverage,
    cross_encoder,
    scoring_text,
)
from asktherules.retrieval.store import SQLiteStore
from asktherules.types import Passage

Mode = Literal["keyword", "vector", "hybrid"]
RerankName = Literal["none", "lexical", "cross-encoder"]


@dataclass(slots=True)
class RetrievalConfig:
    mode: Mode = "hybrid"
    embedder: str = "hashing"
    rerank: RerankName = "lexical"
    rewrite: bool = True
    freshness: bool = True
    k_keyword: int = 30
    k_vector: int = 30
    rrf_k: int = 60
    top_n: int = 10
    as_of: str | None = None

    def label(self) -> str:
        parts: list[str] = [self.mode]
        if self.mode != "keyword":
            parts.append(self.embedder)
        parts.append(f"rerank={self.rerank}")
        parts.append(f"rewrite={'on' if self.rewrite else 'off'}")
        return " ".join(parts)


@dataclass(slots=True)
class RetrievalResult:
    query: RewrittenQuery
    passages: list[Passage]
    support: float  # best query coverage among the top passages, used for abstention
    timings_ms: dict[str, float] = field(default_factory=dict)
    reranker: str = "none"
    rerank_error: str | None = None


def rrf(lists: list[list[str]], k: int) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranked in lists:
        for rank, cid in enumerate(ranked, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return scores


class Retriever:
    def __init__(self, store: SQLiteStore) -> None:
        self.store = store
        self._idf: tuple[str, IdfTable] | None = None

    def idf(self) -> IdfTable:
        version = self.store.corpus_version()
        if self._idf is None or self._idf[0] != version:
            texts = [c.text + " " + c.section_title for c in self.store.all_chunks()]
            self._idf = (version, IdfTable(texts))
        return self._idf[1]

    def search(
        self, question: str, cfg: RetrievalConfig, embedder: Embedder | None = None
    ) -> RetrievalResult:
        t0 = time.perf_counter()
        timings: dict[str, float] = {}
        rq = rewrite_query(question, enabled=cfg.rewrite)
        query_text = rq.expanded
        timings["rewrite"] = (time.perf_counter() - t0) * 1000

        lists: list[list[str]] = []
        raw_scores: dict[str, tuple[int | None, int | None]] = {}
        if cfg.mode in ("keyword", "hybrid"):
            t = time.perf_counter()
            kw = self.store.keyword_search(query_text, cfg.k_keyword)
            timings["keyword"] = (time.perf_counter() - t) * 1000
            lists.append([cid for cid, _ in kw])
            for rank, (cid, _) in enumerate(kw, start=1):
                raw_scores[cid] = (rank, None)
        if cfg.mode in ("vector", "hybrid"):
            t = time.perf_counter()
            emb = embedder or get_embedder(cfg.embedder)
            qv = emb.embed_queries([query_text])[0]
            vs = self.store.vector_search(emb.name, qv, cfg.k_vector)
            timings["vector"] = (time.perf_counter() - t) * 1000
            lists.append([cid for cid, _ in vs])
            for rank, (cid, _) in enumerate(vs, start=1):
                kw_rank = raw_scores.get(cid, (None, None))[0]
                raw_scores[cid] = (kw_rank, rank)

        fused = rrf(lists, cfg.rrf_k)
        ordered = sorted(fused, key=lambda c: -fused[c])[: max(cfg.top_n * 2, 20)]
        chunks = self.store.get_chunks(ordered)
        metas = self.store.all_meta()
        passages: list[Passage] = []
        for cid in ordered:
            ch = chunks.get(cid)
            m = metas.get(ch.doc_id) if ch is not None else None
            if ch is None or m is None:  # deleted while this question was answered
                continue
            kr, vr = raw_scores.get(cid, (None, None))
            passages.append(
                Passage(
                    ch,
                    m.title,
                    m.effective_date,
                    m.kind,
                    score=fused[cid],
                    keyword_rank=kr,
                    vector_rank=vr,
                )
            )

        idf = self.idf()

        reranker_name = "none"
        rerank_error: str | None = None
        t = time.perf_counter()
        if cfg.rerank != "none" and passages:
            reranker: Reranker
            try:
                reranker = (
                    cross_encoder() if cfg.rerank == "cross-encoder" else LexicalReranker(idf)
                )
                passages = apply_rerank(reranker, rq, passages)
                reranker_name = reranker.name
            except Exception as exc:  # a failed reranker must not fail the answer
                rerank_error = f"{type(exc).__name__}: {exc}"[:200]
        timings["rerank"] = (time.perf_counter() - t) * 1000

        passages = passages[: cfg.top_n]
        support = max(
            (concept_coverage(rq.concepts, scoring_text(p), idf) for p in passages[:5]), default=0.0
        )
        t = time.perf_counter()
        passages = apply_freshness(self.store, passages, cfg.as_of, cfg.freshness)
        timings["freshness"] = (time.perf_counter() - t) * 1000
        timings["total"] = (time.perf_counter() - t0) * 1000
        return RetrievalResult(rq, passages, support, timings, reranker_name, rerank_error)
