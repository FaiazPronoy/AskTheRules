from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import fakeredis
import pytest
from fastapi.testclient import TestClient

from asktherules.api.app import create_app
from asktherules.config import Settings
from asktherules.providers.llm import MockLLM

PASSWORD = "test-admin-pass"


def settings(tmp_path: Path, demo_db: Path, **kw: Any) -> Settings:
    db = tmp_path / "api.db"
    db.write_bytes(demo_db.read_bytes())
    base: dict[str, Any] = {
        "data_dir": tmp_path,
        "db_path": db,
        "embedder": "hashing",
        "admin_password": PASSWORD,
        "session_secret": "s" * 32,
    }
    base.update(kw)
    return Settings(**base)


@pytest.fixture()
def client(tmp_path: Path, demo_db: Path) -> Iterator[TestClient]:
    app = create_app(settings(tmp_path, demo_db), llm=None)
    with TestClient(app) as c:
        yield c


def events(resp: Any) -> list[dict[str, Any]]:
    out = []
    for block in resp.text.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                out.append(json.loads(line[6:]))
    return out


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    r = client.get("/readyz")
    assert r.status_code == 200 and r.json()["documents"] == 12


def test_ask_streams_extractive_answer_with_states(client: TestClient) -> None:
    r = client.post("/api/ask", json={"question": "What is the minimum attendance required?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    evs = events(r)
    assert evs[0] == {"type": "status", "state": "searching"}
    assert any(e["type"] == "sentence" for e in evs)
    done = evs[-1]
    assert done["type"] == "done" and "75 percent" in done["answer"]["text"]
    assert done["trace"]["cache_hit"] is False and "_answer" not in done


def test_cache_hit_on_repeat_and_miss_after_new_document(client: TestClient) -> None:
    q = {"question": "What is the minimum attendance required?"}
    first = events(client.post("/api/ask", json=q))[-1]
    second_events = events(
        client.post("/api/ask", json={"question": "what is the minimum attendance required"})
    )
    assert second_events[0]["state"] == "cached"
    second = second_events[-1]
    assert second["trace"]["cache_hit"] is True
    assert second["answer"]["text"] == first["answer"]["text"]
    # A new document changes the corpus version, so the cached answer is not reused.
    login(client)
    upload(client, "extra-rules", b"<h1>Extra</h1><h2>Rule</h2><p>Lockers cost 200 BDT.</p>")
    wait_jobs(client)
    third = events(client.post("/api/ask", json=q))
    assert third[0]["state"] == "searching"


def login(client: TestClient) -> None:
    r = client.post("/api/admin/login", json={"password": PASSWORD})
    assert r.status_code == 200


def upload(
    client: TestClient, doc_id: str, data: bytes, name: str = "doc.html", **fields: str
) -> Any:
    form = {"doc_id": doc_id, "title": "Extra rules", "effective_date": "2026-06-01"}
    form.update(fields)
    return client.post("/api/admin/documents", data=form, files={"file": (name, data)})


def wait_jobs(client: TestClient, timeout: float = 20) -> list[dict[str, Any]]:
    end = time.time() + timeout
    while time.time() < end:
        jobs = client.get("/api/admin/jobs").json()
        if jobs and all(j["status"] in ("done", "error") for j in jobs):
            return list(jobs)
        time.sleep(0.1)
    raise AssertionError("jobs did not finish")


def test_admin_routes_need_login(client: TestClient) -> None:
    assert client.get("/api/admin/jobs").status_code == 401
    assert upload(client, "x-doc", b"<p>x</p>").status_code == 401
    assert client.delete("/api/admin/documents/handbook-2025").status_code == 401
    assert client.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    client.cookies.set("asktherules_admin", "eyJzdWIiOiJhZG1pbiJ9.bad")
    assert client.get("/api/admin/jobs").status_code == 401


def test_upload_is_type_checked_size_limited_and_ingested_by_worker(client: TestClient) -> None:
    login(client)
    assert upload(client, "img-doc", b"\x89PNG\r\n\x1a\n\x00\x00", "a.png").status_code == 415
    big = b"<p>" + b"a" * (11 * 1024 * 1024) + b"</p>"
    assert upload(client, "big-doc", big).status_code == 413
    assert upload(client, "Bad Id", b"<p>x</p>").status_code == 422
    assert upload(client, "ok-doc", b"<p>x</p>", effective_date="May 2026").status_code == 422
    r = upload(client, "locker-rules", b"<h1>Lockers</h1><h2>Fees</h2><p>Lockers cost 200 BDT.</p>")
    assert r.status_code == 202
    jobs = wait_jobs(client)
    assert jobs[0]["status"] == "done" and "locker-rules v1" in jobs[0]["detail"]
    broken = upload(client, "broken-doc", b"%PDF-1.4 not really a pdf")
    assert broken.status_code == 202
    jobs = wait_jobs(client)
    assert any(j["status"] == "error" and j["error"] for j in jobs)
    doc = client.get("/api/documents/locker-rules").json()
    assert doc["latest_version"] == 1 and doc["blocks"][0]["text"] == "Lockers cost 200 BDT."


def test_rate_limit_per_ip(tmp_path: Path, demo_db: Path) -> None:
    app = create_app(settings(tmp_path, demo_db, rate_per_minute_ip=2), llm=None)
    with TestClient(app) as c:
        codes = [
            c.post("/api/ask", json={"question": f"attendance {i}"}).status_code for i in range(3)
        ]
    assert codes == [200, 200, 429]


def test_rate_limit_per_user(tmp_path: Path, demo_db: Path) -> None:
    app = create_app(settings(tmp_path, demo_db, rate_per_minute_user=1), llm=None)
    with TestClient(app) as c:
        assert c.post("/api/ask", json={"question": "attendance"}).status_code == 200
        r = c.post("/api/ask", json={"question": "attendance again"})
        assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_question_validation(client: TestClient) -> None:
    assert client.post("/api/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422


def test_document_viewer_returns_blocks_and_chunk_ranges(client: TestClient) -> None:
    d = client.get("/api/documents/grading-2024").json()
    assert d["version"] == 1 and d["blocks"] and d["chunks"]
    assert any(b["page"] == 2 for b in d["blocks"])
    assert client.get("/api/documents/nope").status_code == 404


def test_generated_answer_streams_and_traces_tokens(tmp_path: Path, demo_db: Path) -> None:
    def script(system: str, user: str) -> str:
        return "Attendance must be at least 75 percent. [1]"

    llm = MockLLM(script, judge=lambda s, u: {"results": [{"index": 0, "supported": True}]})
    app = create_app(settings(tmp_path, demo_db), llm=llm)
    with TestClient(app) as c:
        evs = events(c.post("/api/ask", json={"question": "minimum attendance percent"}))
        states = [e["state"] for e in evs if e["type"] == "status"]
        assert states == ["searching", "writing", "checking"]
        done = evs[-1]
        assert done["answer"]["mode"] == "generated"
        assert done["trace"]["input_tokens"] > 0
        assert c.get("/api/info").json()["mode"] == "generated"
        login(c)
        traces = c.get("/api/admin/traces").json()
        assert traces and "total_ms" in traces[0]


def test_redis_backed_cache_limits_and_spend(tmp_path: Path, demo_db: Path) -> None:
    r = fakeredis.FakeRedis(decode_responses=True)
    app = create_app(settings(tmp_path, demo_db), llm=None, redis_client=r, start_worker=False)
    with TestClient(app) as c:
        q = {"question": "What is the minimum attendance required?"}
        c.post("/api/ask", json=q)
        assert events(c.post("/api/ask", json=q))[0]["state"] == "cached"
    assert any(k.startswith("asktherules:answer:") for k in r.scan_iter())
    assert any(k.startswith("asktherules:rate:") for k in r.scan_iter())
