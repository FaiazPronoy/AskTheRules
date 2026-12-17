# AskTheRules

**Answers questions about university rules from the rule documents only, in English, Bangla, Banglish or a mix.**
Every sentence links to the passage it comes from. When a newer notice changes a rule, the answer gives the current rule and names the one it replaced. When the documents do not say, AskTheRules says so and shows the closest passages.

| | |
|---|---|
| **Type** | Personal project, solo |
| **Made by** | Faiaz Abrar Zaman Pronoy |
| **History** | Built in December 2026: retrieval, citations and the benchmark on 8 December, then the review fixes and the card catalogue interface on 9 December, named AskTheRules on 10 December |
| **Docs** | [Architecture](docs/architecture.md), [Retrieval](docs/retrieval.md), [Language layer](docs/language-layer.md), [Operations](docs/operations.md), [Security](docs/security.md), [Benchmark](docs/benchmark.md), [Design decisions](DECISIONS.md) |

![Ask: a quoted answer with its citations, the current and replaced rule side by side, and the cited notice open as a card](docs/screenshots/ask-desktop.jpg)

| | |
|---|---|
| ![A Banglish question in the dark theme, with the probation notice open](docs/screenshots/ask-dark-desktop.jpg) | ![A Bangla question answered from a Bangla notice](docs/screenshots/ask-bangla-desktop.jpg) |
| ![Documents: every rule and notice, with what each notice amends](docs/screenshots/documents-desktop.jpg) | ![Evaluation: ProBench results and ablations](docs/screenshots/evaluation-desktop.jpg) |

| | | |
|---|---|---|
| ![Phone: the documents do not answer, closest passages shown](docs/screenshots/abstain-phone.jpg) | ![Phone: a cited notice open as a full sheet](docs/screenshots/source-sheet-phone.jpg) | ![Admin sign in](docs/screenshots/admin-login.jpg) |

![Demo: a Banglish question answered in quote mode, a citation opening the notice card, then a question the documents do not answer](docs/screenshots/demo.gif)

---

## Features

**Asking**
- One box for English, Bangla, Banglish or a mix. The language is detected and Banglish words are mapped to the terms the documents use.
- Every sentence of the answer ends with a numbered citation. Selecting it opens the passage, highlighted, on the card of the document it came from.
- Quote mode answers with exact sentences from the documents and no model, so it runs with no API key.
- With a key, a model (Gemini, Anthropic or any OpenAI compatible API) writes the answer, and every written sentence is checked against its cited passage before it is shown.

**Changed rules**
- Notices name the section they amend. From the notice's effective date, the notice is the current rule.
- The answer shows the current rule and the replaced one side by side, with both dates.

**Saying no**
- When retrieval support is below the threshold, AskTheRules does not answer. It says the documents do not cover the question and lists the closest passages.

**Admin**
- Upload a PDF, HTML, text or Markdown document, watch the ingestion job and read request traces, behind a password.
- Rate limits per IP and per user, a daily spend cap and an answer cache, optionally shared through Redis.

**Interface**
- A card catalogue: an oak rail for the sections, call codes in a typewriter face, the cited document as an index card with a red rule.
- Light and dark themes, a phone layout where the cited card opens as a full sheet, and keyboard focus on every control.

## Example

Question, in Banglish: `retake fee koto ekhon?` ("what is the retake fee now?")

Answer, written by Gemini 3.5 Flash Lite from the demo corpus (`asktherules ask`, 8 Dec 2026):

> Summer 2026 semestor theke ekjon student course retake korar jonno oi course-er regular
> tuition-er 40 percent pay kore. [1]
> Ei rule-ti Fee Rules 2025-er Section 2-er 50 percent retake fee-ke replace koreche. [1][2]
>
> Ekhon er rule: Notice ACC-2026-011: Reduced Retake Fee (2026-05-02). Eta Fee Rules 2025,
> 2. Retake Fee (2025-01-01) er ager rule bodle diyeche. [2]
>
> [1] Notice ACC-2026-011: Reduced Retake Fee, New retake fee, effective 2026-05-02
> [2] Fee Rules 2025, 2. Retake Fee, effective 2025-01-01, superseded by notice-retake-fee-2026

The documents belong to "Demo University", a fictional university written for this project
(see [DECISIONS.md](DECISIONS.md), D1). Real BRAC University pages are listed by URL in
[corpus/bracu/manifest.json](corpus/bracu/manifest.json) and are not committed.

## Built with

| Part | Tools |
|---|---|
| API | Python 3.12, FastAPI, Pydantic, Typer for the command line |
| Search | SQLite FTS5 keyword search plus vector search, fused with RRF and reranked |
| Embeddings | `intfloat/multilingual-e5-small` run locally with ONNX Runtime |
| Documents | pypdf, Beautiful Soup |
| LLM | Google Gemini, Anthropic or an OpenAI compatible API, or none (quote mode) |
| Optional | Redis for a shared cache, limits and the job queue; Docker Compose |
| Web app | React 18, TypeScript, Vite; Libre Franklin, Courier Prime, Source Serif 4 and Noto Bengali |
| Tests | pytest, ruff, GitHub Actions |

## How it works

```mermaid
flowchart LR
  Q[Question] --> L[Normalize, detect language, rewrite with glossary]
  L --> K[FTS5 keyword search] & V[Vector search, e5-small ONNX]
  K & V --> F[RRF fusion] --> R[Rerank] --> N[Notices override amended sections]
  N --> S{Enough support?}
  S -->|no| A[Abstain, show closest passages]
  S -->|yes| G[Model writes cited lines, or quote mode]
  G --> C[Check: cited, numbers present, judge] --> O[Streamed answer]
```

1. Documents are split into sections and sentences. Each notice records which section of which document it amends and from what date.
2. A question is normalized, its language detected, and Banglish or Bangla terms rewritten with the glossary.
3. Keyword and vector search run side by side; the results are fused, reranked, and any section replaced by a notice is swapped for the notice.
4. If the best support is too weak, AskTheRules abstains. Otherwise the answer is written (or quoted) sentence by sentence with citations, and each sentence is checked before it streams to the page.

## Results

308 questions about the demo corpus: 77 question groups, each asked in English, Bangla,
Banglish and mixed language. 72 (23%) cannot be answered from the documents. Types: fact,
number, changed rule, multi-part, comparison, false premise, unanswerable. Split by group
into dev (96, used for tuning) and test (212, reported). The questions were written by a
model and machine-checked against the sources; **no human has checked them yet**
([bench/review_sample.csv](bench/review_sample.csv) holds 100 test questions for that).

Scoring is rule-based: an answer is correct when it states every required fact (numbers
must match), and an unanswerable question is correct only if the system abstains.

Headline, quote mode (no model), test split, 212 questions
([evidence/probench-offline.json](evidence/probench-offline.json); run 4, commit abeedb1):

| Metric | Main | Query rewrite off | Freshness off |
|---|---|---|---|
| Gold section in top 5 | 96.9% | 89.4% | 96.9% |
| Correct (answerable) | 58.1% | 39.4% | 55.6% |
| Current rule used | 93.8% | 56.2% | 62.5% |
| Abstains when it should | 59.6% | 75.0% | 59.6% |
| Abstains when it should not | 14.4% | 41.9% | 14.4% |
| Quoted sentences found in their source | 100.0% | 100.0% | 100.0% |

Written answers (Gemini 3.5 Flash Lite, free tier, 100 test questions, 17 Dec 2026): the
model was reached on 93; it answered 55, 46 correctly by the rule-based scorer, and wrongly
abstained on 6. The free daily quota ran out on the last 7, which were quoted instead, so
this is still not a clean model score. Details, and two bugs the online runs exposed, are in
[docs/benchmark.md](docs/benchmark.md).

Load ([scripts/loadtest.py](scripts/loadtest.py), this machine, one process, quote mode):
p95 80 ms at 1 client, 2615 ms at 20 clients,
13 to 16 requests per second either way.

Full tables, per-language and per-type breakdowns, and how to reproduce:
[docs/benchmark.md](docs/benchmark.md).

## Run it

You need **Python 3.12** and, for the first run only, **Node.js 20** to build the web app.

- **Windows:** double-click `RUN-AskTheRules.bat`. It creates the Python environment, writes `.env`, builds the web app when it changed, reads the demo documents into the index, starts the server and opens <http://127.0.0.1:8766>. The first run downloads the e5-small model (about 130 MB).
- **By hand:**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -e ".[local-models,redis]"
cd web; npm ci; npm run build; cd ..
.venv\Scripts\asktherules.exe ingest
.venv\Scripts\asktherules.exe serve --port 8766
```

Without a key, answers are quoted sentences with citations. For written answers, set `GEMINI_API_KEY` (or an Anthropic or OpenAI compatible key) in `.env`.

| Command | What it does |
|---|---|
| `asktherules ask "probation e porle koto credit nite parbo?" --no-llm` | one answer in the terminal, quote mode |
| `asktherules ingest` | reads the demo documents into `data/asktherules.db` |
| `asktherules serve` | the API and web app on port 8766 |
| `asktherules bench --suite offline` | ProBench in quote mode, results written to `evidence/` |
| `asktherules review` | a local page to hand-check `bench/review_sample.csv`: Y or N per question, saved at once |
| `docker compose up -d` | the API, a worker and Redis |

## Settings

All optional, in `.env` (copied from `.env.example`).

| Setting | Default | What it does |
|---|---|---|
| `ATR_LLM` | `auto` | `gemini`, `anthropic`, `openai`, `none`, or the first provider with a key |
| `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | empty | model keys; empty means quote mode |
| `ATR_EMBEDDER` | `onnx:e5-small` | the embedding model |
| `ATR_RERANK` | `lexical` | the reranker |
| `ATR_ABSTAIN` | `0.3` | support below this means no answer |
| `ATR_ADMIN_PASSWORD` | generated | Admin password, printed at start when empty |
| `ATR_DAILY_SPEND_USD` | `1.0` | model spend cap per day |
| `ATR_RATE_IP`, `ATR_RATE_USER` | `30`, `20` | requests per minute |
| `ATR_REDIS_URL` | empty | Redis for a shared cache, limits and queue |

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q          # 91 tests
.venv\Scripts\python.exe scripts\check_dashes.py
cd web; npm run build                            # type check and build
```

The tests cover parsing, the language layer, retrieval and freshness, quoting, the sentence check, the API, auth, limits and prompt injection in documents.

## Project structure

```
asktherules/ingest     fetch, parse, split into sections and sentences
asktherules/language   language detection, normalization, glossary rewrite
asktherules/retrieval  keyword and vector search, fusion, rerank, freshness
asktherules/answer     quote mode, written answers, sentence check, injection guard
asktherules/providers  embeddings and model clients
asktherules/api        FastAPI app and admin auth
asktherules/ops        cache, limits, job queue, tracing
asktherules/bench      ProBench dataset, runner and evidence files
corpus/demo       the fictional Demo University documents
bench/            ProBench questions
evidence/         benchmark results, each stamped with date, commit and machine
web/              the React interface
```

## Notes

- The questions are model-written and not yet hand-checked, and the corpus is small and
  tidy. Numbers here say how AskTheRules does on this benchmark, not on real university documents.
- Quote mode picks single sentences, so it fails comparison and multi-part questions
  (0% correct on test) and gives weak answers to some Bangla questions.
- Abstention is only moderately reliable offline: on test it abstains on about 60% of
  unanswerable questions and wrongly abstains on about 14% of answerable ones, 38% for Bangla.
- Free-tier Gemini quotas cut the online runs short (7 of 100 quoted on 17 Dec); Gemini
  3.5 Flash has not been measured since its token budget fix.
- One process; throughput stays near 14 to 16 requests per second on this machine however
  many clients connect.
- SQLite is the only store, by decision; there is no Postgres + pgvector option.
- The glossary is hand-written for this domain.

---

## Licence

MIT, see [LICENSE](LICENSE). Models, fonts and libraries keep their own licences, listed in
[docs/licences.md](docs/licences.md).
