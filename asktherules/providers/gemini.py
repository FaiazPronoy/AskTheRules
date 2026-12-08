"""Gemini embedding adapter (used only when GEMINI_API_KEY is set)."""

from __future__ import annotations

import os
import time

import httpx
import numpy as np

from asktherules.providers.embed import Vector, _l2


class GeminiEmbedder:
    def __init__(self, model: str | None = None, dim: int = 768) -> None:
        self.model = model or os.environ.get("ATR_GEMINI_EMBED_MODEL", "gemini-embedding-001")
        self.dim = dim
        self.name = f"gemini:{self.model}:{dim}"
        self._key = os.environ.get("GEMINI_API_KEY", "")
        if not self._key:
            raise RuntimeError("GEMINI_API_KEY is not set")

    def _embed(self, texts: list[str], task: str) -> Vector:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}"
            ":batchEmbedContents"
        )
        out: list[list[float]] = []
        with httpx.Client(timeout=60) as client:
            for start in range(0, len(texts), 50):
                batch = texts[start : start + 50]
                body = {
                    "requests": [
                        {
                            "model": f"models/{self.model}",
                            "taskType": task,
                            "outputDimensionality": self.dim,
                            "content": {"parts": [{"text": t}]},
                        }
                        for t in batch
                    ]
                }
                for attempt in range(4):
                    r = client.post(url, headers={"x-goog-api-key": self._key}, json=body)
                    if r.status_code == 429 and attempt < 3:
                        time.sleep(15 * (attempt + 1))
                        continue
                    break
                if r.status_code >= 400:
                    raise RuntimeError(f"Gemini embedding HTTP {r.status_code}: {r.text[:200]}")
                out.extend(e["values"] for e in r.json()["embeddings"])
        return _l2(np.array(out, dtype=np.float32))

    def embed_queries(self, texts: list[str]) -> Vector:
        return self._embed(texts, "RETRIEVAL_QUERY")

    def embed_passages(self, texts: list[str]) -> Vector:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")
