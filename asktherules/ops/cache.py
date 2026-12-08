"""Answer cache keyed on the normalized question, the corpus version and the configuration.

A new or changed document changes the corpus version, so old answers stop matching
without any explicit invalidation.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any, Protocol

from asktherules.language.normalize import normalize_text


def cache_key(question: str, corpus_version: str, config_label: str) -> str:
    norm = " ".join(normalize_text(question).lower().split()).rstrip("?.! ।")
    raw = f"{norm}\x00{corpus_version}\x00{config_label}"
    return "asktherules:answer:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


class Cache(Protocol):
    def get(self, key: str) -> dict[str, Any] | None: ...
    def set(self, key: str, value: dict[str, Any], ttl_s: int) -> None: ...


class MemoryCache:
    def __init__(self, max_items: int = 2000) -> None:
        self._data: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.Lock()
        self.max_items = max_items

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires, raw = item
            if expires <= time.monotonic():
                del self._data[key]
                return None
            self._data.move_to_end(key)
        value: dict[str, Any] = json.loads(raw)
        return value

    def set(self, key: str, value: dict[str, Any], ttl_s: int) -> None:
        raw = json.dumps(value, ensure_ascii=False)
        with self._lock:
            self._data[key] = (time.monotonic() + ttl_s, raw)
            self._data.move_to_end(key)
            while len(self._data) > self.max_items:
                self._data.popitem(last=False)


class RedisCache:
    def __init__(self, client: Any) -> None:
        self.r = client

    def get(self, key: str) -> dict[str, Any] | None:
        raw = self.r.get(key)
        if raw is None:
            return None
        value: dict[str, Any] = json.loads(raw)
        return value

    def set(self, key: str, value: dict[str, Any], ttl_s: int) -> None:
        self.r.set(key, json.dumps(value, ensure_ascii=False), ex=ttl_s)
