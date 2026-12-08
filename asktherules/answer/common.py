"""Shared helpers: citations, highlights and short notes in the user's language mix."""

from __future__ import annotations

from asktherules.answer.injection import split_sentences, strip_instructions
from asktherules.types import Citation, Language, Passage

NOTES: dict[str, dict[Language, str]] = {
    "current_rule": {
        "en": "Current rule: {new} ({new_date}) replaces the earlier rule in {old} ({old_date}).",
        "bn": "বর্তমান নিয়ম: {new} ({new_date}), যা {old} ({old_date}) এর আগের নিয়ম বদলে দিয়েছে।",
        "banglish": "Ekhon er rule: {new} ({new_date}). Eta {old} ({old_date}) er ager rule bodle diyeche.",
        "mixed": "বর্তমান rule: {new} ({new_date}), যা {old} ({old_date}) এর আগের rule বদলে দিয়েছে।",
    },
    "amended": {
        "en": "Part of this section was changed by {new} ({new_date}); check it too.",
        "bn": "এই অংশের কিছু নিয়ম {new} ({new_date}) দিয়ে বদলানো হয়েছে, সেটিও দেখুন।",
        "banglish": "Ei section er kichu rule {new} ({new_date}) diye bodlano hoyeche, oitao dekhun.",
        "mixed": "এই section এর কিছু rule {new} ({new_date}) দিয়ে বদলানো হয়েছে, সেটিও দেখুন।",
    },
    "abstain": {
        "en": "The documents do not say this. The closest passages are shown below.",
        "bn": "নথিগুলোতে এই প্রশ্নের উত্তর নেই। সবচেয়ে কাছের অংশগুলো নিচে দেখানো হলো।",
        "banglish": "Document gulo te ei proshner uttor nei. Sobcheye kacher ongsho gulo niche dilam.",
        "mixed": "Document গুলোতে এই প্রশ্নের উত্তর নেই। সবচেয়ে কাছের অংশগুলো নিচে দেখানো হলো।",
    },
    "extractive": {
        "en": "No language model is configured, so these are the exact supporting sentences.",
        "bn": "কোনো ভাষা মডেল চালু নেই, তাই নথির হুবহু বাক্যগুলো দেখানো হলো।",
        "banglish": "Kono language model chalu nei, tai document er hubohu line gulo dekhano holo.",
        "mixed": "কোনো language model চালু নেই, তাই document এর হুবহু বাক্যগুলো দেখানো হলো।",
    },
    "fallback": {
        "en": "The language model failed ({reason}), so this is the extractive answer.",
        "bn": "ভাষা মডেল কাজ করেনি ({reason}), তাই নথির হুবহু বাক্য দেখানো হলো।",
        "banglish": "Language model kaj koreni ({reason}), tai document er hubohu line dekhano holo.",
        "mixed": "Language model কাজ করেনি ({reason}), তাই document এর হুবহু বাক্য দেখানো হলো।",
    },
    "injection": {
        "en": "{n} sentence(s) in the sources looked like instructions to an AI and were ignored.",
        "bn": "উৎসের {n}টি বাক্য AI কে নির্দেশ দেওয়ার মতো দেখাচ্ছিল, সেগুলো উপেক্ষা করা হয়েছে।",
        "banglish": "Source er {n}ti line AI ke instruction deyar moto chilo, oigulo ignore kora hoyeche.",
        "mixed": "Source এর {n}টি line AI কে instruction দেওয়ার মতো ছিল, সেগুলো ignore করা হয়েছে।",
    },
    "dropped": {
        "en": "{n} generated sentence(s) were removed because the cited text did not support them.",
        "bn": "{n}টি বাক্য বাদ দেওয়া হয়েছে কারণ উদ্ধৃত অংশে তার প্রমাণ ছিল না।",
        "banglish": "{n}ti line bad deya hoyeche karon cited text e tar asktherules chilo na.",
        "mixed": "{n}টি line বাদ দেওয়া হয়েছে কারণ cited text এ তার প্রমাণ ছিল না।",
    },
}


def note(kind: str, language: Language, **kw: object) -> str:
    return NOTES[kind][language].format(**kw)


def clean_passage_text(p: Passage) -> tuple[str, int]:
    return strip_instructions(p.chunk.text)


def make_citation(n: int, p: Passage, highlight_sentences: list[str] | None = None) -> Citation:
    text = p.chunk.text
    spans: list[tuple[int, int]] = []
    for s in highlight_sentences or []:
        i = text.find(s)
        if i >= 0:
            spans.append((i, i + len(s)))
    return Citation(
        n=n,
        chunk_id=p.chunk.id,
        doc_id=p.chunk.doc_id,
        doc_title=p.doc_title,
        section_id=p.chunk.section_id,
        section_title=p.chunk.section_title,
        page=p.chunk.page,
        version=p.chunk.version,
        effective_date=p.effective_date,
        text=text,
        highlight=spans,
        superseded_by=p.superseded_by,
    )


def sentences_of(p: Passage) -> list[str]:
    return list(split_sentences(p.chunk.text))
