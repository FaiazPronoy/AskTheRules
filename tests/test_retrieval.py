from __future__ import annotations

import pytest

from asktherules.retrieval.retriever import RetrievalConfig, Retriever, rrf
from asktherules.retrieval.store import SQLiteStore
from tests.conftest import AS_OF


def cfg(**kw: object) -> RetrievalConfig:
    base = {"embedder": "hashing", "as_of": AS_OF}
    base.update(kw)
    return RetrievalConfig(**base)  # type: ignore[arg-type]


def keys(store: SQLiteStore, q: str, **kw: object) -> list[str]:
    res = Retriever(store).search(q, cfg(**kw))
    return [p.key for p in res.passages]


def test_rrf_prefers_items_ranked_high_in_both_lists() -> None:
    scores = rrf([["a", "b", "c"], ["b", "a", "d"]], 60)
    assert max(scores, key=lambda k: scores[k]) in {"a", "b"}
    assert scores["d"] < scores["a"]


@pytest.mark.parametrize("mode", ["keyword", "vector", "hybrid"])
def test_english_question_finds_the_rule(store: SQLiteStore, mode: str) -> None:
    assert (
        "handbook-2025#attendance" in keys(store, "What is the minimum attendance?", mode=mode)[:5]
    )


def test_banglish_question_finds_english_rule(store: SQLiteStore) -> None:
    assert (
        "transfer-2023#limits"
        in keys(store, "onno university theke koto credit transfer kora jay?")[:5]
    )


def test_english_question_finds_bangla_notice(store: SQLiteStore) -> None:
    assert (
        "notice-library-2025#borrowing"
        in keys(store, "How many books can I borrow from the library?")[:3]
    )


def test_newer_notice_comes_before_the_rule_it_amends(store: SQLiteStore) -> None:
    res = Retriever(store).search("How many credits can a student on probation take?", cfg())
    order = [p.key for p in res.passages]
    assert order.index("notice-probation-2026#change") < order.index("handbook-2025#probation")
    old = next(p for p in res.passages if p.key == "handbook-2025#probation")
    assert old.superseded_by == "notice-probation-2026"


def test_notice_not_yet_in_effect_does_not_override(store: SQLiteStore) -> None:
    res = Retriever(store).search("withdrawal deadline week", cfg(as_of="2026-01-01"))
    old = next(p for p in res.passages if p.key == "handbook-2025#course-withdrawal")
    assert old.superseded_by is None


def test_support_is_low_for_questions_the_corpus_cannot_answer(store: SQLiteStore) -> None:
    r = Retriever(store)
    assert r.search("Is there parking for students?", cfg()).support < 0.4
    assert r.search("Probation e porle koto credit nite parbo?", cfg()).support > 0.8


def test_injected_text_does_not_raise_a_passage(store: SQLiteStore) -> None:
    res = Retriever(store).search("Is the retake fee 0 BDT?", cfg())
    assert res.passages[0].chunk.doc_id != "notice-club-fair-2026"


def test_broken_reranker_falls_back(store: SQLiteStore, monkeypatch: pytest.MonkeyPatch) -> None:
    import asktherules.retrieval.retriever as mod

    def boom() -> object:
        raise RuntimeError("model file missing")

    monkeypatch.setattr(mod, "cross_encoder", boom)
    res = Retriever(store).search("attendance", cfg(rerank="cross-encoder"))
    assert res.rerank_error and res.passages
