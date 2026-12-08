from asktherules.language import detect_language, index_tokens, normalize_text, rewrite_query


def test_bangla_digits_and_course_codes() -> None:
    assert normalize_text("সিএসই ২২০ এর ক্রেডিট ৩") == "CSE220 এর ক্রেডিট 3"
    for raw in ("CSE 110", "cse-110", "CSE110", "cse_110"):
        assert normalize_text(raw) == "CSE110"
    assert normalize_text("the 100 students") == "the 100 students"


def test_dashes_and_invisible_characters_are_cleaned() -> None:
    text = "week" + chr(0x2013) + "10" + "‌"
    assert normalize_text(text) == "week-10"


def test_spelling_variants_fold_together() -> None:
    assert index_tokens("রেজিষ্ট্রেশন") == index_tokens("রেজিস্ট্রেশন")
    assert index_tokens("লাইব্রেরী") == index_tokens("লাইব্রেরি")


def test_english_stemming_meets() -> None:
    assert index_tokens("retake")[0] == index_tokens("retaking")[0] == index_tokens("retaken")[0]


def test_language_detection() -> None:
    assert detect_language("How many credits can I take?") == "en"
    assert detect_language("Probation e porle koto credit nite parbo?") == "banglish"
    assert detect_language("রিটেক করলে আগের গ্রেড কি থাকে?") == "bn"
    assert detect_language("W গ্রেড কি CGPA তে count হয়?") == "mixed"


def test_rewrite_adds_english_for_banglish_and_bangla_for_english() -> None:
    rq = rewrite_query("Probation e porle koto credit nite parbo?")
    assert "প্রবেশন" in rq.bangla_terms
    rq = rewrite_query("রিটেক করলে আগের গ্রেড কি থাকে?")
    assert "retake" in rq.english_terms and "grade" in rq.english_terms
    rq = rewrite_query("How many books can I borrow from the library?")
    assert "লাইব্রেরি" in rq.bangla_terms


def test_rewrite_off_keeps_only_the_question() -> None:
    rq = rewrite_query("retake korle ager grade ki thake?", enabled=False)
    assert rq.english_terms == [] and rq.bangla_terms == []
    assert rq.expanded == rq.normalized


def test_concepts_skip_grammar_words_and_numbers() -> None:
    rq = rewrite_query("Probation e porle koto credit nite parbo 10?")
    flat = {f for c in rq.concepts for f in c}
    assert "porle" not in flat and "10" not in flat
    assert any("probation" in c for c in rq.concepts)
