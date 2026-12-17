# Decisions

Each entry: the decision, the reason, and what would change it.

## D1. A fictional demo corpus instead of BRAC University documents
University documents are copyrighted and the public demo and benchmark may only use documents whose licence allows it. AskTheRules ships "Demo University", twelve documents written for this project (handbook, grading, fees, credit transfer, convocation, course outlines and dated notices, two in Bangla, one adversarial). The rules are modelled on common private university rules in Bangladesh, not copied. The BRAC University manifest and fetcher exist (`corpus/bracu/manifest.json`, `asktherules fetch`), and fetched files stay in the gitignored `data/` folder. Publishing anything built on real university documents waits for the owner.

## D2. Local embedder: multilingual-e5-small (ONNX int8), hashing fallback
Measured on 30 mixed-language questions (docs/research.md). bge-m3 was best (MRR 0.86 vs 0.78) but used 1.1 GB of RAM and 29 ms per query on a machine that often has under 2 GB free. e5-small runs without torch through onnxruntime. The hashing embedder needs no download and is the CI default.

## D3. SQLite is the only store
The no-Docker mode must work. FTS5 gives BM25; vectors are float32 blobs searched with numpy, which is exact and fast at demo scale. Update (8 Dec 2026): the Postgres + pgvector adapter was not built in v1. Every path, including the Docker Compose setup, uses SQLite on a volume. It is the first item for scale work, together with batched trace writes (see docs/operations.md). Update (11 Dec 2026): the owner agreed to keep SQLite as the only store for this project. The unused `postgres` install extra was removed, and the `Store` interface stays as the place a second store would plug in.

## D4. Redis is optional
Cache, rate limit and queue have in-memory implementations and Redis implementations with the same interface. Tests run the Redis versions against fakeredis.

## D5. Generation uses a line protocol, not JSON
Each line is one sentence followed by citation markers like [1][3], or a single ABSTAIN line. This lets the server check and send each sentence while the model is still writing, which JSON output does not allow. The parser is strict: a sentence without a valid citation is dropped.

## D6. Rule-based answer scoring in ProBench
Gold answers are lists of key facts (with accepted variants). A model judge is not used for headline numbers, so the suite is reproducible without a key and has no judge bias. The weakness is that a correct paraphrase without the key fact counts as wrong; the rubric is in docs/benchmark.md.

## D7. Benchmark questions are authored by Claude and machine-checked; human check pending
All ProBench questions were written by Claude (claude-opus-5-5) from the demo documents and are marked so. A second pass script checks that every gold section exists and every key fact appears in a gold passage. No human has hand-checked them yet, so the "hand-checked subset" is a review file for the owner (`bench/review_sample.csv`). Headline numbers are labelled "machine-checked" until that review is done.

## D8. Abstention threshold tuned on the dev split only
ProBench has a dev split (used to tune the abstention threshold and the fusion weights) and a test split (reported). Tuning on the test split would inflate the numbers.

## D9. Using the owner's existing Gemini key for M9
The owner has a free Gemini key already used in the Dhal project. With the owner's blanket permission for this session, AskTheRules reads it from its own gitignored .env. Free tier only: no billing account is created and the daily spend cap stays at zero cost on the free tier.

## D10. MIT licence
On 17 Dec 2026 the owner chose the MIT licence for the code, the Demo University corpus and the ProBench questions (LICENSE, copyright Faiaz Abrar Zaman Pronoy). MIT lets anyone reuse the work, commercially too, as long as the copyright notice stays. Third-party models, fonts and libraries keep their own licences (docs/licences.md); the BRACU pages are not covered and are not in the repository.

## D11. Default abstain threshold 0.3
The offline dev sweep picked 0.3 in all three runs, so the server and the online bench use 0.3 unless ATR_ABSTAIN says otherwise. Earlier the code defaulted to 0.5, which abstained more than the tuned setting.

## D12. Extractive tuning rounds were kept, not overwritten
Runs 1, 2 and 3 of the offline suite are all saved in evidence/. Each change between them (course-aware sentence choice, number preference, a penalty for "this replaces" sentences) was checked on the dev split before the full run.

## D13. One name everywhere: AskTheRules
On 10 Dec 2026 the owner chose the name AskTheRules and asked that the earlier working name appear nowhere. The package, the CLI and the settings use it (`asktherules`, `ATR_*`), and so does the text of the Demo University documents. The benchmark keeps the name ProBench. Changing the corpus text changed the corpus version, so the offline suite was run again (see docs/benchmark.md). On 11 Dec 2026 the git history was rewritten the same way and every commit signed again; docs/benchmark.md maps the commit hashes recorded in `evidence/` to the new ones. Later the same day the owner also dropped the Bangla word that stood beside the wordmark, from the files, the screenshots and the history.

## D14. Free services only
On 17 Dec 2026 the owner decided that AskTheRules uses only free services: the free Gemini tier, GitHub's free plan and CI, and local models. No paid key, billing account or paid plan is used, including the Gemini API credit that comes with the owner's Google AI Pro plan, because claiming it needs a billing account. The cost of this choice: an online run stops at the free daily quota (93 of 100 questions on 17 Dec), so full online runs take more than one day.
