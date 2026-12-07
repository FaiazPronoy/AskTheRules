# Research notes (M0)

Checked on 8 December 2026. Prices and limits change often: re-check the linked page before quoting a number. Items marked "unverified" came from secondary sources only.

## Storage

| Option | Version seen | Notes | Link |
|---|---|---|---|
| Postgres + pgvector | pgvector 0.8.2 (26 Feb 2026, fixes CVE-2026-3172 in parallel HNSW builds). EDB lists 0.8.6 and 0.8.7 later in 2026 (unverified upstream). | HNSW and IVFFlat indexes, iterative index scans since 0.8.0 help filtered search. Full text search with `tsvector` for the keyword side. Postgres 13+ supported per README mirror. | https://www.postgresql.org/about/news/pgvector-082-released-3245 |
| SQLite FTS5 | bundled with Python 3.12 sqlite3 | BM25 ranking built in. The default `unicode61` tokenizer needs care with Bangla vowel signs, so AskTheRules feeds it pre-tokenized, folded text. | https://sqlite.org/fts5.html |
| sqlite-vec | 0.1.x, 0.1.10 alphas in 2026, no 1.0 | Loadable extension. Not needed at demo scale: brute force cosine in numpy over a few thousand chunks takes under a millisecond. | https://github.com/asg017/sqlite-vec |
| SQLite vec1 | 0.7 (forum post, July 2026), not 1.0 | Official SQLite vector extension in progress. Worth watching. | https://sqlite.org/forum/forumpost/9fea7e0fbb6ddd2f |

Decision: SQLite (FTS5 + numpy vectors) is the default no-Docker store; Postgres + pgvector is the scale option behind the same interface. See DECISIONS.md D3.

## Multilingual embedding models (Bangla)

| Model | Size | Licence | Notes |
|---|---|---|---|
| intfloat/multilingual-e5-small (ONNX int8 via Xenova) | 118 MB file | MIT | Needs `query:` and `passage:` prefixes. A BRAC University FAQ retrieval study found it the best quality and speed trade-off for Bengali. |
| paraphrase-multilingual-MiniLM-L12-v2 (ONNX int8) | 118 MB | Apache-2.0 | Older paraphrase model, weaker on retrieval. |
| BAAI/bge-m3 (ONNX int8) | 568 MB | MIT | Strongest in our test but 1.1 GB RAM in process and 10x slower. |
| kazalbrur/bangla-embed-e5-small-banglish | 118M params | MIT | Self-reported MTEB(Indic) Bengali 0.698, Banglish tuned. No ONNX export, would need torch. Candidate for later. |
| Gemini embedding API | hosted | Google terms | Needs a key; used only in the provider comparison. |

Our own test on 30 Bangla, Banglish and English questions against all demo chunks (evidence/m0-embedding-test.json and evidence/m0-embedding-test-onnx-bge-m3.json):

| Embedder | recall@1 | recall@5 | MRR | Query time | Process memory after load |
|---|---|---|---|---|---|
| hashing (n-gram baseline) | 0.40 | 0.63 | 0.51 | 0.2 ms | 46 MB |
| e5-small int8 | 0.67 | 0.90 | 0.78 | 3.6 ms | about 530 MB more |
| MiniLM-L12 int8 | 0.47 | 0.70 | 0.56 | 3.0 ms | about 480 MB more |
| bge-m3 int8 | 0.80 | 0.97 | 0.86 | 28.9 ms | 1136 MB |

Choice: e5-small as the local default, hashing as the zero-download fallback and CI default. bge-m3 was deleted from the cache after the test to keep D: above the 3 GB floor.

Sources: https://huggingface.co/Xenova/multilingual-e5-small, https://huggingface.co/kazalbrur/bangla-embed-e5-small-banglish, https://arxiv.org/pdf/2402.05672, https://arxiv.org/pdf/2502.13595, https://dspace.bracu.ac.bd/bitstreams/aef74f93-ebd2-4880-8b64-dc180bbad433/download

## Rerankers

| Option | Licence | Notes |
|---|---|---|
| cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (ONNX int8, 119 MB) | Apache-2.0 | Multilingual cross encoder trained on translated MS MARCO. Runs on CPU. |
| bge-reranker-v2-m3 (ONNX int8, 571 MB) | Apache-2.0 | Better, too heavy for this machine next to a browser. |
| Cohere Rerank (hosted) | paid | Third-party listings show about $2 per 1M tokens for Rerank 4 Fast (unverified). Needs an account: not used. |
| Lexical feature reranker (AskTheRules) | ours | Query term coverage, number and course code match. No download. |

## LLM APIs

| Provider | Structured output | Streaming | Price notes |
|---|---|---|---|
| Gemini | `responseSchema` / JSON mode | `streamGenerateContent?alt=sse` | Free tier exists for Flash and Flash-Lite models (free tier data may be used to improve Google products). Paid Flash-Lite input listed at $0.15 per 1M tokens; several paid rates changed on 1 Dec 2026. https://ai.google.dev/gemini-api/docs/pricing |
| Anthropic | tool use / JSON output | SSE `stream: true` | Per-token pricing on the Anthropic site. Current models: claude-haiku-5-5, claude-sonnet-5-5, claude-opus-5-5. |
| OpenAI-compatible | `response_format` json_schema | SSE | Covers OpenAI, Groq, OpenRouter, local servers. |

AskTheRules uses a line protocol for generation (one sentence and its citation markers per line) instead of JSON, so each sentence can be checked and shown while the rest is still streaming. JSON schema output is used for the claim check, where streaming does not matter.

## RAG evaluation

- RAGAS faithfulness and answer relevance use an LLM judge. One small study found Pearson r of 0.77 to 0.83 against two human experts on 50 items, with a positive bias. A NQ experiment found the faithfulness score moves under both retrieval and generation damage, so it cannot say which part failed. Judges struggle on hallucination benchmarks (Vectara, FaithBench).
- Consequence for ProBench: the headline answer metric is rule based (gold key facts must appear, numbers must match, abstention is a label), so it is reproducible without a key. Retrieval is scored against gold sections. If an LLM judge is added later, its agreement with hand labels must be reported.

Sources: https://arxiv.org/pdf/2407.12873, https://arxiv.org/html/2505.04847v2, https://arxiv.org/pdf/2611.33428

## Bangla text processing

- Unicode: NFC, nukta forms (য়, ড়, ঢ়) are composition exclusions, khanda ta written as ta + hasant + ZWJ, zero width joiners, Bangla digits.
- Libraries: bnUnicodeNormalizer (MIT, word level rules), csebuetnlp normalizer (used by BanglaBERT). AskTheRules implements the small subset it needs (digits, joiners, khanda ta, vowel length folding for matching) to avoid a dependency on unmaintained packages; see docs/language-layer.md.
- Romanized Bangla has no standard spelling ("porle", "pore", "porley"). No good open transliterator was found; AskTheRules uses a domain glossary plus a light suffix rule, and measures it with an ablation.

Sources: https://pypi.org/project/bnunicodenormalizer, https://github.com/csebuetnlp/normalizer, https://arxiv.org/pdf/2306.01743v1.pdf
