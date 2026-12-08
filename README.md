# AskTheRules

AskTheRules answers questions about university rules from the rule documents only. Every sentence
links to the passage it comes from. When a newer notice changes a rule, it gives the
current rule and names the older one. When the documents do not answer, it says so. Ask in
English, Bangla, Banglish or a mix.

![Asking in Banglish, then opening the cited notice](docs/screenshots/demo.gif)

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

Details: [architecture](docs/architecture.md), [retrieval](docs/retrieval.md),
[language layer](docs/language-layer.md), [operations](docs/operations.md),
[security](docs/security.md), [interview notes](docs/INTERVIEW_NOTES.md).

## Quick start on Windows (no API key)

Needs Python 3.12 and Node 20 or newer.

```powershell
git clone <this repository> AskTheRules
cd AskTheRules
.\Run-AskTheRules.bat
```

The script creates a virtual environment, builds the web app once, ingests the demo corpus
and opens http://127.0.0.1:8765. The first run downloads the e5-small model (about 130 MB).
Without a key, answers are quoted sentences with citations. For written answers, copy
`.env.example` to `.env` and set `GEMINI_API_KEY` (or an Anthropic or OpenAI-compatible key).

From a terminal:

```powershell
.venv\Scripts\asktherules.exe ask "probation e porle koto credit nite parbo?" --no-llm
.venv\Scripts\asktherules.exe bench --suite offline
.venv\Scripts\asktherules.exe serve
```

## Screenshots

| Desktop | Phone |
|---|---|
| ![Answer with the source viewer](docs/screenshots/ask-desktop.jpg) | ![The documents do not answer](docs/screenshots/abstain-phone.jpg) |
| ![Bangla question, Bangla notice](docs/screenshots/ask-bangla-desktop.jpg) | ![Source as a bottom sheet](docs/screenshots/source-sheet-phone.jpg) |
| ![Evaluation page](docs/screenshots/evaluation-desktop.jpg) | |

## ProBench

308 questions about the demo corpus: 77 question groups, each asked in English, Bangla,
Banglish and mixed language. 72 (23%) cannot be answered from the documents. Types: fact,
number, changed rule, multi-part, comparison, false premise, unanswerable. Split by group
into dev (96, used for tuning) and test (212, reported). The questions were written by a
model and machine-checked against the sources; **no human has checked them yet**
([bench/review_sample.csv](bench/review_sample.csv) holds 100 test questions for that).

Scoring is rule-based: an answer is correct when it states every required fact (numbers
must match), and an unanswerable question is correct only if the system abstains.

Headline, quote mode (no model), test split, 212 questions
([evidence/probench-offline.json](evidence/probench-offline.json); run 3, started at commit 9b90e3a):

| Metric | Main | Query rewrite off | Freshness off |
|---|---|---|---|
| Gold section in top 5 | 97.5% | 89.4% | 96.9% |
| Correct (answerable) | 58.1% | 39.4% | 55.6% |
| Current rule used | 93.8% | 56.2% | 62.5% |
| Abstains when it should | 59.6% | 75.0% | 59.6% |
| Abstains when it should not | 14.4% | 41.9% | 14.4% |
| Quoted sentences found in their source | 100.0% | 100.0% | 100.0% |

Written answers (Gemini, free tier): quota errors sent 54 to 64 of 100 questions back to
quote mode, so there is no clean model score yet. Where Gemini 3.5 Flash Lite was reached it
answered 25 questions, 23 correctly. Details and the bug the Flash run exposed are in
[docs/benchmark.md](docs/benchmark.md).

Load ([scripts/loadtest.py](scripts/loadtest.py), this machine, one process, quote mode):
p95 80 ms at 1 client, 2615 ms at 20 clients,
13 to 16 requests per second either way.

Full tables, per-language and per-type breakdowns, and how to reproduce:
[docs/benchmark.md](docs/benchmark.md).

## Limitations

- The questions are model-written and not yet hand-checked, and the corpus is small and
  tidy. Numbers here say how AskTheRules does on this benchmark, not on real university documents.
- Quote mode picks single sentences, so it fails comparison and multi-part questions
  (0% correct on test) and gives weak answers to some Bangla questions.
- Abstention is only moderately reliable offline: on test it abstains on about 60% of
  unanswerable questions and wrongly abstains on about 14% of answerable ones, 38% for Bangla.
- Free-tier Gemini quotas cut the online runs short; see benchmark.md for how many answers
  fell back to quoting.
- One process; throughput stays near 14 to 16 requests per second on this machine however
  many clients connect.
- The Postgres + pgvector store is not built; SQLite is the only store.
- The glossary is hand-written for this domain.

## Licence

No licence has been chosen yet. See [LICENSE-PENDING.md](LICENSE-PENDING.md). All rights
reserved until then.
