"""Rerankers and the support score used for abstention.

- lexical: IDF-weighted coverage of the query's content terms in the passage, with bonuses
  for matching numbers and course codes. No download. Its score is also the "support"
  signal used to decide whether to abstain.
- cross-encoder: multilingual mMiniLMv2 cross encoder (Apache-2.0), ONNX int8 on the CPU.
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter
from collections.abc import Sequence
from typing import Protocol

import numpy as np

from asktherules.answer.injection import strip_instructions
from asktherules.language.normalize import index_tokens
from asktherules.language.rewrite import RewrittenQuery
from asktherules.types import Passage

_NUMBER = re.compile(r"\b\d+(?:[.,]\d+)*\b")
_CODE = re.compile(r"\b[A-Z]{3}\d{3}[A-Z]?\b")


class IdfTable:
    """Document frequencies over the chunk index texts of one corpus version."""

    def __init__(self, texts: Sequence[str]) -> None:
        self.n = max(1, len(texts))
        df: Counter[str] = Counter()
        for t in texts:
            df.update(set(index_tokens(t)))
        self.df = df

    def idf(self, token: str) -> float:
        return math.log(1 + (self.n - self.df.get(token, 0) + 0.5) / (self.df.get(token, 0) + 0.5))


def coverage(query: str, passage_text: str, idf: IdfTable) -> float:
    """Share of the query's IDF mass that appears in the passage, in [0, 1]."""
    q = list(dict.fromkeys(index_tokens(query)))
    if not q:
        return 0.0
    p = set(index_tokens(passage_text))
    weights = [idf.idf(t) for t in q]
    total = sum(weights)
    hit = sum(w for t, w in zip(q, weights, strict=True) if t in p)
    return hit / total if total else 0.0


def concept_coverage(
    concepts: Sequence[tuple[str, ...]], passage_text: str, idf: IdfTable
) -> float:
    """IDF-weighted share of query concepts that the passage contains, in [0, 1].

    A concept is covered when every token of at least one of its forms is in the passage.
    Its weight is the highest IDF among its forms, so an out-of-corpus word such as
    "hostel" weighs a lot and pulls the support down, which is what abstention needs.
    """
    if not concepts:
        return 0.0
    p = set(index_tokens(passage_text))
    total = hit = 0.0
    for forms in concepts:
        token_sets = [set(index_tokens(f)) for f in forms]
        token_sets = [s for s in token_sets if s]
        if not token_sets:
            continue
        known = [t for s in token_sets for t in s if idf.df.get(t)]
        # Weight by the forms the corpus uses; an unknown word keeps the maximum weight.
        weight = (
            max(idf.idf(t) for t in known)
            if known
            else max(idf.idf(t) for s in token_sets for t in s)
        )
        total += weight
        if any(s <= p for s in token_sets):
            hit += weight
    return hit / total if total else 0.0


def specific_bonus(question: str, passage_text: str) -> float:
    """Course codes and numbers in the question that appear in the passage."""
    bonus = 0.0
    q_codes = set(_CODE.findall(question.upper()))
    if q_codes:
        p_codes = set(_CODE.findall(passage_text.upper()))
        bonus += 0.25 if q_codes & p_codes else -0.15
    q_nums = {n for n in _NUMBER.findall(question) if len(n) <= 6}
    if q_nums:
        p_nums = set(_NUMBER.findall(passage_text))
        bonus += 0.1 * len(q_nums & p_nums) / len(q_nums)
    return bonus


class Reranker(Protocol):
    name: str

    def score(self, query: RewrittenQuery, passages: list[tuple[str, str]]) -> list[float]: ...


class LexicalReranker:
    name = "lexical"

    def __init__(self, idf: IdfTable) -> None:
        self.idf = idf

    def score(self, query: RewrittenQuery, passages: list[tuple[str, str]]) -> list[float]:
        return [
            concept_coverage(query.concepts, text, self.idf)
            + specific_bonus(query.normalized, text)
            for _, text in passages
        ]


class CrossEncoderReranker:
    """cross-encoder/mmarco-mMiniLMv2-L12-H384-v1, int8 ONNX for AVX2 CPUs."""

    name = "cross-encoder"
    repo = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    onnx_file = "onnx/model_quint8_avx2.onnx"

    def __init__(self, threads: int = 2) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        from asktherules.providers.embed import download_model_files

        model_path, tok_path = download_model_files(self.repo, [self.onnx_file, "tokenizer.json"])
        self.tokenizer = Tokenizer.from_file(tok_path)
        self.tokenizer.enable_truncation(320)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        self.session = ort.InferenceSession(model_path, opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        self._lock = threading.Lock()

    def score(self, query: RewrittenQuery, passages: list[tuple[str, str]]) -> list[float]:
        if not passages:
            return []
        enc = self.tokenizer.encode_batch([(query.expanded, text) for _, text in passages])
        feeds = {
            "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
        }
        if "token_type_ids" in self.inputs:
            feeds["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
        with self._lock:
            logits = self.session.run(None, feeds)[0]
        flat = np.asarray(logits, dtype=np.float32).reshape(len(passages), -1)[:, 0]
        return [float(1 / (1 + math.exp(-x))) for x in flat]


_CE: CrossEncoderReranker | None = None
_CE_LOCK = threading.Lock()


def cross_encoder() -> CrossEncoderReranker:
    global _CE
    with _CE_LOCK:
        if _CE is None:
            _CE = CrossEncoderReranker()
        return _CE


def scoring_text(p: Passage) -> str:
    """Passage text used for scoring: context plus text, without instruction-like
    sentences, so injected text cannot pull a passage up."""
    return f"{p.doc_title}. {p.chunk.section_title}. {strip_instructions(p.chunk.text)[0]}"


def apply_rerank(
    reranker: Reranker, query: RewrittenQuery, passages: list[Passage]
) -> list[Passage]:
    scores = reranker.score(query, [(p.chunk.id, scoring_text(p)) for p in passages])
    # Ties are common with coverage scores; the fused retrieval score breaks them.
    top = max((p.score for p in passages), default=0.0) or 1.0
    for p, s in zip(passages, scores, strict=True):
        p.rerank_score = s + 0.05 * (p.score / top)
    return sorted(passages, key=lambda p: -(p.rerank_score or 0.0))
