"""HTTP API: public read-only routes, SSE answers, admin routes behind a login."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from asktherules import __version__
from asktherules.answer.engine import Engine
from asktherules.api.auth import COOKIE, SESSION_SECONDS, Auth
from asktherules.config import ROOT, Settings, get_settings
from asktherules.ops.cache import Cache, MemoryCache, RedisCache, cache_key
from asktherules.ops.limits import MemoryRateLimiter, RateLimiter, RedisRateLimiter, SpendCap
from asktherules.ops.queue import JobQueue, MemoryQueue, RedisQueue, Worker
from asktherules.ops.tracing import record_trace, setup_logging, summarize
from asktherules.providers.embed import get_embedder
from asktherules.providers.llm import LLM
from asktherules.retrieval.store import SQLiteStore
from asktherules.service import build_engine, ensure_corpus, open_store

log = logging.getLogger("asktherules.api")

DOC_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
USER_COOKIE = "asktherules_uid"
# A file that opens with a tag or comment and has one of these early on is HTML.
_HTML_TAG = re.compile(rb"<(html|head|body|meta|title|div|table|h[1-6]|p)[\s>/]")


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    mode: str = Field(default="auto", pattern="^(auto|extractive)$")


class LoginBody(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class State:
    def __init__(self) -> None:
        self.settings: Settings
        self.store: SQLiteStore
        self.engine: Engine
        self.extractive: Engine
        self.cache: Cache
        self.limiter: RateLimiter
        self.spend: SpendCap
        self.queue: JobQueue
        self.worker: Worker | None = None
        self.auth: Auth
        self.ready = False
        self.admin_password_generated = False


def _redis(url: str | None) -> Any | None:
    if not url:
        return None
    import redis

    return redis.Redis.from_url(url, decode_responses=True)


def create_app(
    settings: Settings | None = None,
    llm: LLM | None = None,
    redis_client: Any | None = None,
    start_worker: bool = True,
) -> FastAPI:
    st = State()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        setup_logging()
        st.settings = settings or get_settings()
        st.store = open_store(st.settings)
        await asyncio.to_thread(ensure_corpus, st.store, st.settings)
        r = redis_client if redis_client is not None else _redis(st.settings.redis_url)
        st.cache = RedisCache(r) if r is not None else MemoryCache()
        st.limiter = RedisRateLimiter(r) if r is not None else MemoryRateLimiter()
        st.spend = SpendCap(st.settings.daily_spend_usd, r)
        st.queue = RedisQueue(r) if r is not None else MemoryQueue()
        st.engine = build_engine(st.store, st.settings, llm=llm, spend=st.spend)
        st.extractive = build_engine(st.store, st.settings, use_llm=False)
        password = st.settings.admin_password
        if not password:
            password = secrets.token_urlsafe(12)
            st.admin_password_generated = True
            # Local single-user mode: show the one-off password on the console only.
            print(f"[asktherules] admin password for this run: {password}", flush=True)
        st.auth = Auth(password, st.settings.session_secret)
        if start_worker and r is None:
            st.worker = Worker(st.store, get_embedder(st.settings.embedder), st.queue)
            # The in-memory queue did not survive the restart, so queued jobs are lost too.
            st.worker.recover(("running", "queued"))
            st.worker.start()
        st.ready = True
        log.info(
            "ready",
            extra={
                "fields": {
                    "llm": getattr(st.engine.llm, "model", None),
                    "embedder": st.settings.embedder,
                }
            },
        )
        try:
            yield
        finally:
            st.ready = False
            if st.worker is not None:
                await asyncio.to_thread(st.worker.stop)
            st.store.close()

    app = FastAPI(
        title="AskTheRules",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.asktherules = st

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
            "form-action 'self'; object-src 'none'"
        )
        return response

    # helpers ---------------------------------------------------------------
    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def require_admin(request: Request) -> None:
        if not st.auth.verify(request.cookies.get(COOKIE)):
            raise HTTPException(401, "admin login required")

    def limit(key: str, n: int) -> None:
        ok, retry = st.limiter.hit(key, n)
        if not ok:
            raise HTTPException(
                429, f"rate limit reached, retry in {retry} s", headers={"Retry-After": str(retry)}
            )

    # health ----------------------------------------------------------------
    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        ok = st.ready
        detail: dict[str, Any] = {"ready": ok}
        if ok:
            docs = await asyncio.to_thread(st.store.documents)
            detail.update({"documents": len(docs), "corpus_version": st.store.corpus_version()})
            ok = len(docs) > 0
        return JSONResponse(detail, status_code=200 if ok else 503)

    # public ----------------------------------------------------------------
    @app.get("/api/info")
    async def info() -> dict[str, Any]:
        llm_ = st.engine.llm
        return {
            "version": __version__,
            "mode": "generated" if llm_ else "extractive",
            "provider": getattr(llm_, "provider", None),
            "model": getattr(llm_, "model", None),
            "embedder": st.settings.embedder,
            "reranker": st.settings.rerank,
            "corpus_version": st.store.corpus_version(),
            "spend_today_usd": round(st.spend.spent(), 6),
            "spend_cap_usd": st.spend.cap,
        }

    @app.post("/api/ask")
    async def ask(body: AskBody, request: Request) -> StreamingResponse:
        cookie_uid = request.cookies.get(USER_COOKIE)
        uid = cookie_uid or uuid.uuid4().hex
        ip = client_ip(request)
        limit(f"ip:{ip}", st.settings.rate_per_minute_ip)
        limit(f"user:{uid}", st.settings.rate_per_minute_user)
        if not cookie_uid:
            # A client that never keeps the cookie gets a new id each time; count it by IP too.
            limit(f"user-ip:{ip}", st.settings.rate_per_minute_user)
        engine = st.extractive if body.mode == "extractive" or st.engine.llm is None else st.engine
        cfg = engine.cfg
        label = (
            cfg.retrieval.label()
            + f" llm={getattr(engine.llm, 'model', 'none')}"
            + f" abstain={cfg.abstain_threshold} floor={cfg.generate_floor} check={cfg.claim_check}"
        )
        key = cache_key(body.question, st.store.corpus_version(), label)

        async def stream() -> AsyncIterator[bytes]:
            t0 = time.perf_counter()
            cached = await asyncio.to_thread(st.cache.get, key)
            if cached is not None:
                yield _sse({"type": "status", "state": "cached"})
                for ev in cached["events"]:
                    yield _sse(ev)
                trace = dict(cached["trace"])
                trace.update(
                    {
                        "trace_id": uuid.uuid4().hex[:16],
                        "cache_hit": True,
                        "total_ms": round((time.perf_counter() - t0) * 1000, 2),
                        "first_sentence_ms": round((time.perf_counter() - t0) * 1000, 2),
                        "cost_usd": 0.0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                    }
                )
                for k in ("llm_first_token_ms", "retrieval_ms", "rerank_ms"):
                    trace.pop(k, None)
                await asyncio.to_thread(record_trace, st.store, "/api/ask", trace)
                yield _sse({"type": "done", "answer": cached["answer"], "trace": trace})
                return
            replay: list[dict[str, Any]] = []
            async for ev in engine.events(body.question):
                if ev["type"] == "done":
                    ev = {k: v for k, v in ev.items() if k != "_answer"}
                    trace = ev["trace"]
                    trace["cache_hit"] = False
                    await asyncio.to_thread(record_trace, st.store, "/api/ask", trace)
                    if not trace.get("llm_error"):
                        await asyncio.to_thread(
                            st.cache.set,
                            key,
                            {"events": replay, "answer": ev["answer"], "trace": trace},
                            st.settings.cache_ttl_s,
                        )
                elif ev["type"] in ("sentence", "flag", "dropped", "retrieved", "fallback"):
                    replay.append(ev)
                yield _sse(ev)

        response = StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
        if USER_COOKIE not in request.cookies:
            response.set_cookie(
                USER_COOKIE, uid, max_age=365 * 86400, httponly=True, samesite="strict"
            )
        return response

    @app.get("/api/documents")
    async def documents() -> list[dict[str, Any]]:
        return await asyncio.to_thread(st.store.documents)

    @app.get("/api/documents/{doc_id}")
    async def document(doc_id: str, version: int | None = None) -> dict[str, Any]:
        doc = await asyncio.to_thread(st.store.document, doc_id)
        if doc is None:
            raise HTTPException(404, "no such document")
        v = version or doc["latest_version"]
        blocks = await asyncio.to_thread(st.store.blocks, doc_id, v)
        if not blocks:
            raise HTTPException(404, "no such version")
        chunks = [
            {
                "id": c.id,
                "section_id": c.section_id,
                "block_start": c.block_start,
                "block_end": c.block_end,
            }
            for c in await asyncio.to_thread(st.store.chunks_for_doc, doc_id)
            if c.version == v
        ]
        return {**doc, "version": v, "blocks": [asdict(b) for b in blocks], "chunks": chunks}

    @app.get("/api/bench")
    async def bench_index() -> list[dict[str, Any]]:
        out = []
        for p in sorted((ROOT / "evidence").glob("probench-*.json"), reverse=True):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            out.append(
                {"name": p.stem, "meta": data.get("meta", {}), "headline": data.get("headline", {})}
            )
        return out

    @app.get("/api/bench/{name}")
    async def bench_file(name: str) -> JSONResponse:
        if not re.fullmatch(r"probench-[a-z0-9-]+", name):
            raise HTTPException(404, "not found")
        path = ROOT / "evidence" / f"{name}.json"
        if not path.is_file():
            raise HTTPException(404, "not found")
        return JSONResponse(json.loads(path.read_text(encoding="utf-8")))

    @app.get("/api/stats")
    async def stats() -> dict[str, Any]:
        traces = await asyncio.to_thread(st.store.traces, 500)
        return {**summarize(traces), "spend_today_usd": round(st.spend.spent(), 6)}

    # admin -----------------------------------------------------------------
    @app.post("/api/admin/login")
    async def login(body: LoginBody, request: Request, response: Response) -> dict[str, bool]:
        limit(f"login:{client_ip(request)}", 5)
        if not st.auth.check_password(body.password):
            raise HTTPException(401, "wrong password")
        response.set_cookie(
            COOKIE,
            st.auth.issue(),
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="strict",
            path="/api",
        )
        return {"ok": True}

    @app.post("/api/admin/logout")
    async def logout(request: Request, response: Response) -> dict[str, bool]:
        if st.auth.verify(request.cookies.get(COOKIE)):
            # One admin account: signing out ends every session issued before now.
            st.auth.revoke_all()
        response.delete_cookie(COOKIE, path="/api")
        return {"ok": True}

    @app.get("/api/admin/me")
    async def me(request: Request) -> dict[str, bool]:
        return {"admin": st.auth.verify(request.cookies.get(COOKIE))}

    @app.get("/api/admin/jobs", dependencies=[Depends(require_admin)])
    async def jobs() -> list[dict[str, Any]]:
        return await asyncio.to_thread(st.store.jobs, 50)

    @app.get("/api/admin/traces", dependencies=[Depends(require_admin)])
    async def traces() -> list[dict[str, Any]]:
        return await asyncio.to_thread(st.store.traces, 100)

    @app.post("/api/admin/documents", status_code=202, dependencies=[Depends(require_admin)])
    async def upload(
        file: Annotated[UploadFile, File()],
        doc_id: Annotated[str, Form()],
        title: Annotated[str, Form(max_length=200)],
        effective_date: Annotated[str, Form()],
        kind: Annotated[str, Form()] = "policy",
        language: Annotated[str, Form()] = "en",
        amends: Annotated[str, Form()] = "",
    ) -> dict[str, str]:
        if not DOC_ID.match(doc_id):
            raise HTTPException(422, "doc_id: 3 to 64 lowercase letters, digits or hyphens")
        if not DATE.match(effective_date):
            raise HTTPException(422, "effective_date must be YYYY-MM-DD")
        if kind not in ("policy", "notice") or language not in ("en", "bn"):
            raise HTTPException(422, "kind must be policy or notice; language en or bn")
        amend_list = []
        for item in filter(None, (a.strip() for a in amends.split(","))):
            doc, _, section = item.partition("#")
            if not DOC_ID.match(doc) or not section:
                raise HTTPException(422, "amends: comma separated doc-id#section-id")
            amend_list.append({"doc": doc, "section": section})
        limit_bytes = st.settings.max_upload_mb * 1024 * 1024
        data = await file.read(limit_bytes + 1)
        if len(data) > limit_bytes:
            raise HTTPException(413, f"file is larger than {st.settings.max_upload_mb} MB")
        ext = _sniff(data)
        if ext is None:
            raise HTTPException(415, "only PDF, HTML or plain text files are accepted")
        job_id = uuid.uuid4().hex[:12]
        upload_dir = st.settings.data_dir / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        path = upload_dir / f"{job_id}{ext}"
        path.write_bytes(data)
        meta = {
            "id": doc_id,
            "title": title,
            "effective_date": effective_date,
            "kind": kind,
            "language": language,
            "amends": amend_list,
        }
        await asyncio.to_thread(st.store.add_job, job_id, "ingest", doc_id, file.filename)
        st.queue.push({"job_id": job_id, "path": str(path), "meta": meta})
        return {"job_id": job_id}

    @app.delete("/api/admin/documents/{doc_id}", dependencies=[Depends(require_admin)])
    async def delete(doc_id: str) -> dict[str, bool]:
        if not await asyncio.to_thread(st.store.delete_document, doc_id):
            raise HTTPException(404, "no such document")
        return {"deleted": True}

    # web app ---------------------------------------------------------------
    dist = ROOT / "web" / "dist"

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> Response:
        if path.startswith("api/"):
            raise HTTPException(404, "not found")
        target = (dist / path).resolve()
        if path and target.is_file() and dist.resolve() in target.parents:
            return FileResponse(target)
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse({"message": "web app not built: run `npm run build` in web/"})

    return app


def _sse(ev: dict[str, Any]) -> bytes:
    return f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n".encode()


def _sniff(data: bytes) -> str | None:
    if data[:5] == b"%PDF-":
        return ".pdf"
    head = data[:2048].removeprefix(b"\xef\xbb\xbf").lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html", b"<h1", b"<p")) or (
        head.startswith(b"<") and _HTML_TAG.search(head)
    ):
        return ".html"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\x00" in text:
        return None
    return ".txt"
