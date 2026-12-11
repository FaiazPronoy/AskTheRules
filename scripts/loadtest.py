"""Load test: a real uvicorn server on this machine, concurrent clients over HTTP.

Runs in quote mode (no model, no spend). Questions come from ProBench; a Zipf-like
draw repeats popular questions so the cache is exercised the way real traffic would.

    python scripts/loadtest.py --requests 400 --concurrency 20
"""

from __future__ import annotations

import argparse
import asyncio
import random
import shutil
import socket
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import uvicorn

from asktherules.api.app import create_app
from asktherules.bench.dataset import load_questions
from asktherules.bench.evidence import meta, save
from asktherules.config import Settings
from asktherules.ops.tracing import percentile

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def one(client: httpx.AsyncClient, q: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    first: float | None = None
    status = 0
    cached = False
    async with client.stream("POST", "/api/ask", json={"question": q, "mode": "extractive"}) as r:
        status = r.status_code
        async for line in r.aiter_lines():
            if '"type": "sentence"' in line or '"type":"sentence"' in line:
                first = first or (time.perf_counter() - t0) * 1000
            if '"state": "cached"' in line or '"state":"cached"' in line:
                cached = True
            if '"type": "done"' in line or '"type":"done"' in line:
                first = first or (time.perf_counter() - t0) * 1000
    return {
        "status": status,
        "total_ms": (time.perf_counter() - t0) * 1000,
        "first_ms": first,
        "cached": cached,
    }


async def drive(
    base: str, questions: list[str], concurrency: int
) -> tuple[list[dict[str, Any]], float]:
    sem = asyncio.Semaphore(concurrency)
    results: list[dict[str, Any]] = []
    limits = httpx.Limits(max_connections=concurrency)
    async with httpx.AsyncClient(base_url=base, timeout=60, limits=limits) as client:

        async def task(q: str) -> None:
            async with sem:
                try:
                    results.append(await one(client, q))
                except httpx.HTTPError as e:
                    results.append({"status": -1, "error": type(e).__name__, "total_ms": 0.0})

        t0 = time.perf_counter()
        await asyncio.gather(*(task(q) for q in questions))
        wall = time.perf_counter() - t0
    return results, wall


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--requests", type=int, default=400)
    ap.add_argument("--concurrency", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--zipf", type=float, default=1.1)
    args = ap.parse_args()

    src = ROOT / "data" / "asktherules.db"
    if not src.exists():
        raise SystemExit("run `asktherules ingest` first to build data/asktherules.db")
    tmp = Path(tempfile.mkdtemp(prefix="asktherules-load-"))
    db = tmp / "load.db"
    shutil.copy(src, db)
    settings = Settings(
        data_dir=tmp,
        db_path=db,
        llm="none",
        rate_per_minute_ip=10**6,
        rate_per_minute_user=10**6,
        admin_password="load-test-only",
        session_secret="l" * 32,
    )
    app = create_app(settings, llm=None, start_worker=False)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)

    pool = [q.question for q in load_questions()]
    rng = random.Random(args.seed)
    rng.shuffle(pool)
    weights = [1 / (i + 1) ** args.zipf for i in range(len(pool))]
    questions = rng.choices(pool, weights=weights, k=args.requests)
    base = f"http://127.0.0.1:{port}"
    try:
        asyncio.run(drive(base, pool[:5], 5))  # warm the models
        results, wall = asyncio.run(drive(base, questions, args.concurrency))
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)

    ok = [r for r in results if r["status"] == 200]
    hits = [r for r in ok if r.get("cached")]
    misses = [r for r in ok if not r.get("cached")]

    def lat(rs: list[dict[str, Any]], key: str) -> dict[str, float | None]:
        xs = [float(r[key]) for r in rs if r.get(key) is not None]
        return {
            "p50": percentile(xs, 50),
            "p95": percentile(xs, 95),
            "max": max(xs) if xs else None,
        }

    out = {
        "meta": meta(
            seed=args.seed,
            suite="loadtest",
            provider="none (quote mode)",
            model=None,
            server="uvicorn, 1 process, 127.0.0.1",
            embedder=settings.embedder,
            note="Client and server on the same machine.",
        ),
        "requests": args.requests,
        "concurrency": args.concurrency,
        "wall_s": round(wall, 2),
        "throughput_rps": round(len(ok) / wall, 2),
        "errors": len(results) - len(ok),
        "cache_hit_rate": round(len(hits) / max(1, len(ok)), 3),
        "total_ms": lat(ok, "total_ms"),
        "first_sentence_ms": lat(ok, "first_ms"),
        "uncached_total_ms": lat(misses, "total_ms"),
        "cached_total_ms": lat(hits, "total_ms"),
    }
    path = save(f"loadtest-c{args.concurrency}.json", out)
    print(
        f"{len(ok)}/{len(results)} ok, {out['throughput_rps']} req/s, "
        f"p95 total {out['total_ms']['p95']} ms, p95 uncached {out['uncached_total_ms']['p95']} ms, "
        f"cache hits {out['cache_hit_rate']}"
    )
    print(f"saved {path}")


if __name__ == "__main__":
    main()
