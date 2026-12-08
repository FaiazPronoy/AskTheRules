# Security

## Threats and what stops them

| Threat | Defence | Test |
|---|---|---|
| A document tells the model what to do ("ignore all previous instructions...") | Instruction-like sentences are removed before scoring, prompting and quoting; the prompt marks sources as data; the answer must cite sources | `tests/test_security.py::test_injected_document_text_never_reaches_the_model`, `test_uploaded_document_cannot_instruct_the_system`, `tests/test_extractive.py::test_injected_instructions_never_appear_in_answers` |
| The model invents a fact or a number | Every line needs a valid `[n]`; every number in it must appear in the cited text; a judge call flags what it cannot confirm | `test_model_that_invents_numbers_or_skips_citations_is_overruled`, `tests/test_generate.py` |
| The model answers from its own knowledge | Low support abstains without calling the model; the system prompt forbids outside knowledge; uncited lines are dropped | `test_low_support_abstains_without_calling_the_model` |
| A question makes the server fetch a URL | Answering has no fetch path; only the CLI fetcher downloads, from a manifest | `test_question_with_a_url_never_fetches_it` |
| Oversized or hostile uploads | Admin only; 10 MB cap; type sniffed from bytes (PDF, HTML, text, Markdown); id, date and amends validated; parse errors end as failed jobs | `tests/test_api.py::test_upload_is_type_checked_size_limited_and_ingested_by_worker` |
| Path traversal | Document ids and bench names checked against strict patterns | `test_path_traversal_and_unknown_names_are_rejected` |
| Password guessing | 5 login attempts per minute per IP; HMAC-signed, HttpOnly, SameSite=Strict session cookie, 8 hours | `test_login_is_rate_limited`, `test_admin_routes_need_login` |
| Cost abuse | Per-IP and per-user rate limits; daily spend cap; cache | `tests/test_api.py`, `tests/test_ops.py` |
| Browser attacks | CSP `default-src 'self'`, `frame-ancestors 'none'`, `nosniff`, `X-Frame-Options: DENY`; React escapes text | `test_security_headers_are_set` |
| Exposed admin | `asktherules serve` refuses to bind beyond localhost without an admin password | CLI check |

## Secrets

- Keys live only in `.env`, which git ignores. `.env.example` has empty values.
- No code path prints a key. The model lister (`scripts/list_gemini_models.py`) sends the
  key in a header and prints model names only.
- If no admin password is set, a random one is generated at start and printed once to the
  local console.

## Known gaps

- The injection filter is pattern-based. A cleverly worded instruction can get past it; the
  citation and number checks limit the damage but cannot catch a supported-looking lie in a
  document.
- The judge is itself a model and can be wrong.
- Rate limits use fixed windows and trust the socket address; behind a proxy you need the
  proxy's client IP header handled.
- No virus scanning of uploads.
