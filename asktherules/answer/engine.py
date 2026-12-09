"""The answer engine: retrieval, then a streamed generated answer or an extractive one.

`Engine.events(question)` yields dict events that the API forwards over SSE:
    status       {"state": "searching" | "writing" | "checking"}
    retrieved    passages found, support score, timings
    sentence     a checked sentence and its citations
    dropped      a generated sentence removed by the rule check
    flag         a shown sentence the entailment check judged unsupported
    fallback     the model failed; an extractive answer follows
    done         the full answer and the trace
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol

from asktherules.answer.claimcheck import entailment_check, rule_check
from asktherules.answer.common import make_citation, note
from asktherules.answer.extractive import DEFAULT_ABSTAIN_THRESHOLD, extractive_answer
from asktherules.answer.generate import build_prompt, parse_line
from asktherules.providers.llm import LLM, Usage, cost_usd
from asktherules.retrieval.retriever import RetrievalConfig, RetrievalResult, Retriever
from asktherules.retrieval.store import SQLiteStore
from asktherules.types import Answer, AnswerSentence, Citation, Passage

ClaimCheck = Literal["off", "rules", "full"]


class SpendGuard(Protocol):
    def reserve(self, usd: float) -> bool: ...
    def release(self, usd: float) -> None: ...
    def record(self, usd: float) -> None: ...


# Worst case tokens for one answer plus its entailment check, used to reserve budget.
RESERVE_USAGE = Usage(input_tokens=8000, output_tokens=600)


@dataclass(slots=True)
class EngineConfig:
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    abstain_threshold: float = DEFAULT_ABSTAIN_THRESHOLD
    # With a model, retrieval support below this skips the model call and abstains.
    generate_floor: float = 0.25
    claim_check: ClaimCheck = "full"
    max_sources: int = 6
    llm_timeout_s: float = 20.0


def answer_to_dict(a: Answer) -> dict[str, Any]:
    d = asdict(a)
    d["text"] = a.text
    return d


class Engine:
    def __init__(
        self,
        store: SQLiteStore,
        cfg: EngineConfig | None = None,
        llm: LLM | None = None,
        spend: SpendGuard | None = None,
    ) -> None:
        self.store = store
        self.cfg = cfg or EngineConfig()
        self.retriever = Retriever(store)
        self.llm = llm
        self.spend = spend

    async def retrieve(self, question: str) -> RetrievalResult:
        return await asyncio.to_thread(self.retriever.search, question, self.cfg.retrieval)

    async def answer(self, question: str) -> tuple[Answer, dict[str, Any]]:
        final: dict[str, Any] = {}
        async for ev in self.events(question):
            if ev["type"] == "done":
                final = ev
        return final["_answer"], final["trace"]

    async def events(self, question: str) -> AsyncIterator[dict[str, Any]]:
        t0 = time.perf_counter()
        trace: dict[str, Any] = {"trace_id": uuid.uuid4().hex[:16], "question_chars": len(question)}
        yield {"type": "status", "state": "searching"}
        result = await self.retrieve(question)
        corpus_version = self.store.corpus_version()
        trace.update(
            {
                "retrieval_ms": round(result.timings_ms.get("total", 0.0), 2),
                "rerank_ms": round(result.timings_ms.get("rerank", 0.0), 2),
                "retrieval_detail_ms": {k: round(v, 2) for k, v in result.timings_ms.items()},
                "support": round(result.support, 4),
                "reranker": result.reranker,
                "language": result.query.language,
                "corpus_version": corpus_version,
                "retrieval_config": self.cfg.retrieval.label(),
            }
        )
        if result.rerank_error:
            trace["rerank_error"] = result.rerank_error
        yield {
            "type": "retrieved",
            "language": result.query.language,
            "support": round(result.support, 3),
            "count": len(result.passages),
            "rewritten": result.query.expanded,
            "timings_ms": trace["retrieval_detail_ms"],
        }

        answer: Answer | None = None
        reason: str | None = None
        held = cost_usd(self.llm.provider, RESERVE_USAGE) if self.llm is not None else 0.0
        if self.llm is None:
            reason = None
        elif result.support < self.cfg.generate_floor:
            reason = None  # nothing to ground an answer on: abstain without paying
        elif self.spend is not None and not self.spend.reserve(held):
            reason = "daily spend cap reached"
        else:
            gen = self._generate(result, corpus_version, trace, t0)
            try:
                async for ev in gen:
                    if ev["type"] == "_answer":
                        answer = ev["answer"]
                    else:
                        yield ev
            except Exception as exc:  # any model failure falls back to extractive
                reason = f"{type(exc).__name__}: {str(exc)[:120]}".strip()
                trace["llm_error"] = reason
                yield {"type": "fallback", "reason": reason}
                answer = None
            finally:
                if self.spend is not None:
                    self.spend.release(held)

        if answer is None:
            idf = self.retriever.idf()
            answer = extractive_answer(result, idf, corpus_version, self.cfg.abstain_threshold)
            if reason and not answer.abstained:
                # The quote-mode note says no model is configured; here one is, it failed.
                plain = note("extractive", answer.language)
                answer.notes = [n for n in answer.notes if n != plain]
                # Users see the kind of failure only; the full provider message stays in
                # the trace.
                short = reason.split(":", 1)[0]
                answer.notes.insert(0, note("fallback", answer.language, reason=short))
                answer.fallback_reason = reason
            elif reason:
                answer.fallback_reason = reason
            if self.llm is not None and result.support < self.cfg.generate_floor:
                answer.abstained = True
                answer.sentences = []
            for i, s in enumerate(answer.sentences):
                if i == 0:
                    trace["first_sentence_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                yield {
                    "type": "sentence",
                    "index": i,
                    "text": s.text,
                    "citations": s.citations,
                    "new_citations": [asdict(c) for c in answer.citations if c.n in s.citations],
                }
        trace["total_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        trace.setdefault("first_sentence_ms", trace["total_ms"])
        trace["mode"] = answer.mode
        trace["abstained"] = answer.abstained
        yield {"type": "done", "answer": answer_to_dict(answer), "trace": trace, "_answer": answer}

    async def _generate(
        self, result: RetrievalResult, corpus_version: str, trace: dict[str, Any], t0: float
    ) -> AsyncIterator[dict[str, Any]]:
        if self.llm is None:
            raise RuntimeError("no model configured")
        llm = self.llm
        rq = result.query
        sources: list[Passage] = result.passages[: self.cfg.max_sources]
        system, user, injected = build_prompt(rq.original, rq.language, sources)
        usage = Usage()
        trace.update({"provider": llm.provider, "model": llm.model})
        yield {"type": "status", "state": "writing"}

        display: dict[int, Citation] = {}  # source number -> citation shown
        sentences: list[AnswerSentence] = []
        cited_texts: list[list[str]] = []
        dropped = 0
        abstain = False
        buffer = ""
        first_token: float | None = None

        def handle(line: str) -> dict[str, Any] | None:
            nonlocal dropped, abstain
            parsed = parse_line(line, len(sources))
            if parsed is None:
                return None
            if parsed.abstain:
                abstain = True
                return None
            texts = [sources[s - 1].chunk.text for s in parsed.sources]
            if self.cfg.claim_check != "off":
                check = rule_check(parsed.text, texts)
                if not check.ok:
                    dropped += 1
                    return {"type": "dropped", "text": parsed.text, "reason": check.reason}
            elif not parsed.sources:
                dropped += 1
                return {"type": "dropped", "text": parsed.text, "reason": "no citation"}
            new: list[Citation] = []
            for s in parsed.sources:
                if s not in display:
                    display[s] = make_citation(len(display) + 1, sources[s - 1])
                    new.append(display[s])
            for s in parsed.sources:
                c = display[s]
                start = c.text.find(parsed.text)
                if start >= 0:
                    c.highlight.append((start, start + len(parsed.text)))
            nums = [display[s].n for s in parsed.sources]
            sentences.append(AnswerSentence(parsed.text, nums))
            cited_texts.append(texts)
            if len(sentences) == 1:
                trace["first_sentence_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "type": "sentence",
                "index": len(sentences) - 1,
                "text": parsed.text,
                "citations": nums,
                "new_citations": [asdict(c) for c in new],
            }

        stream = llm.stream(system, user, usage)
        try:
            async with asyncio.timeout(self.cfg.llm_timeout_s):
                async for piece in stream:
                    if first_token is None:
                        first_token = time.perf_counter()
                        trace["llm_first_token_ms"] = round((first_token - t0) * 1000, 2)
                    buffer += piece
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        ev = handle(line)
                        if ev:
                            yield ev
                ev = handle(buffer)
                if ev:
                    yield ev
        finally:
            trace.update({"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens})
            cost = cost_usd(llm.provider, usage)
            trace["cost_usd"] = round(cost, 6)
            if self.spend is not None:
                self.spend.record(cost)

        lang = rq.language
        notes: list[str] = []
        if abstain or not sentences:
            closest = [make_citation(i + 1, p) for i, p in enumerate(result.passages[:3])]
            ans = Answer(
                rq.original,
                lang,
                "generated",
                True,
                [],
                [],
                notes=[note("abstain", lang)],
                closest=closest,
                corpus_version=corpus_version,
                provider=llm.provider,
                model=llm.model,
            )
            trace["dropped_sentences"] = dropped
            yield {"type": "_answer", "answer": ans}
            return

        if self.cfg.claim_check == "full":
            yield {"type": "status", "state": "checking"}
            judge_usage = Usage()
            try:
                async with asyncio.timeout(self.cfg.llm_timeout_s):
                    verdicts = await entailment_check(
                        llm,
                        [(s.text, t) for s, t in zip(sentences, cited_texts, strict=True)],
                        judge_usage,
                    )
                for i, v in enumerate(verdicts):
                    if v is False:
                        sentences[i].supported = False
                        sentences[i].check_note = "not supported by the cited text"
                        yield {"type": "flag", "index": i, "supported": False}
                trace["judge_calls"] = 1
            except Exception as exc:  # the check failing must not hide the answer
                trace["judge_error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
            finally:
                cost = cost_usd(llm.provider, judge_usage)
                trace["input_tokens"] += judge_usage.input_tokens
                trace["output_tokens"] += judge_usage.output_tokens
                trace["cost_usd"] = round(trace["cost_usd"] + cost, 6)
                if self.spend is not None:
                    self.spend.record(cost)

        # Name the older rule when a superseded source was cited or a notice was used.
        for src_no, cit in list(display.items()):
            p = sources[src_no - 1]
            for old_id in p.supersedes:
                old_no = next((i + 1 for i, q in enumerate(sources) if q.chunk.id == old_id), None)
                if old_no is None:
                    continue
                if old_no not in display:
                    display[old_no] = make_citation(len(display) + 1, sources[old_no - 1])
                notes.append(
                    note(
                        "current_rule",
                        lang,
                        new=p.doc_title,
                        new_date=p.effective_date,
                        old=f"{sources[old_no - 1].doc_title}, "
                        f"{sources[old_no - 1].chunk.section_title}",
                        old_date=sources[old_no - 1].effective_date,
                    )
                    + f" [{display[old_no].n}]"
                )
                break
            del cit
        if dropped:
            notes.append(note("dropped", lang, n=dropped))
        if injected:
            notes.append(note("injection", lang, n=injected))
        trace["dropped_sentences"] = dropped
        ans = Answer(
            rq.original,
            lang,
            "generated",
            False,
            sentences,
            sorted(display.values(), key=lambda c: c.n),
            notes=list(dict.fromkeys(notes)),
            corpus_version=corpus_version,
            provider=llm.provider,
            model=llm.model,
        )
        yield {"type": "_answer", "answer": ans}
