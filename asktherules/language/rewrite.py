"""Query rewriting: Banglish and Bangla to English, and English to Bangla.

The offline rewriter is deterministic and uses the domain glossary. It never removes the
user's words: it appends the matching terms of the other language, so keyword search and
vector search see both. An LLM rewriter can be layered on top when a key is present.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from asktherules.language.detect import detect_language
from asktherules.language.glossary import BN_INDEX, EN_TRIGGER_INDEX, LATIN_INDEX, Term
from asktherules.language.normalize import fold, normalize_text, raw_tokens, strip_bn_suffix
from asktherules.types import Language

_LATIN_SUFFIXES = ("gulo", "guli", "der", "er", "te", "ta", "ti", "e", "r")


@dataclass(slots=True)
class RewrittenQuery:
    original: str
    normalized: str
    language: Language
    english_terms: list[str] = field(default_factory=list)
    bangla_terms: list[str] = field(default_factory=list)

    @property
    def expanded(self) -> str:
        """Normalized question plus terms in the other language."""
        extra = " ".join(dict.fromkeys(self.english_terms + self.bangla_terms))
        return f"{self.normalized} {extra}".strip()

    @property
    def english_view(self) -> str:
        """Question as seen by an English index: original words plus English terms."""
        return f"{self.normalized} {' '.join(dict.fromkeys(self.english_terms))}".strip()


def _match_latin(token: str) -> Term | None:
    if token in LATIN_INDEX:
        return LATIN_INDEX[token]
    for suffix in _LATIN_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            stem = token[: -len(suffix)]
            if stem in LATIN_INDEX:
                return LATIN_INDEX[stem]
    return None


def _match_bangla(token: str) -> Term | None:
    folded = fold(token)
    if folded in BN_INDEX:
        return BN_INDEX[folded]
    stemmed = fold(strip_bn_suffix(token))
    return BN_INDEX.get(stemmed)


def rewrite_query(question: str, enabled: bool = True) -> RewrittenQuery:
    normalized = normalize_text(question)
    language = detect_language(question)
    result = RewrittenQuery(original=question, normalized=normalized, language=language)
    if not enabled:
        return result

    tokens = raw_tokens(normalized)
    english: list[str] = []
    bangla: list[str] = []
    is_english = language == "en"
    for i, tok in enumerate(tokens):
        term: Term | None
        if tok[0] >= "ঀ":
            term = _match_bangla(tok)
            # Two word Bangla phrases such as "শেষ সময়".
            if term is None and i + 1 < len(tokens):
                term = BN_INDEX.get(fold(f"{tok} {tokens[i + 1]}"))
            if term is not None:
                english.extend(term.english.split())
        else:
            term = _match_latin(tok)
            if term is not None and not is_english:
                english.extend(term.english.split())
            trigger = EN_TRIGGER_INDEX.get(tok)
            if trigger is not None:
                bangla.append(trigger.bangla[0])
            elif term is not None:
                bangla.append(term.bangla[0])
    # Keep only English terms the question did not already contain.
    present = set(tokens)
    result.english_terms = [t for t in dict.fromkeys(english) if t.lower() not in present]
    result.bangla_terms = list(dict.fromkeys(bangla))
    return result
