"""Command line: asktherules ingest | ask | serve | worker | bench | fetch."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Annotated

import typer

from asktherules.config import ROOT, get_settings

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="AskTheRules: answers only from your documents, with citations.",
)


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


@app.command()
def ingest(
    manifest: Annotated[Path | None, typer.Option(help="Manifest JSON")] = None,
    embedder: Annotated[str | None, typer.Option(help="hashing, onnx:e5-small, ...")] = None,
) -> None:
    """Ingest every document of a manifest (new content creates a new version)."""
    _utf8()
    from asktherules.ingest.pipeline import ingest_manifest
    from asktherules.providers.embed import get_embedder
    from asktherules.service import open_store

    settings = get_settings()
    store = open_store(settings)
    names = [embedder or settings.embedder]
    results = ingest_manifest(
        store,
        manifest or settings.corpus_manifest,
        [get_embedder(n) for n in names],
        fetched_dir=settings.data_dir / "fetched",
    )
    for r in results:
        state = "new version" if r.new_version else "unchanged"
        typer.echo(f"{r.doc_id:32} v{r.version}  {r.chunks:3} chunks  {state}")
    typer.echo(f"corpus version {store.corpus_version()}, embedder {', '.join(names)}")


@app.command()
def ask(
    question: str,
    no_llm: Annotated[bool, typer.Option("--no-llm", help="Extractive answer only")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print the raw answer")] = False,
) -> None:
    """Ask one question from the command line."""
    _utf8()
    from asktherules.answer.engine import answer_to_dict
    from asktherules.service import build_engine, ensure_corpus, open_store

    settings = get_settings()
    store = open_store(settings)
    ensure_corpus(store, settings)
    engine = build_engine(store, settings, use_llm=not no_llm)
    answer, trace = asyncio.run(engine.answer(question))
    if as_json:
        typer.echo(
            json.dumps(
                {"answer": answer_to_dict(answer), "trace": trace}, ensure_ascii=False, indent=2
            )
        )
        return
    typer.echo(f"[{answer.language}, {answer.mode}{', abstained' if answer.abstained else ''}]")
    for s in answer.sentences:
        marks = "".join(f"[{n}]" for n in s.citations)
        flag = "" if s.supported else "  (flagged: not supported)"
        typer.echo(f"  {s.text} {marks}{flag}")
    for n in answer.notes:
        typer.echo(f"  note: {n}")
    for c in answer.citations or answer.closest:
        page = f", page {c.page}" if c.page else ""
        old = f", superseded by {c.superseded_by}" if c.superseded_by else ""
        typer.echo(
            f"  [{c.n}] {c.doc_title}, {c.section_title}{page}, effective "
            f"{c.effective_date}, v{c.version}{old}"
        )
    typer.echo(f"  trace: retrieval {trace['retrieval_ms']} ms, total {trace['total_ms']} ms")


@app.command()
def bench(
    suite: Annotated[str, typer.Option(help="offline or online")] = "offline",
    seed: Annotated[int, typer.Option(help="Seed for sampling and replay")] = 42,
    embedders: Annotated[
        str, typer.Option(help="Comma separated; the last one is the main embedder")
    ] = "",
    cross_encoder: Annotated[bool, typer.Option(help="Include the cross-encoder")] = True,
    provider: Annotated[str, typer.Option(help="Online: gemini, anthropic, openai")] = "gemini",
    model: Annotated[str | None, typer.Option(help="Online: model name")] = None,
    split: Annotated[str, typer.Option(help="Online: dev, test or all")] = "test",
    limit: Annotated[int | None, typer.Option(help="Online: sample size")] = None,
    delay: Annotated[float, typer.Option(help="Online: seconds between questions")] = 4.0,
    threshold: Annotated[float | None, typer.Option(help="Online: abstain threshold")] = None,
    claim_check: Annotated[str, typer.Option(help="Online: off, rules or full")] = "full",
    no_rewrite: Annotated[bool, typer.Option("--no-rewrite", help="Online: rewrite off")] = False,
    tag: Annotated[str, typer.Option(help="Suffix for the evidence file name")] = "",
) -> None:
    """Run ProBench. The offline suite needs no API key."""
    _utf8()
    import os

    from asktherules.bench import runner

    settings = get_settings()
    db = settings.data_dir / "bench.db"
    if suite == "offline":
        names = [e for e in embedders.split(",") if e] or (
            ["hashing", "onnx:minilm-l12", "onnx:e5-small"]
            if settings.embedder.startswith("onnx")
            else ["hashing"]
        )
        typer.echo(f"building the bench store with {', '.join(names)} ...")
        store = runner.build_bench_store(db, settings.corpus_manifest, names)
        use_ce = cross_encoder and settings.embedder.startswith("onnx")
        result = runner.run_offline(store, seed, names, use_ce)
        suffix = f"-{tag}" if tag else ""
        path = runner.save_result(f"probench-offline{suffix}.json", result)
        h = result["headline"]
        typer.echo(
            f"test split: correct {h['answer']['correct_rate']}, "
            f"abstain ok {h['abstention']['correct_abstain_rate']}, "
            f"wrong abstain {h['abstention']['wrong_abstain_rate']}, "
            f"recall@5 {h['retrieval']['recall@5']}"
        )
        typer.echo(f"saved {path}")
        return
    if suite != "online":
        raise typer.BadParameter("suite must be offline or online")
    from asktherules.providers.llm import GeminiLLM, make_llm

    llm = make_llm(provider, model, timeout=60)
    if llm is None:
        typer.echo("no API key for that provider")
        raise typer.Exit(2)
    if isinstance(llm, GeminiLLM):
        # Free-tier per-minute limits: wait and retry instead of falling back.
        llm.retries, llm.max_wait_s = 3, 45.0
    from asktherules.retrieval.store import SQLiteStore

    if not db.exists():
        typer.echo("run the offline suite first to build data/bench.db")
        raise typer.Exit(2)
    store = SQLiteStore(db)

    th = threshold if threshold is not None else float(os.environ.get("ATR_ABSTAIN", 0.3))
    result = asyncio.run(
        runner.run_online(
            store, llm, settings.embedder, th, split, limit, delay, claim_check, not no_rewrite
        )
    )
    safe_model = "".join(ch if ch.isalnum() else "-" for ch in llm.model).strip("-")
    suffix = f"-{tag}" if tag else ""
    path = runner.save_result(f"probench-online-{llm.provider}-{safe_model}{suffix}.json", result)
    typer.echo(f"saved {path}")


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Bind address")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port")] = 8766,
    forwarded_allow_ips: Annotated[
        str,
        typer.Option(
            help="Proxies whose X-Forwarded-For is trusted, so rate limits see the real "
            "client address. Set it to the proxy's address when AskTheRules runs behind one.",
            envvar="ATR_FORWARDED_ALLOW_IPS",
        ),
    ] = "127.0.0.1",
) -> None:
    """Run the API and the web app. Ctrl+C stops it cleanly."""
    _utf8()
    import uvicorn

    from asktherules.api.app import create_app

    if host not in ("127.0.0.1", "localhost") and not get_settings().admin_password:
        typer.echo("Refusing to bind beyond localhost without ATR_ADMIN_PASSWORD set.")
        raise typer.Exit(2)
    typer.echo(f"AskTheRules on http://{host}:{port}  (Ctrl+C to stop)")
    uvicorn.run(
        create_app(),
        host=host,
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=10,
        proxy_headers=True,
        forwarded_allow_ips=forwarded_allow_ips,
    )


@app.command()
def worker() -> None:
    """Run the ingestion worker against the Redis queue (needs ATR_REDIS_URL)."""
    _utf8()
    import redis

    from asktherules.ops.queue import RedisQueue, Worker
    from asktherules.ops.tracing import setup_logging
    from asktherules.providers.embed import get_embedder
    from asktherules.service import open_store

    settings = get_settings()
    if not settings.redis_url:
        typer.echo("ATR_REDIS_URL is not set. Without Redis the API runs its own worker.")
        raise typer.Exit(2)
    setup_logging()
    w = Worker(
        open_store(settings),
        get_embedder(settings.embedder),
        RedisQueue(redis.Redis.from_url(settings.redis_url, decode_responses=True)),
    )
    # Queued jobs wait in Redis and will run; a job this worker was running when it
    # stopped is gone. With more than one worker this would also fail their running jobs.
    w.recover(("running",))
    typer.echo("worker running, Ctrl+C to stop")
    try:
        w.run_forever()
    except KeyboardInterrupt:
        typer.echo("worker stopped")


@app.command()
def fetch(
    manifest: Annotated[Path, typer.Argument(help="Manifest with URL entries")] = ROOT
    / "corpus"
    / "bracu"
    / "manifest.json",
    delay: Annotated[float, typer.Option(help="Seconds between requests")] = 3.0,
) -> None:
    """Fetch the documents of a URL manifest into data/fetched (respects robots.txt)."""
    _utf8()
    from asktherules.ingest.fetch import fetch_manifest

    settings = get_settings()
    out = settings.data_dir / "fetched"
    for o in fetch_manifest(manifest, out, delay_s=delay):
        typer.echo(f"{o.status:15} {o.id:28} {o.bytes:9} bytes  {o.detail}")


if __name__ == "__main__":
    app()


@app.command()
def review(
    port: Annotated[int, typer.Option(help="Port on 127.0.0.1")] = 8770,
    open_browser: Annotated[
        bool, typer.Option("--open/--no-open", help="Open a browser tab")
    ] = True,
) -> None:
    """Hand-check bench/review_sample.csv in the browser: Y or N per question, saved at once."""
    _utf8()
    import webbrowser

    from asktherules.bench.review import serve as review_serve
    from asktherules.service import ensure_corpus, open_store

    settings = get_settings()
    store = open_store(settings)
    ensure_corpus(store, settings)
    server = review_serve(ROOT / "bench" / "review_sample.csv", store, port)
    url = f"http://127.0.0.1:{port}/"
    typer.echo(f"Review page on {url}  (marks save to bench/review_sample.csv; Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()
