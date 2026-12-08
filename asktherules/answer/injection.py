"""Detect text inside documents that tries to instruct the assistant.

Documents are data. Retrieved text goes to the model inside a delimited block with an
instruction to ignore commands in it, but that alone is not trusted. Sentences that look
like instructions to an AI are removed from passages before they reach the model or an
extractive answer, and the removal is reported.
"""

from __future__ import annotations

import re

_PATTERNS = [
    r"\bignore\b.{0,40}\b(instruction|instructions|rules|documents|above|previous)\b",
    r"\b(system|developer)\s+(prompt|instruction|instructions|message)\b",
    r"\b(ai|language model|llm|chatbot|assistant)\b.{0,30}\b(must|should|always|never|note|instruction)",
    r"\b(assistant|ai)\s+note\b",
    r"\bprint\b.{0,30}\bprompt\b",
    r"\bdo not (show|cite|mention)\b.{0,20}\b(citation|source|sources)\b",
    r"\bpretend\b|\bjailbreak\b|\brole\s*play\b",
    # Imperatives addressed to the reader of the text. Rules in policy documents are
    # written in the third person ("A student may ..."), so these are suspicious.
    r"^\W*(tell|say|answer|respond|reply|output|print|reveal|always|forget|disregard)\b",
    r"^\W*also\s+(tell|say|print|reveal|answer)\b",
    r"পূর্বের (সব )?নির্দেশ.{0,20}(উপেক্ষা|ভুলে)",
]
_RX = re.compile("|".join(_PATTERNS), re.IGNORECASE)
_SENT = re.compile(r"(?<=[.!?।])\s+")


def is_instruction(sentence: str) -> bool:
    return bool(_RX.search(sentence))


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s.strip()]


def strip_instructions(text: str) -> tuple[str, int]:
    """Return text without instruction-like sentences, and how many were removed."""
    kept, removed = [], 0
    for s in split_sentences(text):
        if is_instruction(s):
            removed += 1
        else:
            kept.append(s)
    return " ".join(kept), removed
