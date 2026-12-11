# Interview notes: the 12 hardest decisions

Each entry: what I chose, what I gave up, and what would change my mind.

## 1. A fictional corpus for the demo and benchmark

Real BRAC University documents are not mine to redistribute. A fictional "Demo University"
corpus with dated notices lets me commit every document, write questions with exact gold
sections, and plant hard cases (amended rules, a Bangla notice, an injection). Cost: the
benchmark measures my corpus, not the messy real one. The real URLs sit in
`corpus/bracu/manifest.json` for a private run.

## 2. Abstaining is a feature with its own metric

A wrong confident answer about a fee or a deadline costs a student more than "the documents
do not say this". ProBench is 23% unanswerable, and both sides are reported: abstain when it
should (0.596 on test, run 4) and abstain when it should not (0.144). The threshold is tuned
on dev only. The weak number here is the honest headline: offline support scoring separates
answerable from unanswerable questions only moderately.

## 3. Support from concept coverage, not raw retrieval scores

BM25 and cosine scores are not comparable across questions or languages, so they make bad
abstain thresholds. Instead each glossary concept in the question gets a weight (the highest
IDF among its known forms; unknown words get the maximum), and support is the weighted share
the top passages cover. It is explainable and language-neutral. It fails on questions whose
key word is common in the corpus but whose specific fact is absent.

## 4. Hybrid retrieval with RRF instead of picking one

Keyword search wins on course codes and exact terms; vectors win on paraphrase and cross
language. RRF needs no score calibration. On this corpus both alone are already strong
(recall@5 0.938 keyword, 0.978 vector), so the gain is small; I kept hybrid because real
documents are less tidy than mine.

## 5. Query rewrite through a glossary, not a translation model

Banglish has no standard spelling and translation models handle it badly. A 48-term
glossary maps English, Bangla and Banglish forms of the words that matter in university
rules. It is the single biggest lever in the ablations (correct answers 0.581 with it,
0.394 without). Cost: hand work for every new domain.

## 6. Freshness from declared amendments, not from dates alone

"Newest document wins" is wrong when a notice changes one section of a handbook. The
manifest declares which section a notice amends and from when; retrieval puts the notice in
front of that section and the answer names both. Cost: someone has to declare amendments on
upload. Turning freshness off drops current-rule accuracy from 0.938 to 0.625 (run 4, test).

## 7. A line protocol for generation instead of JSON

Streaming JSON means showing nothing until the object closes, or parsing partial JSON. One
sentence per line with `[n]` markers streams naturally, and each line can be checked before
it is shown. Cost: a model that ignores the format produces dropped lines; that is counted.

## 8. Check claims before showing them, judge after

The cheap rule check (cited, and every number present in the cited text) runs per line,
before display, and catches the most damaging errors: wrong fees, credits, dates. The
entailment judge is a second model call after the stream, so it flags rather than blocks.
Cost: the judge adds latency and cost and can be wrong itself.

## 9. Extractive fallback for every failure

No key, model error, timeout or spent budget all end in the same place: quoted sentences
with citations. The product never goes dark, and the offline benchmark measures exactly
this path. Cost: quoting picks single sentences, so comparisons and multi-part questions
score poorly offline (comparison and multi-part questions: 0.0 correct in runs 2 and 3);
the model path is meant to fix them, and the online run measures whether it does.

## 10. SQLite for everything in v1

One file holds documents, versions, FTS5, vectors, jobs and traces. Exact cosine over a few
thousand chunks takes milliseconds. It makes the project runnable on Windows in minutes
with no services. Cost: one writer, and the load test shows per-request trace writes cost
tens of milliseconds. Postgres with pgvector was planned behind the same interface; the owner
later chose to keep SQLite as the only store.

## 11. Rule-based scoring for ProBench instead of an LLM judge

Each question has required facts with allowed alternatives (numbers match numbers, short
terms match whole words). It is deterministic, free and reproducible in CI. Cost: it can
mark a correct paraphrase wrong; the per-question details in the evidence file make that
visible. The online run adds the model judge's flags as a second signal.

## 12. Honest evidence over good-looking numbers

Every number comes from a committed script and a saved file with date, machine, commit and
model. Runs 1, 2 and 3 are all kept; changes between them were tuned on the dev split and
reported on test. The questions were written by a model and are not yet hand-checked, and
the docs say so everywhere a number appears.
