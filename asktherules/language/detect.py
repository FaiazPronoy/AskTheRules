"""Detect whether a question is English, Bangla script, romanized Bangla or a mix."""

from __future__ import annotations

import re

from asktherules.types import Language

_BN_CHAR = re.compile(r"[ঀ-৿]")
_LATIN_WORD = re.compile(r"[A-Za-z]+")

# Words that are common in romanized Bangla and rare in English.
BANGLISH_MARKERS = frozenset(
    [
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
        "keno",
        "kemne",
        "kivabe",
        "kibhabe",
        "kokhon",
        "kobe",
        "jodi",
        "tahole",
        "ar",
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
        "porle",
        "holo",
        "hoyeche",
        "thake",
        "thakbe",
        "taka",
        "koyta",
        "koyti",
        "ekta",
        "duita",
        "tin",
        "char",
        "kon",
        "konta",
        "kothay",
        "shob",
        "sob",
        "abar",
        "age",
        "agher",
        "ager",
        "baad",
        "bad",
        "dorkar",
        "dite",
        "hoile",
        "hole",
        "thakle",
        "chai",
        "chaile",
        "pabo",
        "pabe",
        "dibe",
        "dey",
        "deya",
        "neya",
        "nibo",
        "naki",
        "tai",
        "to",
    ]
)


def detect_language(text: str) -> Language:
    bn_chars = len(_BN_CHAR.findall(text))
    latin_words = _LATIN_WORD.findall(text)
    markers = sum(1 for w in latin_words if w.lower() in BANGLISH_MARKERS)
    # Course codes and grade letters are not evidence of English.
    english_words = [
        w
        for w in latin_words
        if w.lower() not in BANGLISH_MARKERS and len(w) > 1 and not w.isupper()
    ]
    if bn_chars:
        return "mixed" if english_words or markers else "bn"
    if markers >= 2 or (markers == 1 and len(latin_words) <= 4):
        return "banglish"
    return "en"
