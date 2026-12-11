"""ProBench runner.

Offline suite (no key): extractive answers, retrieval ablations, embedder comparison,
rewrite ablation, reranker ablation, abstention tuned on dev and reported on test,
cache replay. Online suite: the same questions through a real model.

    asktherules bench --suite offline --seed 42
"""

from __future__ import annotations

import asyncio
import random
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from asktherules.answer.engine import Engine, EngineConfig
from asktherules.answer.extractive import extractive_answer
from asktherules.bench.dataset import Question, facts_present, load_questions
from asktherules.bench.evidence import git_commit, meta, save
from asktherules.bench.verify import verify, write_review_sample
from asktherules.ingest.pipeline import ingest_manifest
from asktherules.ops.cache import cache_key
from asktherules.ops.tracing import percentile
from asktherules.providers.embed import get_embedder
from asktherules.providers.llm import LLM
from asktherules.retrieval.retriever import RetrievalConfig, RetrievalResult, Retriever
from asktherules.retrieval.store import SQLiteStore
from asktherules.types import Answer

AS_OF = "2026-12-08"  # fixed so notices in effect do not depend on the run date
THRESHOLDS = [round(0.30 + 0.05 * i, 2) for i in range(14)]  # 0.30 .. 0.95


@dataclass(slots=True)
class QResult:
    q: Question
    ranked_sections: list[str]
    support: float
    answer: Answer
    retrieval_ms: float
    total_ms: float = 0.0
    first_ms: float = 0.0
    cost_usd: float = 0.0
    trace: dict[str, Any] = field(default_factory=dict)


def section_ranks(res: RetrievalResult) -> list[str]:
    out: list[str] = []
    for p in res.passages:
        if p.key not in out:
            out.append(p.key)
    return out


def faithful_sentences(a: Answer) -> tuple[int, int]:
    """(supported, total) answer sentences. Extractive sentences are checked to be exact
    substrings of their cited passage; generated ones use the claim check result."""
    by_n = {c.n: c for c in a.citations}
    ok = total = 0
    for s in a.sentences:
        total += 1
        cited = [by_n[n].text for n in s.citations if n in by_n]
        if a.mode == "extractive":
            ok += any(s.text in t for t in cited)
        else:
            ok += bool(cited) and s.supported
    return ok, total


def score(results: list[QResult]) -> dict[str, Any]:
    ans = [r for r in results if r.q.answerable]
    una = [r for r in results if not r.q.answerable]

    def recall(r: QResult, k: int) -> float:
        gold = set(r.q.gold_sections)
        return len(gold & set(r.ranked_sections[:k])) / len(gold)

    def rr(r: QResult) -> float:
        for i, s in enumerate(r.ranked_sections, start=1):
            if s in r.q.gold_sections:
                return 1 / i
        return 0.0

    correct = [r for r in ans if not r.answer.abstained and facts_present(r.q.facts, r.answer.text)]
    answered = [r for r in ans if not r.answer.abstained]
    cit_p, cit_r = [], []
    for r in answered:
        cited = {f"{c.doc_id}#{c.section_id}" for c in r.answer.citations}
        gold = set(r.q.gold_sections)
        if cited:
            cit_p.append(len(cited & gold) / len(cited))
        cit_r.append(len(cited & gold) / len(gold))
    sup = tot = 0
    for r in results:
        a, b = faithful_sentences(r.answer)
        sup += a
        tot += b
    changed = [r for r in ans if r.q.type == "changed"]
    changed_ok = [
        r
        for r in changed
        if r in correct
        and any(f"{c.doc_id}#{c.section_id}" == r.q.gold_sections[0] for c in r.answer.citations)
    ]
    n_ans, n_una = len(ans) or 1, len(una) or 1
    out = {
        "n": len(results),
        "answerable": len(ans),
        "unanswerable": len(una),
        "retrieval": {
            "recall@5": round(statistics.mean(recall(r, 5) for r in ans), 3) if ans else None,
            "recall@10": round(statistics.mean(recall(r, 10) for r in ans), 3) if ans else None,
            "mrr": round(statistics.mean(rr(r) for r in ans), 3) if ans else None,
        },
        "answer": {
            "correct_rate": round(len(correct) / n_ans, 3),
            "correct_when_answered": round(len(correct) / len(answered), 3) if answered else None,
            "faithfulness": round(sup / tot, 3) if tot else None,
            "citation_precision": round(statistics.mean(cit_p), 3) if cit_p else None,
            "citation_recall": round(statistics.mean(cit_r), 3) if cit_r else None,
            "current_rule_accuracy": round(len(changed_ok) / len(changed), 3) if changed else None,
        },
        "abstention": {
            "correct_abstain_rate": round(sum(r.answer.abstained for r in una) / n_una, 3),
            "wrong_abstain_rate": round(sum(r.answer.abstained for r in ans) / n_ans, 3),
        },
    }
    totals = [r.total_ms for r in results if r.total_ms]
    firsts = [r.first_ms for r in results if r.first_ms]
    if totals:
        out["latency_ms"] = {
            "first_sentence_p50": percentile(firsts, 50),
            "first_sentence_p95": percentile(firsts, 95),
            "total_p50": percentile(totals, 50),
            "total_p95": percentile(totals, 95),
        }
    out["cost_per_100_usd"] = round(
        100 * sum(r.cost_usd for r in results) / max(1, len(results)), 5
    )
    return out


def balanced(s: dict[str, Any]) -> float:
    return float(s["answer"]["correct_rate"] + s["abstention"]["correct_abstain_rate"]) / 2


class OfflineSuite:
    def __init__(self, store: SQLiteStore, questions: list[Question], seed: int) -> None:
        self.store = store
        self.questions = questions
        self.seed = seed
        self.retriever = Retriever(store)

    def retrieve_all(self, cfg: RetrievalConfig) -> list[tuple[Question, RetrievalResult, float]]:
        out = []
        for q in self.questions:
            t = time.perf_counter()
            res = self.retriever.search(q.question, cfg)
            out.append((q, res, (time.perf_counter() - t) * 1000))
        return out

    def answers(
        self, retrieved: list[tuple[Question, RetrievalResult, float]], threshold: float
    ) -> list[QResult]:
        idf = self.retriever.idf()
        cv = self.store.corpus_version()
        out = []
        for q, res, ms in retrieved:
            t = time.perf_counter()
            a = extractive_answer(res, idf, cv, threshold)
            total = ms + (time.perf_counter() - t) * 1000
            out.append(QResult(q, section_ranks(res), res.support, a, ms, total, total))
        return out

    def run_config(self, name: str, cfg: RetrievalConfig) -> dict[str, Any]:
        retrieved = self.retrieve_all(cfg)
        dev = [x for x in retrieved if x[0].split == "dev"]
        test = [x for x in retrieved if x[0].split == "test"]
        sweep = {}
        for th in THRESHOLDS:
            sweep[th] = balanced(score(self.answers(dev, th)))
        best = max(THRESHOLDS, key=lambda th: (sweep[th], -abs(th - 0.5)))
        test_results = self.answers(test, best)
        all_results = self.answers(retrieved, best)
        return {
            "name": name,
            "config": cfg.label(),
            "threshold_from_dev": best,
            "dev_sweep": {str(k): round(v, 3) for k, v in sweep.items()},
            "test": score(test_results),
            "test_by_language": {
                lang: score([r for r in test_results if r.q.language == lang])
                for lang in ("en", "bn", "banglish", "mixed")
            },
            "test_by_type": {
                t: score([r for r in test_results if r.q.type == t])
                for t in sorted({r.q.type for r in test_results})
            },
            "all": score(all_results),
            "_results": all_results,
        }


def cache_replay(questions: list[Question], seed: int, requests: int = 1000) -> dict[str, Any]:
    """Replay realistic traffic: popular questions are asked far more often (Zipf, s=1.1),
    in the four language forms, with casing and punctuation noise. Only repeats of the
    same normalized question hit; a paraphrase in another language is a miss."""
    rng = random.Random(seed)
    groups = sorted({q.group for q in questions})
    rng.shuffle(groups)
    weights = [1 / (i + 1) ** 1.1 for i in range(len(groups))]
    by_group: dict[str, list[Question]] = defaultdict(list)
    for q in questions:
        by_group[q.group].append(q)
    seen: set[str] = set()
    hits = 0
    for _ in range(requests):
        g = rng.choices(groups, weights)[0]
        q = rng.choice(by_group[g])
        text = q.question
        if rng.random() < 0.3:
            text = text.lower().rstrip("?")
        key = cache_key(text, "corpus", "cfg")
        if key in seen:
            hits += 1
        seen.add(key)
    return {
        "requests": requests,
        "distinct_groups": len(groups),
        "zipf_s": 1.1,
        "hit_rate": round(hits / requests, 3),
    }


def build_bench_store(path: Path, manifest: Path, embedders: list[str]) -> SQLiteStore:
    if path.exists():
        path.unlink()
    store = SQLiteStore(path)
    ingest_manifest(store, manifest, [get_embedder(e) for e in embedders])
    return store


def run_offline(
    store: SQLiteStore, seed: int, embedders: list[str], cross_encoder: bool
) -> dict[str, Any]:
    started_at_commit = git_commit()
    questions = load_questions()
    check = verify(store, questions)
    if check["problems"]:
        raise SystemExit("ProBench verification failed:\n" + "\n".join(check["problems"]))
    suite = OfflineSuite(store, questions, seed)
    main_emb = embedders[-1] if len(embedders) > 1 else embedders[0]
    base = RetrievalConfig(embedder=main_emb, as_of=AS_OF)
    configs: list[tuple[str, RetrievalConfig]] = [
        ("main: hybrid + lexical rerank + rewrite", base),
        ("keyword only", replace(base, mode="keyword")),
        ("vector only", replace(base, mode="vector")),
        ("no reranker", replace(base, rerank="none")),
        ("no query rewrite", replace(base, rewrite=False)),
        ("no freshness", replace(base, freshness=False)),
    ]
    if cross_encoder:
        configs.append(("cross-encoder reranker", replace(base, rerank="cross-encoder")))
    for e in embedders:
        if e != main_emb:
            configs.append((f"embedder {e}", replace(base, embedder=e)))
            configs.append((f"vector only, embedder {e}", replace(base, embedder=e, mode="vector")))
    runs = []
    for name, cfg in configs:
        t = time.perf_counter()
        r = suite.run_config(name, cfg)
        r["seconds"] = round(time.perf_counter() - t, 1)
        print(
            f"  {name:42} test correct {r['test']['answer']['correct_rate']:.3f}  "
            f"abstain ok {r['test']['abstention']['correct_abstain_rate']:.3f}  "
            f"r@5 {r['test']['retrieval']['recall@5']:.3f}  ({r['seconds']} s)",
            flush=True,
        )
        runs.append(r)
    main = runs[0]
    details = [
        {
            "id": r.q.id,
            "language": r.q.language,
            "type": r.q.type,
            "split": r.q.split,
            "question": r.q.question,
            "gold_answer": r.q.gold_answer,
            "gold_sections": list(r.q.gold_sections),
            "top_sections": r.ranked_sections[:5],
            "support": round(r.support, 3),
            "abstained": r.answer.abstained,
            "answer": r.answer.text,
            "citations": [f"{c.doc_id}#{c.section_id}" for c in r.answer.citations],
            "correct": (not r.answer.abstained and facts_present(r.q.facts, r.answer.text))
            if r.q.answerable
            else r.answer.abstained,
            "total_ms": round(r.total_ms, 2),
        }
        for r in main["_results"]
    ]
    for r in runs:
        del r["_results"]
    review = write_review_sample(store, questions, seed)
    return {
        "meta": meta(
            commit=started_at_commit,
            saved_at_commit=git_commit(),
            seed=seed,
            suite="offline",
            provider="none (extractive)",
            model=None,
            embedders=embedders,
            as_of=AS_OF,
            corpus_version=store.corpus_version(),
            question_set="bench/probench.jsonl",
            note=(
                "Questions written by Claude and machine-checked against the source; "
                "not yet hand-checked by a human. Thresholds tuned on dev, reported "
                "on test."
            ),
        ),
        "verification": {k: v for k, v in check.items() if k != "cells"},
        "headline": {
            "split": "test",
            "config": main["config"],
            **{k: main["test"][k] for k in ("retrieval", "answer", "abstention")},
            "latency_ms": main["test"].get("latency_ms"),
            "cost_per_100_usd": 0.0,
        },
        "runs": runs,
        "cache_replay": cache_replay(questions, seed),
        "review_sample": str(review.relative_to(review.parents[1])),
        "questions": details,
    }


async def run_online(
    store: SQLiteStore,
    llm: LLM,
    embedder: str,
    threshold: float,
    split: str,
    limit: int | None,
    delay_s: float,
    claim_check: str = "full",
    rewrite: bool = True,
) -> dict[str, Any]:
    started_at_commit = git_commit()
    questions = [q for q in load_questions() if split == "all" or q.split == split]
    if limit:
        rng = random.Random(42)
        questions = sorted(rng.sample(questions, min(limit, len(questions))), key=lambda q: q.id)
    cfg = EngineConfig(
        retrieval=RetrievalConfig(embedder=embedder, as_of=AS_OF, rewrite=rewrite),
        abstain_threshold=threshold,
        claim_check=claim_check,  # type: ignore[arg-type]
        llm_timeout_s=60,
    )
    engine = Engine(store, cfg, llm)
    results: list[QResult] = []
    errors = 0
    for i, q in enumerate(questions):
        res = await engine.retrieve(q.question)
        ans, trace = await engine.answer(q.question)
        if trace.get("llm_error"):
            errors += 1
        results.append(
            QResult(
                q,
                section_ranks(res),
                res.support,
                ans,
                trace.get("retrieval_ms", 0.0),
                trace.get("total_ms", 0.0),
                trace.get("first_sentence_ms", 0.0),
                trace.get("cost_usd", 0.0),
                trace,
            )
        )
        print(
            f"  {i + 1}/{len(questions)} {q.id:28} {'abstain' if ans.abstained else ans.mode:10}"
            f" {trace.get('total_ms', 0):8.0f} ms {trace.get('llm_error', '')[:60]}",
            flush=True,
        )
        await asyncio.sleep(delay_s)
    s = score(results)
    s["llm_errors"] = errors
    tokens_in = sum(r.trace.get("input_tokens", 0) for r in results)
    tokens_out = sum(r.trace.get("output_tokens", 0) for r in results)
    details = [
        {
            "id": r.q.id,
            "language": r.q.language,
            "type": r.q.type,
            "question": r.q.question,
            "gold_answer": r.q.gold_answer,
            "abstained": r.answer.abstained,
            "mode": r.answer.mode,
            "answer": r.answer.text,
            "sentences": [{"text": x.text, "supported": x.supported} for x in r.answer.sentences],
            "citations": [f"{c.doc_id}#{c.section_id}" for c in r.answer.citations],
            "correct": (not r.answer.abstained and facts_present(r.q.facts, r.answer.text))
            if r.q.answerable
            else r.answer.abstained,
            "trace": {
                k: r.trace.get(k)
                for k in (
                    "total_ms",
                    "first_sentence_ms",
                    "input_tokens",
                    "output_tokens",
                    "llm_error",
                    "dropped_sentences",
                )
            },
        }
        for r in results
    ]
    return {
        "meta": meta(
            commit=started_at_commit,
            saved_at_commit=git_commit(),
            seed=42,
            suite="online",
            provider=llm.provider,
            model=llm.model,
            embedder=embedder,
            as_of=AS_OF,
            split=split,
            limit=limit,
            claim_check=claim_check,
            rewrite=rewrite,
            threshold=threshold,
            corpus_version=store.corpus_version(),
        ),
        "headline": {k: s[k] for k in ("retrieval", "answer", "abstention")}
        | {
            "latency_ms": s.get("latency_ms"),
            "cost_per_100_usd": s["cost_per_100_usd"],
            "llm_errors": errors,
        },
        "tokens": {"input": tokens_in, "output": tokens_out},
        "by_language": {
            lang: score([r for r in results if r.q.language == lang])
            for lang in ("en", "bn", "banglish", "mixed")
        },
        "by_type": {
            t: score([r for r in results if r.q.type == t])
            for t in sorted({r.q.type for r in results})
        },
        "questions": details,
    }


def save_result(name: str, data: dict[str, Any]) -> Path:
    return save(name, data)
