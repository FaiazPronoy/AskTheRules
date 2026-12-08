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
def serve(
    host: Annotated[str, typer.Option(help="Bind address")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port")] = 8765,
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
        create_app(), host=host, port=port, log_level="warning", timeout_graceful_shutdown=10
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
