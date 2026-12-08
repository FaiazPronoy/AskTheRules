"""Extractive answers: the best supporting sentences, quoted exactly, with citations.

Used with no API key, and as the fallback when the model fails. Every sentence is copied
from a passage, so it is supported by construction; the risk moves to choosing the
right sentence and to abstaining correctly.
"""

from __future__ import annotations

from asktherules.answer.common import make_citation, note
from asktherules.answer.injection import is_instruction, split_sentences
from asktherules.retrieval.rerank import IdfTable, concept_coverage, specific_bonus
from asktherules.retrieval.retriever import RetrievalResult
from asktherules.types import Answer, AnswerSentence, Citation, Passage

DEFAULT_ABSTAIN_THRESHOLD = 0.5


def _closest(passages: list[Passage], k: int = 3) -> list[Citation]:
    return [make_citation(i + 1, p) for i, p in enumerate(passages[:k])]


def extractive_answer(
    result: RetrievalResult,
    idf: IdfTable,
    corpus_version: str,
    threshold: float = DEFAULT_ABSTAIN_THRESHOLD,
    max_sentences: int = 2,
) -> Answer:
    rq = result.query
    language = rq.language
    passages = result.passages
    injected = 0
    if not passages or result.support < threshold:
        return Answer(
            rq.original,
            language,
            "extractive",
            True,
            [],
            [],
            notes=[note("abstain", language)],
            closest=_closest(passages),
            corpus_version=corpus_version,
        )

    # Score sentences in the top passages: mostly on the sentence itself, partly on its
    # document and section context. A sentence from a section that a newer notice amends
    # is penalised but allowed, because notices often change one rule of a section only.
    scored: list[tuple[float, int, str, Passage]] = []
    pool = passages[:6]
    for rank, p in enumerate(pool):
        context = f"{p.doc_title}. {p.chunk.section_title}. "
        for s in split_sentences(p.chunk.text):
            if is_instruction(s):
                injected += 1
                continue
            own = concept_coverage(rq.concepts, s, idf)
            ctx = concept_coverage(rq.concepts, context + s, idf)
            score = 0.65 * own + 0.35 * ctx + specific_bonus(rq.normalized, s)
            score -= 0.02 * rank
            if p.superseded_by:
                score -= 0.2
            if p.chunk.section_id == "intro":
                score -= 0.3
            scored.append((score, rank, s, p))
    if not scored or max(x[0] for x in scored) <= 0:
        return Answer(
            rq.original,
            language,
            "extractive",
            True,
            [],
            [],
            notes=[note("abstain", language)],
            closest=_closest(passages),
            corpus_version=corpus_version,
        )
    scored.sort(key=lambda x: -x[0])
    best = scored[0]
    chosen = [best]
    for cand in scored[1:]:
        if len(chosen) >= max_sentences:
            break
        if cand[2] != best[2] and cand[0] >= 0.85 * best[0] and cand[0] > 0.3:
            chosen.append(cand)

    citations: dict[str, Citation] = {}
    used_sentences: dict[str, list[str]] = {}
    for _, _, s, p in chosen:
        used_sentences.setdefault(p.chunk.id, []).append(s)
    sentences: list[AnswerSentence] = []
    notes: list[str] = []
    for _, _, s, p in chosen:
        if p.chunk.id not in citations:
            citations[p.chunk.id] = make_citation(len(citations) + 1, p, used_sentences[p.chunk.id])
        sentences.append(AnswerSentence(s, [citations[p.chunk.id].n]))
        # Name the older rule this passage replaces.
        for old_id in p.supersedes:
            old = next((q for q in passages if q.chunk.id == old_id), None)
            if old is None or old.chunk.id in citations:
                continue
            citations[old.chunk.id] = make_citation(len(citations) + 1, old)
            notes.append(
                note(
                    "current_rule",
                    language,
                    new=p.doc_title,
                    new_date=p.effective_date,
                    old=f"{old.doc_title}, {old.chunk.section_title}",
                    old_date=old.effective_date,
                )
                + f" [{citations[old.chunk.id].n}]"
            )
        # A sentence from an amended section: point at the notice that changed it.
        if p.superseded_by:
            newer = next(
                (
                    q
                    for q in passages
                    if q.chunk.doc_id == p.superseded_by and p.chunk.id in q.supersedes
                ),
                None,
            )
            if newer is not None and newer.chunk.id not in citations:
                citations[newer.chunk.id] = make_citation(len(citations) + 1, newer)
                notes.append(
                    note("amended", language, new=newer.doc_title, new_date=newer.effective_date)
                    + f" [{citations[newer.chunk.id].n}]"
                )
    notes.append(note("extractive", language))
    if injected:
        notes.append(note("injection", language, n=injected))
    return Answer(
        rq.original,
        language,
        "extractive",
        False,
        sentences,
        sorted(citations.values(), key=lambda c: c.n),
        notes=notes,
        corpus_version=corpus_version,
    )
