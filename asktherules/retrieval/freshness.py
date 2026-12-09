"""Which rule is current.

A notice declares the sections it amends. When a retrieved passage comes from an amended
section and the notice is already in effect, the notice passage is placed before it and
the old passage is marked as superseded. When only the notice is retrieved, the amended
section is added after it so the answer can name the older rule.
"""

from __future__ import annotations

import datetime as dt

from asktherules.retrieval.store import SQLiteStore
from asktherules.types import DocumentMeta, Passage


def amendments_index(
    metas: dict[str, DocumentMeta], as_of: str
) -> tuple[dict[tuple[str, str], list[DocumentMeta]], dict[str, list[tuple[str, str]]]]:
    """(doc, section) -> amending notices newest first; notice id -> amended sections."""
    by_target: dict[tuple[str, str], list[DocumentMeta]] = {}
    by_notice: dict[str, list[tuple[str, str]]] = {}
    for m in metas.values():
        if m.effective_date > as_of:
            continue
        for a in m.amends:
            target = metas.get(a.doc)
            if target is None or target.effective_date > m.effective_date:
                continue
            by_target.setdefault((a.doc, a.section), []).append(m)
            by_notice.setdefault(m.id, []).append((a.doc, a.section))
    for notices in by_target.values():
        notices.sort(key=lambda n: n.effective_date, reverse=True)
    return by_target, by_notice


def _passages_for(
    store: SQLiteStore,
    metas: dict[str, DocumentMeta],
    doc_id: str,
    section_id: str | None,
    score: float,
) -> list[Passage]:
    meta = metas.get(doc_id)
    if meta is None:  # deleted while this question was answered
        return []
    if section_id is None:
        chunks = [c for c in store.chunks_for_doc(doc_id) if c.section_id != "intro"]
        # A bilingual notice has the rule in each language; keep both.
    else:
        chunks = store.chunks_for_section(doc_id, section_id)
    return [Passage(c, meta.title, meta.effective_date, meta.kind, score=score) for c in chunks]


def apply_freshness(
    store: SQLiteStore, passages: list[Passage], as_of: str | None = None, enabled: bool = True
) -> list[Passage]:
    if not enabled or not passages:
        return passages
    as_of = as_of or dt.date.today().isoformat()
    metas = store.all_meta()
    by_target, by_notice = amendments_index(metas, as_of)
    out: list[Passage] = []
    seen: set[str] = set()

    def push(p: Passage) -> None:
        if p.chunk.id not in seen:
            seen.add(p.chunk.id)
            out.append(p)

    present = {p.chunk.id: p for p in passages}
    for p in passages:
        key = (p.chunk.doc_id, p.chunk.section_id)
        notices = by_target.get(key)
        if notices:
            newest = notices[0]
            p.superseded_by = newest.id
            notice_passages = [
                present.get(n.chunk.id, n)
                for n in _passages_for(store, metas, newest.id, None, p.score)
            ]
            for n in notice_passages:
                n.supersedes = sorted({*n.supersedes, p.chunk.id})
                if n.rerank_score is None:
                    n.rerank_score = p.rerank_score
                push(n)
            push(p)
            continue
        if p.chunk.doc_id in by_notice and p.chunk.section_id != "intro":
            push(p)
            for doc_id, section_id in by_notice[p.chunk.doc_id]:
                for old in _passages_for(store, metas, doc_id, section_id, p.score * 0.9):
                    old = present.get(old.chunk.id, old)
                    old.superseded_by = p.chunk.doc_id
                    p.supersedes = sorted({*p.supersedes, old.chunk.id})
                    push(old)
            continue
        push(p)
    return out
