# Architecture

AskTheRules answers questions about a set of university documents. Every sentence it shows is
tied to a passage, and it says so when the documents do not answer.

```mermaid
flowchart LR
  U[Browser or CLI] -->|POST /api/ask, SSE| API[FastAPI]
  API --> C{Cache hit?}
  C -->|yes| R1[Replay saved events]
  C -->|no| L[Language layer: normalize, detect, rewrite]
  L --> H[Hybrid retrieval: FTS5 + vectors, RRF]
  H --> RR[Rerank: lexical or cross-encoder]
  RR --> F[Freshness: notices override amended sections]
  F --> S{Support >= floor?}
  S -->|no| AB[Abstain with closest passages]
  S -->|yes| G{Model key and budget?}
  G -->|no| EX[Extractive: quote best sentences]
  G -->|yes| LLM[Model writes cited lines]
  LLM --> RC[Rule check: numbers must be in the cited text]
  RC --> J[Judge: entailment flags]
  LLM -.error or timeout.-> EX
  EX --> OUT[Answer + citations + notes]
  J --> OUT
  OUT --> T[Trace: store + JSON log]
  A[Admin upload] --> Q[Queue: memory or Redis] --> W[Worker: parse, chunk, embed, version]
  W --> DB[(SQLite: documents, versions, blocks, chunks, FTS5, vectors, jobs, traces)]
  H --> DB
```

## Modules

| Package | What it does |
|---|---|
| `asktherules/language` | Bangla normalization (digits, khanda ta, invisible characters, dashes, course codes), spelling folds, a small English stemmer, language detection (en, bn, banglish, mixed), a trilingual glossary and query rewrite |
| `asktherules/ingest` | Parsing HTML, PDF, text and Markdown into sectioned blocks with page numbers; chunking that never crosses a section; versioning by SHA-256; a polite robots-aware fetcher |
| `asktherules/retrieval` | SQLite store, FTS5 keyword search, exact cosine vector search, reciprocal rank fusion, rerankers, freshness rules |
| `asktherules/answer` | Injection filter, extractive answers, the generation prompt and line protocol, claim checks, the streaming engine |
| `asktherules/providers` | Embedders (ONNX e5-small, MiniLM, hashing, Gemini) and LLM adapters (Gemini, Anthropic, OpenAI-compatible, mock) over raw httpx |
| `asktherules/ops` | Cache, rate limits, daily spend cap, job queue and worker, tracing |
| `asktherules/api` | FastAPI app, admin session, SSE, static web app |
| `asktherules/bench` | ProBench loader, verification, scoring, offline and online suites, evidence files |
| `web/` | React app: Ask, source viewer, Documents, Evaluation, Admin |

## Request life

1. The question is normalized and its language detected. The rewrite adds the English or
   Bangla forms of known terms, so a Banglish question can match an English rule.
2. Keyword search (FTS5 over folded tokens) and vector search each return 30 chunks. RRF
   (k = 60) merges them; the reranker orders the top of the list.
3. Freshness: the manifest declares which notice amends which section and from what date.
   For an as-of date, a notice in effect is placed before the section it amends, and both
   are marked (`supersedes`, `superseded_by`).
4. Support is the weighted share of the question's concepts found in the top passages.
   Below the floor, the answer is an abstention that lists the closest passages.
5. With a model key and budget left, the model writes one sentence per line with `[n]`
   markers, or `ABSTAIN`. Each line is checked before it is shown: it must cite a source, and
   every number in it must appear in the cited text. After the stream, a judge call checks
   entailment and flags sentences it cannot confirm.
6. If the model fails, times out or the spend cap is reached, the extractive answer is used
   and the trace records why.
7. The full event list is cached under (normalized question, corpus version, config), so a
   new document version invalidates every cached answer at once.

## Storage

SQLite holds everything: documents, versions, blocks (for the viewer), chunks, an FTS5
index, float32 vectors, jobs and traces. Exact cosine over numpy is fast enough for
thousands of chunks. A Postgres and pgvector adapter was planned behind the same interface;
SQLite stays the only store by decision (see DECISIONS.md, D3).
