"""Second pass over ProBench: check every question against the source documents.

Checks: gold sections exist; for answerable questions every fact group appears in the
text of at least one gold section; unanswerable questions have no gold. Also writes the
review sample the owner can hand-check (100 test questions, stratified by language).
"""

from __future__ import annotations

import csv
import random
from collections import Counter
from pathlib import Path
from typing import Any

from asktherules.bench.dataset import ROOT, Question, fact_present, load_questions
from asktherules.retrieval.store import SQLiteStore


def verify(store: SQLiteStore, questions: list[Question]) -> dict[str, Any]:
    problems: list[str] = []
    section_text: dict[str, str] = {}
    for q in questions:
        texts = []
        for key in q.gold_sections:
            if key not in section_text:
                doc, _, section = key.partition("#")
                chunks = store.chunks_for_section(doc, section)
                section_text[key] = " ".join(c.text for c in chunks)
            if not section_text[key]:
                problems.append(f"{q.id}: gold section {key} not found")
            texts.append(section_text[key])
        if q.answerable:
            if not q.gold_sections or not q.facts:
                problems.append(f"{q.id}: answerable but no gold or facts")
            joined = " ".join(texts)
            for group in q.facts:
                if not fact_present(group, joined):
                    problems.append(f"{q.id}: no fact of {group[:3]} in gold text")
        elif q.gold_sections or q.facts:
            problems.append(f"{q.id}: unanswerable but has gold")
    by = Counter((q.language, q.type) for q in questions)
    return {
        "questions": len(questions),
        "groups": len({q.group for q in questions}),
        "problems": problems,
        "by_language": dict(Counter(q.language for q in questions)),
        "by_type": dict(Counter(q.type for q in questions)),
        "by_split": dict(Counter(q.split for q in questions)),
        "unanswerable_share": round(sum(not q.answerable for q in questions) / len(questions), 3),
        "cells": {f"{k[0]}/{k[1]}": v for k, v in sorted(by.items())},
    }


def write_review_sample(
    store: SQLiteStore,
    questions: list[Question],
    seed: int,
    path: Path = ROOT / "bench" / "review_sample.csv",
    n: int = 100,
) -> Path:
    """A stratified sample for a human to check: 25 per language from the test split.
    It quotes at most 300 characters of the gold passage, from the fictional corpus.
    Marks and notes already in the file are kept, so a bench run never erases a review."""
    kept: dict[str, tuple[str, str]] = {}
    if path.exists():
        with path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                kept[row["id"]] = (row.get("reviewer_ok (y/n)", ""), row.get("reviewer_note", ""))
    rng = random.Random(seed)
    sample: list[Question] = []
    for lang in ("en", "bn", "banglish", "mixed"):
        pool = [q for q in questions if q.language == lang and q.split == "test"]
        sample += rng.sample(pool, min(n // 4, len(pool)))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "id",
                "language",
                "type",
                "question",
                "gold_answer",
                "gold_sections",
                "gold_text_excerpt",
                "reviewer_ok (y/n)",
                "reviewer_note",
            ]
        )
        for q in sample:
            excerpt = " | ".join(
                " ".join(c.text for c in store.chunks_for_section(*k.split("#", 1)))[:300]
                for k in q.gold_sections
            )
            w.writerow(
                [
                    q.id,
                    q.language,
                    q.type,
                    q.question,
                    q.gold_answer,
                    ";".join(q.gold_sections),
                    excerpt,
                    *kept.get(q.id, ("", "")),
                ]
            )
    return path


if __name__ == "__main__":
    import json
    import sys

    from asktherules.config import get_settings
    from asktherules.service import ensure_corpus, open_store

    settings = get_settings()
    st = open_store(settings)
    ensure_corpus(st, settings)
    qs = load_questions()
    report = verify(st, qs)
    print(
        json.dumps({k: v for k, v in report.items() if k != "cells"}, indent=2, ensure_ascii=False)
    )
    sys.exit(1 if report["problems"] else 0)
