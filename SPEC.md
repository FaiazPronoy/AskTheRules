# AskTheRules specification

AskTheRules is a citation-grounded document assistant that knows when it does not know, with an open benchmark for Bangla, English and Banglish questions.

## Users
- Students asking about academic rules in English, Bangla script, romanized Bangla, or a mix.
- An administrator who uploads documents and watches ingestion.
- A reviewer who wants numbers: the evaluation dashboard and ProBench.

## Behaviour
1. Answers come only from ingested documents. No passage that supports an answer means the system abstains and shows the closest passages.
2. Every answer sentence carries numbered citations: document title, section, page when known, effective date and document version.
3. Generated sentences are checked against their cited passages before they are shown: numbers, dates and money must appear in the cited text, and an entailment check runs when a model is available. Unsupported sentences are dropped and counted.
4. Documents have effective dates. A notice can amend a section of an older document. When both are retrieved, the answer uses the notice and names the older rule.
5. Re-ingesting a changed document creates a new version. Search uses the newest version only.
6. With no API key, answers are extractive: the best supporting sentences, highlighted, with the same citations.
7. If the LLM or reranker fails or times out, the answer falls back to extractive and says so.
8. Text inside documents is data. Instructions inside documents have no effect.

## Interfaces
- CLI: `asktherules ingest`, `asktherules ask`, `asktherules serve`, `asktherules worker`, `asktherules bench`, `asktherules fetch`.
- HTTP API: `POST /api/ask` (SSE stream), `GET /api/documents`, `GET /api/documents/{id}`, `GET /api/bench`, admin routes under `/api/admin` behind a login, `/healthz`, `/readyz`.
- Web app: ask screen, source viewer, admin screen, evaluation dashboard.

## Non-goals for v1
- Multi-tenant accounts, SSO.
- OCR of scanned PDFs.
- General web search.

## Quality bars
- Offline ProBench runs with one command and no key.
- Load test p95 is reported for this laptop under a stated load.
- ruff, mypy strict, pytest and the web build pass. No long dashes anywhere.
