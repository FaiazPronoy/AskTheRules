"""Query rewriting: Banglish and Bangla to English, and English to Bangla.

The offline rewriter is deterministic and uses the domain glossary. It never removes the
user's words: it appends the matching terms of the other language, so keyword search and
vector search see both. An LLM rewriter can be layered on top when a key is present.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from asktherules.language.detect import detect_language
from asktherules.language.glossary import BN_INDEX, EN_TRIGGER_INDEX, LATIN_INDEX, Term
from asktherules.language.normalize import (
    STOPWORDS,
    fold,
    index_tokens,
    normalize_text,
    raw_tokens,
    strip_bn_suffix,
)
from asktherules.types import Language

# Grammar words of romanized Bangla that carry no topic.
BANGLISH_STOPWORDS = frozenset(
    [
        "porle",
        "pore",
        "nite",
        "nibo",
        "nile",
        "ana",
        "ante",
        "kora",
        "kore",
        "jay",
        "jabe",
        "jaay",
        "koyta",
        "koyti",
        "koyjon",
        "kon",
        "konta",
        "kno",
        "keno",
        "lagbe",
        "lage",
        "chai",
        "chaile",
        "hoy",
        "hoile",
        "hole",
        "thake",
        "thakbe",
        "dey",
        "dei",
        "pabo",
        "pabe",
        "paoa",
        "paowa",
        "jonno",
        "jnno",
        "kmn",
        "kemon",
        "bolo",
        "bolen",
        "den",
        "dao",
        "korte",
        "korbo",
        "korsi",
        "korechi",
        "korlam",
        "ami",
        "amar",
        "amake",
        "apnar",
        "tomar",
        "shob",
        "sob",
        "ekhon",
        "akhon",
        "ekhane",
        "okhane",
        "theke",
        "porjonto",
        "moddhe",
        "modhe",
        "upor",
        "niche",
        "kotodin",
        "kototaka",
        "kobe",
        "koybar",
        "bar",
        "bar",
        "kotobar",
        "jodi",
        "tahole",
        "naki",
        "ache",
        "ase",
        "nai",
        "nei",
        "hobe",
        "howa",
        "hoyna",
        "hoy-na",
        "ta",
        "te",
        "er",
        "e",
        "r",
        "o",
        "ar",
    ]
)

_LATIN_SUFFIXES = ("gulo", "guli", "der", "er", "te", "ta", "ti", "e", "r")


@dataclass(slots=True)
class RewrittenQuery:
    original: str
    normalized: str
    language: Language
    english_terms: list[str] = field(default_factory=list)
    bangla_terms: list[str] = field(default_factory=list)
    # Each concept is a set of alternative surface forms; a passage covers the concept
    # when it contains any of them. Used for reranking and the abstention signal.
    concepts: list[tuple[str, ...]] = field(default_factory=list)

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
    tokens = raw_tokens(normalized)
    if not enabled:
        result.concepts = [(t,) for t in dict.fromkeys(tokens) if not _is_stop(t)]
        return result

    english: list[str] = []
    bangla: list[str] = []
    concepts: dict[str, tuple[str, ...]] = {}
    is_english = language == "en"
    for i, tok in enumerate(tokens):
        term: Term | None
        concept_term: Term | None = None
        if tok[0] >= "ঀ":
            term = _match_bangla(tok)
            # Two word Bangla phrases such as "শেষ সময়".
            if term is None and i + 1 < len(tokens):
                term = BN_INDEX.get(fold(f"{tok} {tokens[i + 1]}"))
            if term is not None:
                english.extend(term.english.split())
                concept_term = term
        else:
            term = _match_latin(tok)
            if term is not None and not is_english:
                english.extend(term.english.split())
            trigger = EN_TRIGGER_INDEX.get(tok)
            if trigger is not None:
                bangla.append(trigger.bangla[0])
            elif term is not None:
                bangla.append(term.bangla[0])
            concept_term = trigger or term
        if concept_term is not None:
            # Only the head English word is a form: the rest of the expansion helps search
            # but would make the concept too easy to cover ("course" for retake).
            forms = (
                concept_term.english.split()[0],
                *concept_term.english_triggers,
                *concept_term.bangla,
                *concept_term.banglish,
                tok,
            )
            concepts.setdefault(concept_term.english, tuple(dict.fromkeys(forms)))
        elif not _is_stop(tok):
            concepts.setdefault(tok, (tok,))
    # Keep only English terms the question did not already contain.
    present = set(tokens)
    result.english_terms = [t for t in dict.fromkeys(english) if t.lower() not in present]
    result.bangla_terms = list(dict.fromkeys(bangla))
    result.concepts = list(concepts.values())
    return result


def _is_stop(token: str) -> bool:
    # Numbers are not concepts: a number in a question may be a false premise, and
    # numbers are matched separately by the specific-term bonus.
    if token.replace(".", "").isdigit():
        return True
    return token in STOPWORDS or token in BANGLISH_STOPWORDS or not index_tokens(token)
