# Plan

| Milestone | Content | Proof |
|---|---|---|
| M0 | Research, embedding test, spec, repo | docs/research.md, evidence/m0-embedding-test.json |
| M1 | Demo corpus, manifest fetcher with robots.txt, HTML and PDF parsing with page and heading, structure chunking, versioning | tests/test_ingest.py, `asktherules ingest` output |
| M2 | SQLite store: FTS5 keyword, numpy vectors, RRF hybrid | tests/test_retrieval.py |
| M3 | Extractive answers with citations and highlights, abstention threshold, freshness | tests/test_answer.py, `asktherules ask` output |
| M4 | LLM adapters (Gemini, Anthropic, OpenAI-compatible, mock), line protocol generation, citation binding, claim check | tests with the mock provider |
| M5 | Bangla and Banglish normalization, glossary rewrite, rewrite ablation | tests/test_language.py |
| M6 | FastAPI, SSE, cache, rate limits, spend cap, auth, worker queue, tracing | tests/test_api.py, tests/test_ops.py |
| M7 | React web app | desktop and phone screenshots in docs/screenshots |
| M8 | ProBench: 300+ questions, metrics, ablations, one command | evidence/probench-offline-*.json |
| M9 | Real provider comparison when keys exist | evidence/probench-online-*.json |
| M10 | Injection tests, failure tests, load test | tests/test_security.py, evidence/loadtest-*.json |
| M11 | README, docs, demo script, final report | docs/FINAL_REPORT.md |

Order of risk: corpus and benchmark design first (everything is measured against them), then the store, then the answer engine, then the service and UI.
