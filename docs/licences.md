# Licences and sources

AskTheRules itself is under the MIT licence (LICENSE). The licences below belong to the parts it uses.

## Documents

| Corpus | Source | Status | Licence | What is committed |
|---|---|---|---|---|
| corpus/demo | Written for this project: Demo University is fictional | Committed in full | Same as AskTheRules (pending) | Full text, two generated PDFs |
| corpus/bracu | Public pages of BRAC University, listed in corpus/bracu/manifest.json | Not fetched | Owned by BRAC University; no right to redistribute | URLs only. Fetched files stay in data/, which is gitignored |

Rules for the BRACU corpus:

- The fetcher (`asktherules fetch`) reads robots.txt first, sends one request at a time with a
  delay, uses a user agent that names the tool and no person, and accepts https only.
- The manifest records only the URL, date fetched and SHA-256.
- Nothing built on these documents (a demo, a dataset, screenshots with their text) is
  published without the owner's approval.

## Benchmark

`bench/probench.jsonl` asks about the fictional Demo University corpus only, so it carries
no third-party text. Questions were written by a model (claude-opus-5-5) and checked by a
script; `bench/review_sample.csv` lists 100 test questions for a human check that has not
happened yet. It is not published.

## Models

| Model | Use | Licence |
|---|---|---|
| Xenova/multilingual-e5-small (ONNX int8 of intfloat/multilingual-e5-small) | Main embedder | MIT |
| Xenova/paraphrase-multilingual-MiniLM-L12-v2 (ONNX int8) | Comparison embedder | Apache 2.0 |
| cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (ONNX quantized) | Optional reranker | Apache 2.0 |
| Gemini (gemini-3.5-flash-lite, gemini-3.5-flash) | Written answers and claim checks, via the owner's API key | Google API terms |

Model files are downloaded to the Hugging Face cache at run time and never committed.

## Code dependencies

Python: FastAPI, Starlette, uvicorn, httpx, pydantic, typer (MIT or BSD); onnxruntime (MIT);
tokenizers and huggingface_hub (Apache 2.0); numpy (BSD); python-multipart (Apache 2.0); pypdf (BSD); beautifulsoup4 (MIT);
fpdf2 (LGPL 3, used only by a script that builds the demo PDFs); redis (MIT).

Web: React (MIT), lucide-react (ISC), Vite (MIT), TypeScript (Apache 2.0). Fonts through
Fontsource: Libre Franklin, Courier Prime, Source Serif 4, Noto Sans Bengali and Noto Serif Bengali,
all under the SIL Open Font License 1.1.
