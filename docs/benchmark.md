# ProBench

## What it is

- 308 questions about the Demo University corpus: 77 groups, each asked in English (en),
  Bangla script (bn), Banglish (romanized Bangla) and mixed language.
- Types: fact 36, number 112, changed rule 24, multi-part 20, comparison 20, false premise
  24, unanswerable 72 (23%).
- Split by group, so no paraphrase leaks across splits: dev 96 questions (tuning), test 212
  (reported).
- Written by a model (claude-opus-5-5) and checked by `python -m asktherules.bench.verify`: every
  required fact of an answerable question must appear in its gold section, and every
  unanswerable question must have no section that states its facts. 0 problems.
- **Not hand-checked yet.** `bench/review_sample.csv` lists 100 test questions (25 per
  language) for a human to mark. `asktherules review` opens a local page that shows one
  question at a time with its expected answer and the whole gold passage; Y or N saves the
  mark to the CSV at once, and a later bench run keeps the marks.

## Scoring

| Metric | Meaning |
|---|---|
| Recall@5, MRR | Gold section among the top 5 passages; reciprocal rank of the first gold section |
| Correct | Answerable: not abstained and every required fact present (numbers must match; short terms match whole words). Unanswerable: abstained |
| Correct when answered | Correct among answerable questions the system did answer |
| Supported sentences | Quote mode: the sentence is an exact substring of its cited passage. Written answers: the sentence has a citation and passed the claim check |
| Citation precision and recall | Cited sections that are gold; gold sections that are cited |
| Current rule | Changed-rule questions answered correctly that also cite the notice in effect (the first gold section) |
| Abstain when needed | Share of unanswerable questions abstained on |
| Abstain wrongly | Share of answerable questions abstained on |

The abstain threshold is swept from 0.30 to 0.95 on dev; the value with the best mean of the correct rate and
the abstain-when-needed rate is used on test. Each config gets its own threshold.

## Reproduce

```powershell
.venv\Scripts\asktherules.exe bench --suite offline                  # all ablations, about 10 min with the cross-encoder
.venv\Scripts\asktherules.exe bench --suite offline --no-cross-encoder
.venv\Scripts\asktherules.exe bench --suite online --provider gemini --model gemini-3.5-flash-lite --split test --limit 100 --threshold 0.3
.venv\Scripts\python.exe scripts\bench_tables.py               # prints the tables below
```

Every result file records date, machine, Python, provider, model, embedders, seed, corpus
version and commit.

## History

Four offline runs, all kept:

| Run | Change before it (checked on dev) | Test correct | Abstain when needed | Evidence |
|---|---|---|---|---|
| 1 | First full run | 53.1% | 51.9% | [run1](../evidence/probench-offline-run1.json) |
| 2 | Prefer sentences about the asked course and with numbers for quantity questions | 55.6% | 59.6% | [run2](../evidence/probench-offline-run2.json) |
| 3 | Rank "this replaces ..." sentences lower | 58.1% | 59.6% | [run3](../evidence/probench-offline-run3.json) |
| 4 | No method change. The Demo University handbook intro now names AskTheRules, which changed the corpus version (11 Dec 2026). Recall@5 moved from 97.5% to 96.9%; answers did not change | 58.1% | 59.6% | [run4](../evidence/probench-offline-run4.json) |

Note on commits: runs 1 to 3 recorded the commit at save time. Run 3 started at 9b90e3a and
saved at 0ce736f; between them only the API's CSP header and the BRACU URL manifest changed,
neither used by the benchmark. The runner now records both commits; run 4 started at abeedb1.
The online rows are in file name order: the 17 Dec failed attempt, the 17 Dec rerun, then the
8 Dec Flash Lite and Flash runs. The 17 Dec rows ran against the current corpus
(5ad22714a627); the 8 Dec rows against the corpus of run 3 (6e12c71c1c12).

### Offline suite (quote mode, no model), test split

Source: [evidence/probench-offline.json](../evidence/probench-offline.json), 2026-12-11T00:25:39+06:00, commit abeedb1, provider none (extractive).

| Configuration | Dev threshold | Recall@5 | MRR | Correct | Current rule | Abstain when needed | Abstain wrongly |
|---|---|---|---|---|---|---|---|
| main: hybrid + lexical rerank + rewrite | 0.3 | 96.9% | 0.895 | 58.1% | 93.8% | 59.6% | 14.4% |
| keyword only | 0.3 | 93.8% | 0.864 | 57.5% | 93.8% | 59.6% | 14.4% |
| vector only | 0.3 | 97.8% | 0.905 | 57.5% | 93.8% | 59.6% | 14.4% |
| no reranker | 0.3 | 95.3% | 0.891 | 58.8% | 93.8% | 59.6% | 15.0% |
| no query rewrite | 0.35 | 89.4% | 0.815 | 39.4% | 56.2% | 75.0% | 41.9% |
| no freshness | 0.3 | 96.9% | 0.917 | 55.6% | 62.5% | 59.6% | 14.4% |
| cross-encoder reranker | 0.3 | 97.5% | 0.925 | 59.4% | 93.8% | 59.6% | 16.3% |
| embedder hashing | 0.3 | 94.4% | 0.885 | 58.8% | 93.8% | 59.6% | 14.4% |
| vector only, embedder hashing | 0.3 | 94.4% | 0.891 | 59.4% | 93.8% | 59.6% | 14.4% |
| embedder onnx:minilm-l12 | 0.3 | 95.3% | 0.885 | 57.5% | 93.8% | 59.6% | 14.4% |
| vector only, embedder onnx:minilm-l12 | 0.3 | 93.4% | 0.882 | 56.9% | 93.8% | 61.5% | 16.3% |

By language (main configuration):

| Slice | n | Recall@5 | Correct | Abstain when needed | Abstain wrongly |
|---|---|---|---|---|---|
| en | 53 | 98.8% | 65.0% | 38.5% | 2.5% |
| bn | 53 | 96.3% | 42.5% | 76.9% | 37.5% |
| banglish | 53 | 95.0% | 62.5% | 69.2% | 7.5% |
| mixed | 53 | 97.5% | 62.5% | 53.8% | 10.0% |

By question type (main configuration):

| Slice | n | Recall@5 | Correct | Abstain when needed | Abstain wrongly |
|---|---|---|---|---|---|
| changed | 16 | 100.0% | 93.8% | n/a | 6.2% |
| comparison | 12 | 100.0% | 0.0% | n/a | 41.7% |
| fact | 24 | 100.0% | 58.3% | n/a | 16.7% |
| false_premise | 16 | 100.0% | 31.2% | n/a | 37.5% |
| multi | 12 | 91.7% | 0.0% | n/a | 0.0% |
| number | 80 | 95.0% | 73.8% | n/a | 8.7% |
| unanswerable | 52 | n/a | n/a | 59.6% | n/a |

Cache replay: 1000 requests over 77 question groups, Zipf s = 1.1: hit rate 78.2%.

### Online suite (written answers), test sample

| Model | n | Recall@5 | Correct | Supported sentences | Citation precision | Current rule | Abstain when needed | Abstain wrongly | First sentence p50 / p95 | Model errors | Cost per 100 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| [gemini-3.5-flash-lite](../evidence/probench-online-gemini-gemini-3-5-flash-lite-rerun-http400.json) | 100 | 97.2% | 55.6% | 100.0% | 76.1% | 85.7% | 57.1% | 16.7% | 676.22 / 1224.02 ms | 81 | $0.0 |
| [gemini-3.5-flash-lite](../evidence/probench-online-gemini-gemini-3-5-flash-lite-rerun.json) | 100 | 97.2% | 70.8% | 100.0% | 95.8% | 71.4% | 78.6% | 22.2% | 1634.3 / 5003.66 ms | 7 | $0.00796 |
| [gemini-3.5-flash-lite](../evidence/probench-online-gemini-gemini-3-5-flash-lite.json) | 100 | 98.6% | 69.4% | 100.0% | 87.6% | 85.7% | 57.1% | 19.4% | 542.81 / 9760.97 ms | 54 | $0.00288 |
| [gemini-3.5-flash](../evidence/probench-online-gemini-gemini-3-5-flash.json) | 100 | 98.6% | 38.9% | 100.0% | 71.9% | 0.0% | 57.1% | 37.5% | 463.26 / 26402.9 ms | 64 | $0.00402 |

Where each question ended up (model errors fall back to quote mode):

| Model | Model error, quoted instead | Abstained before the model (low support) | Model answered | Model answered correctly | Model said ABSTAIN on an answerable question |
|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 81 | 19 | 0 | 0 | 0 |
| gemini-3.5-flash-lite | 7 | 19 | 55 | 46 | 6 |
| gemini-3.5-flash-lite | 54 | 19 | 25 | 23 | 2 |
| gemini-3.5-flash | 64 | 19 | 1 | 1 | 16 |

### What the online runs do and do not show

**17 Dec 2026 rerun (Flash Lite, after the quota reset).** Same command, sample, seed,
threshold and spacing as the 8 Dec runs, on the free-tier key.

- **The first attempt failed on my bug, not on quota.** 81 of 100 questions got HTTP 400
  "invalid argument" and fell back to quote mode (row with the `-http400` file). A direct
  request showed the cause: Flash Lite rejects `thinkingBudget: 0`, which the b0a0b36 fix
  sent to every non-Pro model. Flash Lite does not think by default (0 thought tokens with
  no setting), so it now gets no thinking setting; Flash still gets budget 0, which it
  accepts. Fixed in commit 3839604 with a unit test; the failed run is kept as evidence.
- **The second attempt reached the model on 93 of 100 questions.** The daily quota ran out
  on the last 7 (HTTP 429), which were quoted instead. 19 abstained before the model.
  The model answered 55 and 46 of those were correct by the rule-based scorer; it said
  ABSTAIN on 6 answerable questions. The headline row still mixes in the 7 quoted answers.
- The 17 Dec and 8 Dec rows ran on different corpus versions, so they are not a like for
  like comparison.
- Cost per 100 is the list-price estimate for the tokens used (64,634 in, 3,735 out); on the
  free tier nothing was billed.
- Gemini 3.5 Flash was not rerun; its fix (thinking budget 0, accepted by Flash) is still
  not measured on the benchmark.

**8 Dec 2026 runs.** Both runs used the owner's free-tier Gemini key on 8 Dec 2026, 100 test questions each (the
same sample, seed 42), 4 s between questions, abstain threshold 0.3.

- **Quotas cut both runs short.** 54 (Flash Lite) and 64 (Flash) of 100 questions got HTTP
  429 or 503 from the API and were answered in quote mode instead. So the headline rows mix
  model answers with quoted ones and are not a fair model score.
- **Flash Lite, where the model was reached:** it answered 25 questions and 23 were correct
  by the rule-based scorer; it said ABSTAIN on 2 answerable questions. This is a small
  sample and should not be quoted as an accuracy figure.
- **Flash failed for a reason of mine, not the model's:** it spent its whole 400-token
  output budget on hidden thinking (396 tokens), so the visible answer was empty and the
  engine treated it as an abstention (16 of 17). Fixed after the run (commit 56ccfa8):
  Flash models now get a thinking budget of 0. The fix is unit-tested but not yet measured,
  because both daily quotas were used up.
- No sentence was flagged by the judge in either run; with so few model answers that says
  little about the judge. Judge agreement with humans is not measured.
- The commit field reads `37df943+dirty`: both runs saved while uncommitted edits to the
  extractive answer order existed. Sentence order does not change scores.
- Latency p95 includes the time the API took to refuse.

To rerun (the benchmark waits and retries per-minute limits; on 17 Dec the free key ran out after 93 questions):

```powershell
.venv\Scripts\asktherules.exe bench --suite online --provider gemini --model gemini-3.5-flash-lite --split test --limit 100 --threshold 0.3 --tag rerun
```


## Commit hashes in the evidence files

On 11 Dec 2026 the git history was rewritten so that only the name AskTheRules appears in it
(DECISIONS.md D13). Code, results and dates are unchanged, but every commit got a new hash.
The evidence files and the tables above keep the hashes they recorded; this table gives the
commit each one is now.

| Recorded | Now | Used by |
|---|---|---|
| 0e43523 | e2d37b6 | run 1 |
| 9920963 | bc84aab | run 2 |
| 9b90e3a | e21023d | run 3, start |
| 0ce736f | 0b657fa | run 3 save, CI run |
| 2fb01f5 | 4a7e809 | load tests |
| 37df943 | 7d287d4 | online runs |
| 803caae | b6bbc23 | online Flash run, save |
| 56ccfa8 | b0a0b36 | history note |
| abeedb1 | ecb51fd | run 4 |

## Reading the results

- Retrieval is not the bottleneck: the gold section is in the top 5 for 93 to 98% of test
  questions in every configuration.
- The query rewrite is the most important part. Without it, recall@5 drops from 96.9% to
  89.4%, correct answers from 58.1% to 39.4%, and current-rule accuracy from 93.8% to 56.2%.
- Freshness matters exactly where expected: without it current-rule accuracy falls from
  93.8% to 62.5%.
- Embedders matter little here: e5-small, MiniLM and even the hashing embedder land within
  a few points, because the keyword side and the glossary carry most of the work on a small,
  consistent corpus. The hashing embedder in the CI run scored slightly higher than
  e5-small. That says more about the corpus than about the models.
- The cross-encoder reranker is about one point ahead of the lexical one and 30 times slower.
- Quote mode cannot answer comparison and multi-part questions (0%), and it is weakest in
  Bangla: it abstains wrongly on 37.5% of answerable Bangla questions.
- Abstention is the weakest part offline: concept coverage separates answerable from
  unanswerable questions only moderately. One example, checked by hand on 10 Dec 2026:
  `Is there a hostel fee for first year students?` has support 0.41, above the 0.3 threshold
  tuned on dev, so quote mode answers it with unrelated sentences about fee installments and
  graduation. At the old threshold of 0.5 it abstains. The demo uses a bus question instead
  (support 0.19), which abstains.
