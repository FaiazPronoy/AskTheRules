"""Domain glossary for cross-lingual query rewriting.

Each entry links the English terms used in academic documents with the Bangla script and
romanized Bangla words students use for the same idea. Rewriting adds the other
language's terms to the query, so a Banglish question can match an English rule and an
English question can match a Bangla notice.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Term:
    english: str  # terms added to the query, space separated
    bangla: tuple[str, ...]  # Bangla script forms (the first one is added to English queries)
    banglish: tuple[str, ...] = ()  # romanized forms
    english_triggers: tuple[str, ...] = ()  # English words that trigger the Bangla expansion


GLOSSARY: tuple[Term, ...] = (
    Term(
        "probation", ("প্রবেশন", "প্রোবেশন"), ("probation", "probeshon", "probesan"), ("probation",)
    ),
    Term("credit credits", ("ক্রেডিট",), ("credit", "kredit", "credt"), ("credit", "credits")),
    Term(
        "retake repeat course",
        ("রিটেক", "পুনরায়"),
        ("retake", "ritek", "reteak", "repeat"),
        ("retake",),
    ),
    Term(
        "withdraw withdrawal W grade",
        ("উইথড্র", "প্রত্যাহার"),
        ("withdraw", "uithdro", "drop"),
        ("withdraw", "withdrawal"),
    ),
    Term("grade", ("গ্রেড",), ("grade", "gred"), ("grade",)),
    Term("CGPA", ("সিজিপিএ",), ("cgpa", "sgpa"), ("cgpa",)),
    Term("GPA", ("জিপিএ",), ("gpa",), ("gpa",)),
    Term(
        "fee fees BDT",
        ("ফি", "টাকা", "খরচ"),
        ("fee", "fi", "taka", "khoroch", "khorch"),
        ("fee", "fees", "cost"),
    ),
    Term("tuition", ("টিউশন", "বেতন"), ("tuition", "tiushon", "beton"), ("tuition",)),
    Term(
        "convocation",
        ("সমাবর্তন", "কনভোকেশন"),
        ("convocation", "convo", "somaborton"),
        ("convocation",),
    ),
    Term(
        "registration register",
        ("রেজিস্ট্রেশন", "নিবন্ধন"),
        ("registration", "register", "rejistrashon"),
        ("registration", "register"),
    ),
    Term(
        "library",
        ("লাইব্রেরি", "গ্রন্থাগার", "লাইব্রেরী"),
        ("library", "laibreri", "librari"),
        ("library",),
    ),
    Term("book books borrow", ("বই",), ("boi",), ("book", "books", "borrow")),
    Term("fine late", ("জরিমানা",), ("jorimana", "fine"), ("fine",)),
    Term(
        "hours open time",
        ("সময়", "সময়সূচি", "খোলা"),
        ("somoy", "khola", "time"),
        ("hours", "open", "opening"),
    ),
    Term("day days", ("দিন",), ("din",), ("day", "days")),
    Term("attendance", ("উপস্থিতি", "হাজিরা"), ("attendance", "hajira", "uposthiti"), ("attendance",)),
    Term("refund", ("রিফান্ড", "ফেরত"), ("refund", "ferot", "feret"), ("refund", "returned")),
    Term("semester", ("সেমিস্টার",), ("semester", "sem", "semister"), ("semester",)),
    Term("transfer", ("ট্রান্সফার", "স্থানান্তর"), ("transfer", "transfar"), ("transfer",)),
    Term("course", ("কোর্স",), ("course", "kors"), ("course",)),
    Term(
        "exam examination final",
        ("পরীক্ষা", "ফাইনাল"),
        ("exam", "porikkha", "final"),
        ("exam", "examination"),
    ),
    Term("midterm", ("মিডটার্ম",), ("mid", "midterm"), ("midterm",)),
    Term(
        "deadline until week",
        ("শেষ সময়", "শেষ তারিখ", "সপ্তাহ"),
        ("deadline", "last", "shesh", "week", "soptah"),
        ("deadline",),
    ),
    Term("installment installments", ("কিস্তি",), ("kisti", "installment"), ("installment",)),
    Term(
        "waiver scholarship", ("ওয়েভার", "মওকুফ", "বৃত্তি"), ("waiver", "weaver", "britti"), ("waiver",)
    ),
    Term(
        "graduate graduation",
        ("গ্র্যাজুয়েশন", "স্নাতক"),
        ("graduation", "graduate", "pass", "grad"),
        ("graduation", "graduate"),
    ),
    Term("guest guests", ("অতিথি", "গেস্ট"), ("guest", "othiti", "mehman"), ("guest", "guests")),
    Term(
        "distinction medal",
        ("পদক", "সম্মাননা", "ডিস্টিংশন"),
        ("medal", "distinction", "podok"),
        ("medal", "distinction"),
    ),
    Term(
        "prerequisite",
        ("প্রিরিকুইজিট", "পূর্বশর্ত"),
        ("prereq", "prerequisite", "pre-req"),
        ("prerequisite",),
    ),
    Term("incomplete I grade", ("ইনকমপ্লিট", "অসম্পূর্ণ"), ("incomplete",), ("incomplete",)),
    Term(
        "plagiarism copying academic offence",
        ("নকল", "প্লেজিয়ারিজম"),
        ("nokol", "plagiarism", "copy"),
        ("plagiarism", "copying"),
    ),
    Term("dismissed dismissal", ("বহিষ্কার",), ("dismiss", "bohishkar", "expel"), ("dismissed",)),
    Term("suspension", ("সাসপেনশন", "স্থগিত"), ("suspend", "suspension"), ("suspension",)),
    Term("appeal", ("আপিল", "পুনর্মূল্যায়ন"), ("appeal", "apil", "recheck"), ("appeal",)),
    Term(
        "overload maximum",
        ("সর্বোচ্চ", "বেশি"),
        ("max", "maximum", "beshi", "sorbochcho", "overload"),
        ("maximum", "most"),
    ),
    Term(
        "minimum at least",
        ("সর্বনিম্ন", "কমপক্ষে", "কম"),
        ("min", "minimum", "kom", "komopokkhe"),
        ("minimum", "least"),
    ),
    Term("dean's list", ("ডিনস লিস্ট", "ডিন"), ("dean", "deans"), ("dean",)),
    Term("lab", ("ল্যাব",), ("lab",), ("lab",)),
    Term("club clubs", ("ক্লাব",), ("club",), ("club", "clubs")),
    Term("passing pass", ("পাস", "উত্তীর্ণ"), ("pass", "pas"), ("passing",)),
    Term("transcript", ("ট্রান্সক্রিপ্ট",), ("transcript",), ("transcript",)),
    Term(
        "certificate",
        ("সার্টিফিকেট", "সনদ"),
        ("certificate", "sertificate", "shonod"),
        ("certificate",),
    ),
    Term("marks", ("নম্বর", "মার্কস"), ("number", "nombor", "marks"), ("marks",)),
    Term(
        "weight percent",
        ("শতাংশ", "পার্সেন্ট"),
        ("percent", "parsent", "weight"),
        ("percent", "percentage"),
    ),
    Term("previous earlier", ("আগের", "পূর্বের"), ("ager", "agher", "age"), ("previous", "earlier")),
    Term("best", ("সেরা", "ভালো"), ("best", "valo", "bhalo"), ("best",)),
    Term("program years", ("বছর",), ("bochor", "year"), ("years",)),
)


def _fold(word: str) -> str:
    from asktherules.language.normalize import fold, normalize_text

    return fold(normalize_text(word).lower())


# Lookup tables: folded form -> Term
BN_INDEX: dict[str, Term] = {}
LATIN_INDEX: dict[str, Term] = {}
EN_TRIGGER_INDEX: dict[str, Term] = {}
for _term in GLOSSARY:
    for _form in _term.bangla:
        BN_INDEX[_fold(_form)] = _term
    for _form in _term.banglish:
        LATIN_INDEX[_form.lower()] = _term
    for _form in _term.english_triggers:
        EN_TRIGGER_INDEX[_form.lower()] = _term
