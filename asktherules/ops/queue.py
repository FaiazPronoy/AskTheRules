"""Ingestion queue and worker.

The API stores an uploaded file, records a job and pushes its id. A worker pops jobs,
runs ingestion and writes progress and errors to the jobs table, which the admin screen
polls. With Redis the worker is a separate process (`asktherules worker`); without Redis an
in-process worker thread uses a local queue.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import queue
import threading
from pathlib import Path
from typing import Any, Protocol

from asktherules.ingest.pipeline import ingest_bytes, meta_from_manifest
from asktherules.providers.embed import Embedder
from asktherules.retrieval.store import SQLiteStore

log = logging.getLogger("asktherules.worker")


class JobQueue(Protocol):
    def push(self, job: dict[str, Any]) -> None: ...
    def pop(self, timeout_s: float) -> dict[str, Any] | None: ...


class MemoryQueue:
    def __init__(self) -> None:
        self._q: queue.Queue[str] = queue.Queue()

    def push(self, job: dict[str, Any]) -> None:
        self._q.put(json.dumps(job))

    def pop(self, timeout_s: float) -> dict[str, Any] | None:
        try:
            job: dict[str, Any] = json.loads(self._q.get(timeout=timeout_s))
            return job
        except queue.Empty:
            return None


class RedisQueue:
    KEY = "asktherules:ingest"

    def __init__(self, client: Any) -> None:
        self.r = client

    def push(self, job: dict[str, Any]) -> None:
        self.r.lpush(self.KEY, json.dumps(job))

    def pop(self, timeout_s: float) -> dict[str, Any] | None:
        item = self.r.brpop([self.KEY], timeout=max(1, int(timeout_s)))
        if item is None:
            return None
        job: dict[str, Any] = json.loads(item[1])
        return job


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def run_job(store: SQLiteStore, embedder: Embedder, job: dict[str, Any]) -> None:
    job_id = job["job_id"]
    store.update_job(job_id, status="running", started_at=_now(), progress=0.05)
    path = Path(job["path"])
    try:
        meta = meta_from_manifest(job["meta"], f"upload:{path.name}")

        def progress(p: float, msg: str) -> None:
            store.update_job(job_id, progress=round(p, 2), detail=msg)

        try:
            data = path.read_bytes()
        finally:
            # The text now lives in the store; the uploaded copy is not kept either way.
            path.unlink(missing_ok=True)
        result = ingest_bytes(store, meta, data, path.name, embedder, progress)
        state = "new version" if result.new_version else "unchanged, same content"
        store.update_job(
            job_id,
            status="done",
            progress=1.0,
            finished_at=_now(),
            detail=f"{result.doc_id} v{result.version}: {result.chunks} chunks, {state}",
        )
    except Exception as exc:  # report every failure on the job instead of crashing
        log.warning("ingestion job %s failed: %s", job_id, exc)
        store.update_job(
            job_id, status="error", finished_at=_now(), error=f"{type(exc).__name__}: {exc}"[:500]
        )


class Worker:
    def __init__(self, store: SQLiteStore, embedder: Embedder, q: JobQueue) -> None:
        self.store = store
        self.embedder = embedder
        self.q = q
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_forever(self) -> None:
        while not self._stop.is_set():
            job = self.q.pop(timeout_s=0.5)
            if job is not None:
                run_job(self.store, self.embedder, job)

    def recover(self, statuses: tuple[str, ...] = ("running",)) -> None:
        """Fail jobs a crashed or stopped worker left unfinished."""
        n = self.store.fail_unfinished_jobs(statuses)
        if n:
            log.warning("marked %d unfinished ingestion job(s) as failed", n)

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.run_forever, name="asktherules-worker", daemon=True
        )
        self._thread.start()

    def stop(self, timeout_s: float = 10.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout_s)
