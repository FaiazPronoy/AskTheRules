"""ProBench questions and the rule-based fact matcher."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from asktherules.answer.claimcheck import numbers_in
from asktherules.language.normalize import normalize_text

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "bench" / "probench.jsonl"


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    group: str
    language: str
    type: str
    question: str
    answerable: bool
    gold_sections: tuple[str, ...]
    facts: tuple[tuple[str, ...], ...]
    gold_answer: str
    split: str
    hand_checked: bool


def load_questions(path: Path = QUESTIONS) -> list[Question]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        out.append(
            Question(
                id=d["id"],
                group=d["group"],
                language=d["language"],
                type=d["type"],
                question=d["question"],
                answerable=d["answerable"],
                gold_sections=tuple(d["gold_sections"]),
                facts=tuple(tuple(g) for g in d["facts"]),
                gold_answer=d["gold_answer"],
                split=d["split"],
                hand_checked=bool(d.get("hand_checked")),
            )
        )
    return out


def _is_number(s: str) -> bool:
    return bool(re.fullmatch(r"[\d.,০-৯]+", s))


def fact_present(alternatives: tuple[str, ...] | list[str], text: str) -> bool:
    norm = normalize_text(text).lower()
    nums = numbers_in(text)
    for alt in alternatives:
        a = normalize_text(alt).lower()
        if _is_number(alt):
            if numbers_in(alt) & nums and numbers_in(alt) <= nums:
                return True
        elif len(a) <= 2:
            # Grade letters such as F, W, B or D- must stand alone.
            if re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9+\-])", norm):
                return True
        elif a in norm:
            return True
    return False


def facts_present(facts: tuple[tuple[str, ...], ...], text: str) -> bool:
    return all(fact_present(group, text) for group in facts)
