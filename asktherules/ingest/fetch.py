"""Polite fetcher for manifests of public documents.

- Reads robots.txt for every host and skips disallowed URLs.
- One request at a time, with a delay between requests.
- A user agent that names the tool, not a person.
- Files go to a gitignored folder. The manifest records date fetched and SHA-256 only.

Only the CLI and the admin API call this. Nothing a user asks can reach it.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import time
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

USER_AGENT = "AskTheRulesDocFetcher/0.1 (document QA research tool; polite, one request at a time)"
MAX_BYTES = 20 * 1024 * 1024


@dataclass(slots=True)
class FetchOutcome:
    id: str
    url: str
    status: str  # fetched, skipped-robots, error
    sha256: str | None = None
    bytes: int = 0
    detail: str = ""


def _robots(
    client: httpx.Client, url: str, cache: dict[str, urllib.robotparser.RobotFileParser]
) -> urllib.robotparser.RobotFileParser:
    parts = urlparse(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in cache:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = client.get(f"{base}/robots.txt")
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except httpx.HTTPError:
            rp.parse([])
        cache[base] = rp
    return cache[base]


def fetch_manifest(
    manifest_path: Path, out_dir: Path, delay_s: float = 3.0, update_manifest: bool = True
) -> list[FetchOutcome]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    outcomes: list[FetchOutcome] = []
    robots: dict[str, urllib.robotparser.RobotFileParser] = {}
    with httpx.Client(
        headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=30
    ) as client:
        for i, entry in enumerate(manifest["documents"]):
            url = entry.get("url")
            if not url:
                continue
            if urlparse(url).scheme != "https":
                outcomes.append(FetchOutcome(entry["id"], url, "error", detail="https only"))
                continue
            if i:
                time.sleep(delay_s)
            rp = _robots(client, url, robots)
            if not rp.can_fetch(USER_AGENT, url):
                outcomes.append(FetchOutcome(entry["id"], url, "skipped-robots"))
                continue
            try:
                r = client.get(url)
                r.raise_for_status()
                data = r.content
                if len(data) > MAX_BYTES:
                    raise ValueError("larger than 20 MB")
            except (httpx.HTTPError, ValueError) as exc:
                outcomes.append(FetchOutcome(entry["id"], url, "error", detail=str(exc)[:200]))
                continue
            ext = ".pdf" if data[:5] == b"%PDF-" else ".html"
            (out_dir / f"{entry['id']}{ext}").write_bytes(data)
            sha = hashlib.sha256(data).hexdigest()
            entry["sha256"] = sha
            entry["date_fetched"] = dt.date.today().isoformat()
            outcomes.append(FetchOutcome(entry["id"], url, "fetched", sha, len(data)))
    if update_manifest:
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return outcomes
