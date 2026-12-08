"""Request tracing and structured logs.

Every answer produces one trace: retrieval time, rerank time, time to first sentence,
total time, tokens, cost, cache hit, abstained. Traces go to the store (for the dashboard
and the stats endpoint) and to a JSON log line. This is a simple equivalent of
OpenTelemetry spans; the field names follow its conventions so an exporter can be added.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

from asktherules.retrieval.store import SQLiteStore


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            data.update(extra)
        return json.dumps(data, ensure_ascii=False)


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger("asktherules")
    if any(isinstance(h.formatter, JsonFormatter) for h in root.handlers):
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level)
    root.propagate = False


log = logging.getLogger("asktherules.trace")

TRACE_FIELDS = (
    "trace_id",
    "retrieval_ms",
    "rerank_ms",
    "llm_first_token_ms",
    "first_sentence_ms",
    "total_ms",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "provider",
    "model",
    "mode",
    "abstained",
    "cache_hit",
    "language",
    "support",
    "corpus_version",
    "dropped_sentences",
    "llm_error",
    "rerank_error",
)


def record_trace(store: SQLiteStore, route: str, trace: dict[str, Any]) -> None:
    data = {k: trace[k] for k in TRACE_FIELDS if k in trace}
    store.add_trace(str(trace.get("trace_id", "")), route, data)
    log.info("answer", extra={"fields": {"route": route, **data}})


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


def summarize(traces: list[dict[str, Any]]) -> dict[str, Any]:
    first = [float(t["first_sentence_ms"]) for t in traces if "first_sentence_ms" in t]
    total = [float(t["total_ms"]) for t in traces if "total_ms" in t]
    hits = sum(1 for t in traces if t.get("cache_hit"))
    return {
        "requests": len(traces),
        "cache_hit_rate": round(hits / len(traces), 3) if traces else None,
        "first_sentence_ms": {"p50": percentile(first, 50), "p95": percentile(first, 95)},
        "total_ms": {"p50": percentile(total, 50), "p95": percentile(total, 95)},
        "abstained": sum(1 for t in traces if t.get("abstained")),
        "cost_usd": round(sum(float(t.get("cost_usd", 0) or 0) for t in traces), 6),
    }
