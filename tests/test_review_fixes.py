"""Regression tests for the 9 Dec 2026 review fixes."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import fakeredis

from asktherules.ops.limits import SpendCap
from asktherules.ops.queue import MemoryQueue, Worker, run_job
from asktherules.providers.embed import get_embedder
from asktherules.providers.llm import MockLLM
from asktherules.retrieval.retriever import Retriever
from asktherules.retrieval.store import SQLiteStore
from tests.test_generate import engine, run

# spend cap: concurrent answers cannot pass it together ------------------------------


def test_reservations_are_atomic_in_memory_and_redis() -> None:
    for cap in (SpendCap(0.01), SpendCap(0.01, fakeredis.FakeRedis(decode_responses=True))):
        assert cap.reserve(0.004) and cap.reserve(0.004)
        assert not cap.reserve(0.004)  # a third would pass the cap
        cap.release(0.004)
        cap.record(0.001)  # the real cost of the finished answer
        assert abs(cap.spent() - 0.005) < 1e-9
        assert cap.reserve(0.004)


def test_many_threads_never_overshoot_the_cap() -> None:
    cap = SpendCap(0.05)
    granted: list[bool] = []
    lock = threading.Lock()

    def take() -> None:
        ok = cap.reserve(0.01)
        with lock:
            granted.append(ok)

    threads = [threading.Thread(target=take) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(granted) == 5 and cap.spent() <= 0.05 + 1e-9


def test_engine_reserves_before_the_model_and_releases_after(store: SQLiteStore) -> None:
    class Recorder:
        def __init__(self) -> None:
            self.log: list[tuple[str, float]] = []

        def reserve(self, usd: float) -> bool:
            self.log.append(("reserve", usd))
            return True

        def release(self, usd: float) -> None:
            self.log.append(("release", usd))

        def record(self, usd: float) -> None:
            self.log.append(("record", usd))

    spend = Recorder()
    e = engine(store, MockLLM(lambda s, u: "ABSTAIN"))
    e.spend = spend
    run(e, "What is the minimum attendance?")
    kinds = [k for k, _ in spend.log]
    assert kinds[0] == "reserve" and kinds[-1] == "release"
    assert spend.log[0][1] == spend.log[-1][1]


def test_engine_releases_the_reservation_when_the_model_fails(store: SQLiteStore) -> None:
    cap = SpendCap(1.0)

    def boom(s: str, u: str) -> str:
        raise RuntimeError("provider down")

    e = engine(store, MockLLM(boom))
    e.spend = cap
    _, trace, _ = run(e, "What is the minimum attendance?")
    assert trace.get("llm_error") and cap.spent() == 0.0


# uploads, jobs and traces do not pile up ---------------------------------------------


def test_ingestion_deletes_the_uploaded_file(store: SQLiteStore, tmp_path: Path) -> None:
    for name, data, status in (
        ("good.html", b"<h1>Lockers</h1><h2>Fees</h2><p>Lockers cost 200 BDT.</p>", "done"),
        ("bad.pdf", b"%PDF-1.4 not really a pdf", "error"),
    ):
        path = tmp_path / name
        path.write_bytes(data)
        job_id = name.split(".")[0]
        store.add_job(job_id, "ingest", "locker-rules", name)
        meta = {"id": "locker-rules", "title": "Lockers", "effective_date": "2026-01-01"}
        run_job(store, get_embedder("hashing"), {"job_id": job_id, "path": str(path), "meta": meta})
        job = store.job(job_id)
        assert job is not None and job["status"] == status
        assert not path.exists()


def test_worker_start_fails_jobs_left_unfinished(store: SQLiteStore) -> None:
    store.add_job("was-running", "ingest", "x", "a.pdf")
    store.update_job("was-running", status="running")
    store.add_job("was-queued", "ingest", "y", "b.pdf")
    store.add_job("finished", "ingest", "z", "c.pdf")
    store.update_job("finished", status="done")
    Worker(store, get_embedder("hashing"), MemoryQueue()).recover(("running", "queued"))
    status = {j["id"]: (j["status"], j["error"]) for j in store.jobs()}
    assert status["was-running"][0] == "error" and "upload it again" in status["was-running"][1]
    assert status["was-queued"][0] == "error"
    assert status["finished"] == ("done", None)


def test_traces_table_stays_bounded(store: SQLiteStore) -> None:
    store.TRACES_KEPT = 50  # type: ignore[misc]
    for i in range(400):
        store.add_trace(f"t{i:04d}", "/api/ask", {"total_ms": i})
    n = store._q("SELECT COUNT(*) FROM traces")[0][0]
    assert 50 <= n < 150  # pruned every 100 inserts
    newest = store.traces(1)[0]
    assert newest["total_ms"] == 399


# a document deleted mid-question does not crash the answer ------------------------------


def test_retrieval_skips_a_document_deleted_mid_question(
    store: SQLiteStore, monkeypatch: Any
) -> None:
    from asktherules.retrieval.retriever import RetrievalConfig
    from tests.conftest import AS_OF

    r = Retriever(store)
    real = store.all_meta

    def without_handbook() -> Any:
        metas = dict(real())
        metas.pop("handbook-2025", None)
        return metas

    monkeypatch.setattr(store, "all_meta", without_handbook)
    res = r.search("minimum attendance", RetrievalConfig(embedder="hashing", as_of=AS_OF))
    assert all(p.chunk.doc_id != "handbook-2025" for p in res.passages)
