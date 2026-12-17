# Final report, 8 December 2026

Branch `main` (only branch), local only. Nothing was pushed, deployed or published.

## Not done or not proven

1. **No human has checked ProBench.** All 308 questions were written by a model and checked
   by a script. `bench/review_sample.csv` has 100 test questions (25 per language) waiting
   for the owner's marks. Until then, every benchmark number is "on model-written questions".
2. **The online runs were cut short by free-tier Gemini quotas.** The 17 Dec Flash Lite rerun
   reached the model on 93 of 100 questions; the last 7 were quoted. A full run needs a
   paid key, and Gemini 3.5 Flash is not re-measured.
3. **SQLite is the only store.** Postgres + pgvector was not built; on 11 Dec 2026 the owner agreed to keep it that way (DECISIONS.md D3).
4. **Docker Compose was written and validated (`docker compose config`) but not built or run.**
5. **The admin dashboard was checked in the browser only on 11 Dec 2026**, on a fresh clone
   with a test password in its `.env`: sign in, upload, the ingestion job, an answer from the
   new document, the trace row and delete all worked. The same clone installed from the
   README steps and passed the CI commands. The trace table's Question column was always
   empty (traces keep no question text), so it was removed.
6. **The BRACU corpus was not fetched.** Only URLs are listed; fetching and any use of the
   text wait for the owner.
7. **Throughput does not scale with clients** (one process). p95 at 20 clients is 2.6 s.
8. MIT licence since 17 Dec 2026 (DECISIONS.md D10); the owner asked the same day to push to
   GitHub. Under the owner's blanket permission for this
   session, `build/v1` was fast-forwarded into `main` and deleted locally, so `main` is the only
   branch. On 10 Dec 2026 the owner approved merging the card catalogue redesign and its
   review fixes; `redesign` was fast-forwarded into `main` and deleted. Nothing was pushed;
   `git reset` can undo either merge. The project took the name AskTheRules the same day (DECISIONS.md D13).

## Definition of Done

| Item | Status | Evidence |
|---|---|---|
| No-key mode answers with extractive citations end to end | Done | `tests/test_api.py`, offline ProBench, screenshots |
| Generated answers stream with per-sentence citations when a key is present | Done | `tests/test_generate.py`, `asktherules ask` with Gemini, online run |
| Unanswerable questions are abstained on, and the rate is measured | Done (rate is moderate) | 59.6% abstain when needed, 14.4% wrongly, test split |
| Newer notices override older rules, and the answer says so | Done | Current-rule accuracy 93.8% offline; 62.5% with freshness off |
| Bangla, Banglish and English all work, rewrite ablation reported | Done | Per-language tables; rewrite off drops correct answers 58.1% to 39.4% |
| Document prompt injection tests pass | Done | `tests/test_security.py`, `tests/test_extractive.py` |
| Cache, rate limit, spend cap, worker and tracing work and are tested | Done | `tests/test_ops.py`, `tests/test_api.py` (memory and fakeredis) |
| ProBench reproduces from one command, with a hand-checked subset | Half: one command yes, hand check no | `asktherules bench --suite offline` |
| Load test p95 reported honestly for this machine | Done | `evidence/loadtest-c1.json`, `evidence/loadtest-c20.json` |
| UI checked with real desktop and phone screenshots | Done except the logged-in admin view | `docs/screenshots/` |
| Tests, ruff, mypy and web build pass; dash check clean | Done | 70 tests pass; ruff, mypy strict, `npm run build`, `scripts/check_dashes.py` |
| No copyrighted document text, keys or private data in the repo | Done | History scanned for key patterns; `.env`, `data/` ignored; BRACU URLs only |
| Nothing pushed, deployed or published | Done | No remote configured |

## What works

- Ask in English, Bangla, Banglish or mixed; answers stream sentence by sentence with
  numbered citations, a source viewer that highlights the exact sentence, notes for amended
  rules, and an abstention card with the closest passages.
- Quote mode with no key; Gemini, Anthropic or OpenAI-compatible models with a key; fallback
  to quotes on any model error, timeout or spent budget.
- Claim checks: citation required, numbers must appear in the cited text, judge flags.
- Admin: upload (PDF, HTML, text, Markdown) with versioning, ingestion jobs, delete, traces.
- Cache keyed by corpus version, per-IP and per-user limits, daily spend cap, Redis option,
  JSON traces, `/api/stats`.
- ProBench with ablations, an Evaluation page with drill-down, CI workflow.

## Commands

```powershell
.\RUN-AskTheRules.bat                                                      # app at http://127.0.0.1:8766
.venv\Scripts\asktherules.exe ask "retake fee koto ekhon?"                 # add --no-llm for quote mode
.venv\Scripts\asktherules.exe bench --suite offline                        # ProBench, no key
.venv\Scripts\asktherules.exe bench --suite online --provider gemini --model gemini-3.5-flash-lite --split test --limit 100 --threshold 0.3
.venv\Scripts\python.exe scripts\loadtest.py --requests 400 --concurrency 20
.venv\Scripts\python.exe -m pytest -q
```

## Measured results

Machine: Windows 11, Intel (Family 6 Model 126), 8 logical CPUs, Python 3.12.4. Test split
unless stated.

| Measure | Result | Evidence |
|---|---|---|
| Offline, main config: gold section in top 5 | 96.9% | `evidence/probench-offline.json` (run 4) |
| Offline: correct answers (answerable) | 58.1% (runs 1 and 2: 53.1%, 55.6%) | runs 1 to 4 |
| Offline: abstains when it should / should not | 59.6% / 14.4% (Bangla: 37.5% wrongly) | run 4 |
| Offline: current rule used on changed-rule questions | 93.8% (62.5% with freshness off) | run 4 |
| Offline: query rewrite off | correct 39.4%, top-5 recall 89.4% | run 4 |
| Offline: cross-encoder instead of lexical rerank | correct 59.4%, 462 s against 30 s for the main configuration | run 4 |
| Offline: comparison and multi-part questions | 0% correct (quote mode cannot combine facts) | run 4 |
| Online, Gemini 3.5 Flash Lite, 100 test questions, 17 Dec | 7 quota errors (quoted instead); of 55 model answers, 46 correct; 6 wrong abstentions | `evidence/probench-online-gemini-gemini-3-5-flash-lite-rerun.json` |
| Online, Flash Lite, 17 Dec first attempt | 81 HTTP 400 errors from my thinking-budget bug; fixed in 3839604 | `evidence/probench-online-gemini-gemini-3-5-flash-lite-rerun-http400.json` |
| Online, Gemini 3.5 Flash Lite, 8 Dec | 54 quota errors (quoted instead); of 25 model answers, 23 correct | `evidence/probench-online-gemini-gemini-3-5-flash-lite.json` |
| Online, Gemini 3.5 Flash | 64 quota errors; thinking used the whole token budget, 16 empty answers became abstentions; fixed, not yet re-measured | `evidence/probench-online-gemini-gemini-3-5-flash.json` |
| Cache replay, Zipf traffic | 78.2% hit rate | `cache_replay` in run 4 |
| Load, 1 client | 15.6 req/s, p95 80 ms | `evidence/loadtest-c1.json` |
| Load, 20 clients | 13.4 req/s, p95 2,615 ms | `evidence/loadtest-c20.json` |
| Tests | 91 passed; ruff and mypy strict clean; web build passes | local run, same commands as CI |

All benchmark questions are model-written and not yet hand-checked.

## Decisions and keys needed from the owner

1. Hand-check `bench/review_sample.csv`: run `asktherules review` and press Y or N for each
   of the 100 questions. The owner agreed to do this on 17 Dec 2026.
2. Gemini: free tier only (DECISIONS.md D14). The free key reached 93 of 100 questions on
   17 Dec; a full run or a Gemini 3.5 Flash run needs another day's quota.
3. Licence: MIT, chosen 17 Dec 2026.
4. GitHub: pushed on the owner's instruction, 17 Dec 2026.
5. Fetch the BRACU pages for a private, unpublished test run?
6. Postgres: decided on 11 Dec 2026, SQLite stays the only store.
