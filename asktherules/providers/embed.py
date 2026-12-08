"""Embedding providers.

- hashing: deterministic character n-gram hashing. No download, no key. A weak but honest
  baseline and the CI default.
- onnx:<name>: small multilingual models run locally with onnxruntime (no torch).
- gemini: Gemini embedding API, used only when a key is configured.
"""

from __future__ import annotations

import hashlib
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt

from asktherules.language.normalize import fold, normalize_text, raw_tokens

Vector = npt.NDArray[np.float32]


class Embedder(Protocol):
    name: str
    dim: int

    def embed_queries(self, texts: list[str]) -> Vector: ...

    def embed_passages(self, texts: list[str]) -> Vector: ...


def _l2(m: npt.NDArray[np.float32]) -> Vector:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (m / norms).astype(np.float32)


class HashingEmbedder:
    """Character 3 to 5 gram hashing into a fixed space, with folded Bangla."""

    def __init__(self, dim: int = 1024) -> None:
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _one(self, text: str) -> npt.NDArray[np.float32]:
        v = np.zeros(self.dim, dtype=np.float32)
        for tok in raw_tokens(text):
            tok = f" {fold(tok)} "
            for n in (3, 4, 5):
                for i in range(max(1, len(tok) - n + 1)):
                    h = hashlib.blake2b(tok[i : i + n].encode(), digest_size=8).digest()
                    idx = int.from_bytes(h[:4], "little") % self.dim
                    sign = 1.0 if h[4] & 1 else -1.0
                    v[idx] += sign
        return v

    def embed_queries(self, texts: list[str]) -> Vector:
        return _l2(np.stack([self._one(t) for t in texts])) if texts else _empty(self.dim)

    def embed_passages(self, texts: list[str]) -> Vector:
        return self.embed_queries(texts)


def _empty(dim: int) -> Vector:
    return np.zeros((0, dim), dtype=np.float32)


@dataclass(frozen=True, slots=True)
class OnnxModelSpec:
    repo: str
    onnx_file: str
    query_prefix: str
    passage_prefix: str
    pooling: str  # "mean" or "cls"
    licence: str
    max_tokens: int = 256


ONNX_MODELS: dict[str, OnnxModelSpec] = {
    "e5-small": OnnxModelSpec(
        "Xenova/multilingual-e5-small",
        "onnx/model_quantized.onnx",
        "query: ",
        "passage: ",
        "mean",
        "MIT (intfloat/multilingual-e5-small)",
    ),
    "minilm-l12": OnnxModelSpec(
        "Xenova/paraphrase-multilingual-MiniLM-L12-v2",
        "onnx/model_quantized.onnx",
        "",
        "",
        "mean",
        "Apache-2.0 (sentence-transformers)",
    ),
    "bge-m3": OnnxModelSpec(
        "Xenova/bge-m3", "onnx/model_quantized.onnx", "", "", "cls", "MIT (BAAI/bge-m3)", 512
    ),
}


def model_cache_dir() -> str:
    return os.environ.get("HF_HOME") or str(
        Path("D:/DevCache/hf") if Path("D:/").exists() else Path.home() / ".cache" / "huggingface"
    )


def download_model_files(repo: str, files: list[str]) -> list[str]:
    from huggingface_hub import hf_hub_download

    os.environ.setdefault("HF_HOME", model_cache_dir())
    return [hf_hub_download(repo, f) for f in files]


class OnnxEmbedder:
    """Runs a quantized ONNX sentence embedding model on the CPU."""

    def __init__(self, key: str, threads: int = 2, batch_size: int = 16) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        if key not in ONNX_MODELS:
            raise ValueError(f"unknown local model {key!r}; choose from {sorted(ONNX_MODELS)}")
        self.spec = ONNX_MODELS[key]
        self.name = f"onnx:{key}"
        model_path, tok_path = download_model_files(
            self.spec.repo, [self.spec.onnx_file, "tokenizer.json"]
        )
        self.tokenizer = Tokenizer.from_file(tok_path)
        self.tokenizer.enable_truncation(self.spec.max_tokens)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(model_path, opts, providers=["CPUExecutionProvider"])
        self.input_names = {i.name for i in self.session.get_inputs()}
        self.batch_size = batch_size
        self._lock = threading.Lock()
        probe = self._run(["probe"])
        self.dim = int(probe.shape[1])

    def _run(self, texts: list[str]) -> Vector:
        out: list[npt.NDArray[np.float32]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = [normalize_text(t) for t in texts[start : start + self.batch_size]]
            enc = self.tokenizer.encode_batch(batch)
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feeds: dict[str, npt.NDArray[np.int64]] = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.input_names:
                feeds["token_type_ids"] = np.zeros_like(ids)
            with self._lock:
                hidden = self.session.run(None, feeds)[0]
            if self.spec.pooling == "cls":
                pooled = hidden[:, 0, :]
            else:
                m = mask[:, :, None].astype(np.float32)
                pooled = (hidden * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
            out.append(pooled.astype(np.float32))
        return _l2(np.concatenate(out)) if out else _empty(getattr(self, "dim", 384))

    def embed_queries(self, texts: list[str]) -> Vector:
        return self._run([self.spec.query_prefix + t for t in texts])

    def embed_passages(self, texts: list[str]) -> Vector:
        return self._run([self.spec.passage_prefix + t for t in texts])


_CACHE: dict[str, Embedder] = {}
_CACHE_LOCK = threading.Lock()


def get_embedder(name: str) -> Embedder:
    """Build an embedder by name: hashing, onnx:e5-small, onnx:minilm-l12, gemini."""
    with _CACHE_LOCK:
        if name in _CACHE:
            return _CACHE[name]
        embedder: Embedder
        if name.startswith("hashing"):
            dim = int(name.split("-")[1]) if "-" in name else 1024
            embedder = HashingEmbedder(dim)
        elif name.startswith("onnx:"):
            embedder = OnnxEmbedder(name.split(":", 1)[1])
        elif name.startswith("gemini"):
            from asktherules.providers.gemini import GeminiEmbedder

            embedder = GeminiEmbedder()
        else:
            raise ValueError(f"unknown embedder {name!r}")
        _CACHE[name] = embedder
        return embedder
