# Operations

## Run

| Way | Command | Notes |
|---|---|---|
| Windows, one click | `RUN-AskTheRules.bat` | Creates the venv, builds the web app when it changed, ingests the demo corpus, opens http://127.0.0.1:8766 |
| Any OS | `pip install -e ".[local-models,redis]"`, `cd web && npm ci && npm run build`, `asktherules serve` | Binds to 127.0.0.1 by default |
| Docker | `docker compose up --build` | API, separate worker and Redis. Needs `ATR_ADMIN_PASSWORD` in `.env`. Written and validated with `docker compose config`, not built or run yet |

Without any API key AskTheRules runs in quote mode: answers are the exact supporting sentences.
Set `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY` with `OPENAI_BASE_URL`)
in `.env` for written answers. See `.env.example` for every setting.

## Cache

- Key: SHA-256 of (normalized question, corpus version, retrieval and model config label).
  Normalization folds case, Bangla digits, spacing and end punctuation, so `Retake fee koto?`
  and `retake  fee koto` share an entry.
- The corpus version changes whenever any document version changes, so a new upload makes
  every older entry unreachable; nothing needs to be purged by hand.
- Value: the full event list, replayed as the same SSE stream with a `cached` status.
- Backends: in-process LRU with TTL (default) or Redis (`ATR_REDIS_URL`). TTL defaults to
  one hour. Answers whose model call failed are not cached.
- ProBench replay with Zipf traffic over the question set: see `cache_replay` in
  `evidence/probench-offline.json`.

## Limits and spend

- Fixed one-minute windows per IP (30) and per anonymous user cookie (20). Over the limit the
  API answers 429 with `Retry-After`; the UI shows the wait.
- Admin login: 5 attempts per minute per IP.
- Daily spend cap (`ATR_DAILY_SPEND_USD`, default 1.0). Cost is estimated from token
  counts and a price table in `asktherules/providers/llm.py` (estimates; check the provider's
  current prices). When the cap is reached, answers fall back to quote mode.
- With Redis, limits and spend are shared across processes.

## Worker

Uploads go to a queue (in-process or Redis). The worker parses, chunks, embeds and versions
the document, updating job progress. `asktherules serve` starts a worker thread; with Redis you
can also run `asktherules worker` as its own process. A broken file ends as a failed job with an
error message; it never takes the API down.

## Tracing

Every answer writes one trace: trace id, language, support, mode, abstained, cache hit,
retrieval, rerank and model timings, time to first sentence, total time, tokens, cost,
corpus version and any model error. Traces go to the `traces` table (Admin page, recent
requests) and to stdout as one JSON line each. `/api/stats` gives p50 and p95 over the last
500 requests.

## Measured on this machine

Intel Core (Family 6 Model 126), 8 logical CPUs, Windows 11, one uvicorn process, quote mode,
400 ProBench questions drawn with Zipf weights (`scripts/loadtest.py`):

| Clients | Throughput | p50 total | p95 total | p95 uncached | Cache hits | Evidence |
|---|---|---|---|---|---|---|
| 1 | 15.6 req/s | 51 ms | 80 ms | 82 ms | 72% | [loadtest-c1.json](../evidence/loadtest-c1.json) |
| 20 | 13.4 req/s | 1,271 ms | 2,615 ms | 2,832 ms | 70% | [loadtest-c20.json](../evidence/loadtest-c20.json) |

Throughput does not grow with clients: one process does the retrieval work, so extra
clients wait in line. Even cache hits take about 48 ms at one client; most of that is the
per-request trace write to SQLite. Fixes not yet made: several worker processes behind
Redis, batched trace writes, WAL mode. With a model, time to first sentence is set by the
provider (see benchmark.md).

## Deploy

Not deployed. For a small private deployment: Docker Compose on one VM, behind a reverse
proxy with TLS, `ATR_ADMIN_PASSWORD` and `ATR_SESSION_SECRET` set, Redis on, the
spend cap set to what the owner will pay. Nothing is deployed without the owner's approval.
