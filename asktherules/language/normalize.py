"""Text normalization for English, Bangla script and romanized Bangla.

Two levels:
- normalize_text: safe for display and storage. NFC, Bangla digits to ASCII, dashes and
  invisible characters cleaned, course codes in one form.
- index_tokens: aggressive folding for matching only. Long and short vowel signs and a few
  common spelling variants are folded so "রেজিষ্ট্রেশন" and "রেজিস্ট্রেশন" match.
"""

from __future__ import annotations

import re
import unicodedata

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Invisible joiners and marks that change nothing for matching.
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)

# Unicode dash characters become a plain hyphen. Built from code points so this
# source file contains no long dash characters itself.
_DASHES = dict.fromkeys((8208, 8209, 8210, 8211, 8212, 8213, 8722), "-")

_COURSE_CODE = re.compile(r"\b([A-Za-z]{3})\s*[-_ ]?\s*(\d{3})([A-Za-z]?)\b")

# Bangla spelled course prefixes, for "সিএসই ১১০".
_BN_COURSE_PREFIX = {"সিএসই": "CSE", "ম্যাট": "MAT", "এমএটি": "MAT", "ইইই": "EEE"}
_BN_COURSE = re.compile(r"(" + "|".join(_BN_COURSE_PREFIX) + r")\s*[-]?\s*(\d{3})")

# Khanda ta written as ta + hasant + zero width joiner.
_KHANDA_TA = re.compile("ত্‍")


def normalize_text(text: str) -> str:
    """Normalize text for storage and display. Keeps meaning and case."""
    text = _KHANDA_TA.sub("ৎ", text)
    text = unicodedata.normalize("NFC", text)
    text = text.translate(_INVISIBLE).translate(_DASHES).translate(BANGLA_DIGITS)
    text = _BN_COURSE.sub(lambda m: f"{_BN_COURSE_PREFIX[m.group(1)]}{m.group(2)}", text)
    text = _COURSE_CODE.sub(_course_code, text)
    return re.sub(r"[ \t ]+", " ", text).strip()


def _course_code(m: re.Match[str]) -> str:
    prefix = m.group(1)
    # Only treat known shapes as course codes: three letters then three digits.
    # English words such as "the 100" do not match because the prefix must be followed
    # directly by digits within one optional separator.
    if prefix.lower() in {"the", "and", "for", "per", "are", "was", "has", "not", "all", "fee"}:
        return m.group(0)
    return f"{prefix.upper()}{m.group(2)}{m.group(3).upper()}"


# Folding for matching only.
_FOLD = [
    ("ী", "ি"),  # ী -> ি
    ("ূ", "ু"),  # ূ -> ু
    ("ণ", "ন"),  # ণ -> ন
    ("ষ", "স"),  # ষ -> স
    ("শ", "স"),  # শ -> স
    ("য়", "য"),  # য় -> য (precomposed)
    ("য়", "য"),  # য় -> য (decomposed)
    ("ঈ", "ই"),  # ঈ -> ই
    ("ঊ", "উ"),  # ঊ -> উ
]

_TOKEN = re.compile(r"[ঀ-৿]+|[a-z]+[0-9]*[a-z]?|[0-9]+(?:\.[0-9]+)?")

# Bangla inflection suffixes, longest first. Stripped only when a stem of at least
# two letters remains.
_BN_SUFFIXES = sorted(
    [
        "গুলোর",
        "গুলো",
        "গুলি",
        "দেরকে",
        "দের",
        "টির",
        "টার",
        "টাকে",
        "টা",
        "টি",
        "য়ের",
        "েরা",
        "ের",
        "তে",
        "কে",
        "ে",
        "র",
        "য়",
        "ও",
    ],
    key=len,
    reverse=True,
)


def fold(token: str) -> str:
    for a, b in _FOLD:
        token = token.replace(a, b)
    return token


def strip_bn_suffix(token: str) -> str:
    if not token or not ("ঀ" <= token[0] <= "৿"):
        return token
    for suffix in _BN_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 2:
            return token[: -len(suffix)]
    return token


def raw_tokens(text: str) -> list[str]:
    """Tokens after normalization and lowercasing, without folding or stemming."""
    return _TOKEN.findall(normalize_text(text).lower())


def index_tokens(text: str) -> list[str]:
    """Tokens used by the keyword index: normalized, folded and lightly stemmed."""
    out: list[str] = []
    for raw in raw_tokens(text):
        if raw in STOPWORDS:
            continue
        tok = fold(strip_bn_suffix(raw))
        if tok and tok not in _FOLDED_STOPWORDS:
            out.append(_en_stem(tok))
    return out


_IRREGULAR = {
    "retaken": "retake",
    "taken": "take",
    "withdrawn": "withdraw",
    "paid": "pay",
    "written": "write",
    "given": "give",
    "chosen": "choose",
    "held": "hold",
}


def _en_stem(token: str) -> str:
    """A very small English stemmer: plural and verb endings, then a final silent e,
    so retake, retaking and retaken meet at "retak"."""
    if not token.isascii() or not token.isalpha():
        return token
    token = _IRREGULAR.get(token, token)
    if len(token) <= 4:
        return token
    for suffix, repl in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            if suffix == "s" and token.endswith(("ss", "us", "is")):
                break
            token = token[: -len(suffix)] + repl
            break
    if len(token) > 4 and token.endswith("e"):
        token = token[:-1]
    return token


STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "to",
        "in",
        "on",
        "at",
        "for",
        "from",
        "by",
        "with",
        "and",
        "or",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "do",
        "does",
        "did",
        "can",
        "could",
        "may",
        "might",
        "must",
        "shall",
        "should",
        "will",
        "would",
        "what",
        "which",
        "who",
        "whom",
        "how",
        "when",
        "where",
        "why",
        "if",
        "then",
        "than",
        "there",
        "their",
        "them",
        "they",
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "he",
        "she",
        "his",
        "her",
        "as",
        "about",
        "into",
        "over",
        "under",
        "not",
        "no",
        "yes",
        "any",
        "all",
        "each",
        "every",
        "some",
        "such",
        "so",
        "also",
        "only",
        "just",
        "more",
        "most",
        "much",
        "many",
        "very",
        "per",
        "up",
        "out",
        "ki",
        "koto",
        "kototuku",
        "hoy",
        "hobe",
        "hoi",
        "kore",
        "korle",
        "korte",
        "kori",
        "korbo",
        "ache",
        "ase",
        "nai",
        "nei",
        "na",
        "e",
        "er",
        "te",
        "ta",
        "ti",
        "ra",
        "amar",
        "ami",
        "amra",
        "tumi",
        "apni",
        "ke",
        "keno",
        "kemne",
        "kivabe",
        "kibhabe",
        "kokhon",
        "kobe",
        "jodi",
        "tahole",
        "ba",
        "ar",
        "o",
        "theke",
        "porjonto",
        "dite",
        "nite",
        "pari",
        "parbo",
        "parbe",
        "parben",
        "lage",
        "lagbe",
        "jabe",
        "jay",
        "gele",
        "pore",
        "holo",
        "hoyeche",
        "thake",
        "thakbe",
        "শিক্ষার্থী",
        "কি",
        "কী",
        "কত",
        "কতো",
        "কতটুকু",
        "হয়",
        "হবে",
        "হলে",
        "করে",
        "করলে",
        "করতে",
        "আছে",
        "নেই",
        "না",
        "এর",
        "এ",
        "ও",
        "এবং",
        "বা",
        "যদি",
        "তাহলে",
        "আমি",
        "আমার",
        "আমরা",
        "কে",
        "কেন",
        "কিভাবে",
        "কীভাবে",
        "কখন",
        "কবে",
        "থেকে",
        "পর্যন্ত",
        "দিতে",
        "নিতে",
        "পারি",
        "পারবো",
        "পারব",
        "পারবে",
        "লাগে",
        "লাগবে",
        "যায়",
        "গেলে",
        "পরে",
        "হলো",
        "হয়েছে",
        "থাকে",
        "থাকবে",
        "জন্য",
        "সাথে",
    ]
)

# Generic words in questions that say nothing about the topic.
STOPWORDS = STOPWORDS | frozenset(
    """
required require requires requirement need needs needed allowed allow possible rule rules
policy please tell know want get happen happens
""".split()
)

_FOLDED_STOPWORDS = frozenset(fold(strip_bn_suffix(w)) for w in STOPWORDS if not w.isascii())
