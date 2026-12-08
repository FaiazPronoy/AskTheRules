# Retrieval

## Indexing

- Chunks hold at most 520 characters and never cross a section. Table rows become their own
  chunks as `header: value; header: value`, so a fee row is found on its own.
- The indexed text is `document title. section title. chunk text`, which lets a chunk about
  "50 percent" be found by a question about the retake fee.
- Keyword index: SQLite FTS5 over pre-tokenized, folded text. The tokenizer keeps Bangla
  letters (U+0980 to U+09FF) as token characters. Folding merges common spelling variants
  (vowel length, ণ and ন, ষ, শ and স) and strips common Bangla suffixes.
- Vectors: multilingual-e5-small (ONNX int8, 384 dimensions) with `passage:` and `query:`
  prefixes and mean pooling. A hashing embedder (character 3 to 5 grams, 1024 dimensions)
  needs no download and is used in CI.

## Search

1. Keyword top 30 and vector top 30.
2. Reciprocal rank fusion with k = 60.
3. Rerank the top of the fused list:
   - `lexical` (default): coverage of the question's concepts, weighted by IDF, plus a bonus
     when course codes and numbers from the question appear in the passage.
   - `cross-encoder`: mmarco-mMiniLMv2, multilingual, int8 ONNX. Slow on this CPU.
   A rerank error falls back to the fused order and is recorded.
4. Freshness, then the top 10 passages go to the answer step.

## Concepts and support

Each glossary term the question touches becomes a concept with all its forms (English head
word, triggers, Bangla and Banglish forms). A concept's weight is the highest IDF among the
forms the corpus knows. A word the corpus has never seen gets the highest weight, because a
question about something absent should lower support. Numbers and question words are not
concepts. Support is the weighted share of concepts covered by the top passages; it decides
abstention.

## Freshness

The manifest of a notice lists `amends: [{doc, section}]` and an `effective_date`. With an
as-of date, a notice in effect is moved directly above the section it amends. A notice dated
after the as-of date is ignored. The answer carries a note naming both the current rule and
the older one.

## What the ablations say

See [benchmark.md](benchmark.md). In short, on this small corpus (run 3, test split):
retrieval is strong in every mode (recall@5 0.934 to 0.978); the query rewrite matters most
(turning it off drops correct answers from 0.581 to 0.394 and recall@5 from 0.975 to
0.894); the cross-encoder is slightly ahead on correct answers (0.594 against 0.581) but
took 444 s for the suite against 15 s, so the lexical reranker stays the default.
