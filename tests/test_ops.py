from __future__ import annotations

import time

import fakeredis

from asktherules.ops.cache import MemoryCache, RedisCache, cache_key
from asktherules.ops.limits import MemoryRateLimiter, RedisRateLimiter, SpendCap
from asktherules.ops.queue import MemoryQueue, RedisQueue
from asktherules.ops.tracing import percentile, summarize


def test_cache_key_normalizes_question_and_includes_corpus_version() -> None:
    a = cache_key("What is the fee?", "v1", "cfg")
    assert a == cache_key("  what is the FEE ", "v1", "cfg")
    assert a != cache_key("What is the fee?", "v2", "cfg")
    assert a != cache_key("What is the fee?", "v1", "other")
    assert cache_key("ফি কত?", "v1", "c") == cache_key("ফি কত", "v1", "c")


def test_memory_cache_expires_and_evicts() -> None:
    c = MemoryCache(max_items=2)
    c.set("a", {"x": 1}, ttl_s=60)
    c.set("b", {"x": 2}, ttl_s=0)
    time.sleep(0.01)
    assert c.get("a") == {"x": 1} and c.get("b") is None
    c.set("c", {"x": 3}, 60)
    c.set("d", {"x": 4}, 60)
    assert c.get("a") is None


def test_redis_cache_roundtrip() -> None:
    c = RedisCache(fakeredis.FakeRedis(decode_responses=True))
    c.set("k", {"answer": "বাংলা"}, 60)
    assert c.get("k") == {"answer": "বাংলা"}


def test_rate_limiters_block_after_limit() -> None:
    for limiter in (MemoryRateLimiter(), RedisRateLimiter(fakeredis.FakeRedis())):
        results = [limiter.hit("ip:1", 3)[0] for _ in range(4)]
        assert results == [True, True, True, False]
        assert limiter.hit("ip:2", 3)[0]


def test_spend_cap_memory_and_redis() -> None:
    for cap in (SpendCap(0.01), SpendCap(0.01, fakeredis.FakeRedis(decode_responses=True))):
        assert cap.allowed()
        cap.record(0.006)
        assert cap.allowed()
        cap.record(0.006)
        assert not cap.allowed()
        assert round(cap.spent(), 3) == 0.012


def test_queues_roundtrip() -> None:
    for q in (MemoryQueue(), RedisQueue(fakeredis.FakeRedis(decode_responses=True))):
        q.push({"job_id": "1"})
        assert q.pop(1) == {"job_id": "1"}
        assert q.pop(0.1) is None


def test_percentiles_and_summary() -> None:
    assert percentile([1, 2, 3, 4, 5], 50) == 3
    assert percentile([], 95) is None
    s = summarize(
        [
            {"total_ms": 10, "first_sentence_ms": 5, "cache_hit": True},
            {"total_ms": 30, "first_sentence_ms": 15},
        ]
    )
    assert s["cache_hit_rate"] == 0.5 and s["total_ms"]["p50"] == 20
