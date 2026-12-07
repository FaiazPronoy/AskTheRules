# Competitors and where AskTheRules differs

| Product or kit | What it does well | Where AskTheRules differs | Where AskTheRules is weaker |
|---|---|---|---|
| ChatGPT / Gemini / Claude with file upload | Strong language ability, any format, fluent Bangla | AskTheRules never answers from model knowledge, abstains when the documents are silent, and shows which version of a rule it used. It measures abstention. | Far less fluent, no general reasoning, small corpus. |
| NotebookLM | Source grounded answers with inline citations, good UX | AskTheRules checks each sentence against its citation before showing it, knows that a newer notice overrides an older rule, and ships an open benchmark. Runs without a key. | No audio overviews, no large multi-format ingestion, Google-scale models. |
| Perplexity and web answer engines | Citations, freshness from the web | AskTheRules works on a closed, versioned corpus and refuses to fetch arbitrary URLs. | Not a web search tool. |
| LlamaIndex, LangChain, Haystack | Rich building blocks, many connectors | AskTheRules is an opinionated service: streaming, caching, rate limits, tracing and a benchmark are built in and tested. | Fewer integrations. Kits are more flexible. |
| RAGFlow, Dify, AnythingLLM, Open WebUI RAG | Full apps with document upload and chat | Per-sentence claim check, measured abstention, effective dates and supersession, Bangla and Banglish layer. | Smaller feature set, single tenant, no plugin ecosystem. |
| RAGAS, TruLens, DeepEval | Evaluation frameworks | ProBench is a dataset plus rule-based scorer for Bangla, English and Banglish, reproducible with no key. | Fewer metric types, our dataset is small and authored by us. |
| University chatbots (FAQ bots) | Answer common questions | AskTheRules cites the rule text and date, says when a notice changed a rule. | No live integration with student records. |

Honest summary: the individual techniques (hybrid search, reranking, citations, abstention) are known. AskTheRules's contribution is putting them together for a low-resource language mix, checking claims before display, treating rule versions as first class, and publishing the numbers.
