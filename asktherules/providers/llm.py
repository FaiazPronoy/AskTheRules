"""LLM adapters over plain HTTP (no vendor SDKs): Gemini, Anthropic, OpenAI-compatible, mock.

Every adapter streams text and reports token usage, so cost and time to first token can be
measured the same way for each provider.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx


@dataclass(slots=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True, slots=True)
class Price:
    """USD per one million tokens. Values are list prices checked on 8 Dec 2026 where
    known; override with ATR_PRICE_IN and ATR_PRICE_OUT."""

    input: float
    output: float
    note: str = ""


PRICES: dict[str, Price] = {
    "gemini": Price(0.10, 0.40, "Flash-Lite class list price estimate; free tier costs 0"),
    "anthropic": Price(1.00, 5.00, "Haiku class list price estimate"),
    "openai": Price(0.15, 0.60, "small model class list price estimate"),
    "mock": Price(0.0, 0.0, "mock"),
}


def price_for(provider: str) -> Price:
    base = PRICES.get(provider, Price(0.0, 0.0, "unknown"))
    try:
        return Price(
            float(os.environ.get("ATR_PRICE_IN", base.input)),
            float(os.environ.get("ATR_PRICE_OUT", base.output)),
            base.note,
        )
    except ValueError:
        return base


def cost_usd(provider: str, usage: Usage) -> float:
    p = price_for(provider)
    return (usage.input_tokens * p.input + usage.output_tokens * p.output) / 1_000_000


class LLM(Protocol):
    provider: str
    model: str

    def stream(
        self, system: str, user: str, usage: Usage, max_tokens: int = 400
    ) -> AsyncIterator[str]: ...

    async def complete_json(
        self, system: str, user: str, schema: dict[str, Any], usage: Usage
    ) -> Any: ...


async def _sse_lines(resp: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    async for line in resp.aiter_lines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            yield json.loads(data)
        except json.JSONDecodeError:
            continue


class LLMError(RuntimeError):
    pass


class RateLimited(LLMError):
    """A 429 or 503. `retry_after` is None when waiting will not help (a daily quota)."""

    def __init__(self, message: str, retry_after: float | None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _error_summary(status: int, body: bytes) -> tuple[str, float | None, bool]:
    """Short message, suggested retry delay and whether a per-day quota was hit."""
    text = body.decode("utf-8", "replace")
    try:
        err = json.loads(text).get("error", {})
    except (json.JSONDecodeError, AttributeError):
        return f"HTTP {status}: {text[:300]}", None, False
    msg = str(err.get("message", ""))[:200]
    quotas: list[str] = []
    delay: float | None = None
    for d in err.get("details", []) or []:
        for v in d.get("violations", []) or []:
            if v.get("quotaId"):
                quotas.append(str(v["quotaId"]))
        if d.get("retryDelay"):
            try:
                delay = float(str(d["retryDelay"]).rstrip("s"))
            except ValueError:
                delay = None
    daily = any("PerDay" in q for q in quotas)
    extra = f" quota={','.join(quotas)}" if quotas else ""
    extra += f" retry={delay:.0f}s" if delay is not None else ""
    return f"HTTP {status}: {msg}{extra}", delay, daily


def _raise_for(resp: httpx.Response, body: bytes) -> None:
    if resp.status_code >= 400:
        # Never echo request headers (they hold the key); the body is the provider's error.
        message, delay, daily = _error_summary(resp.status_code, body)
        if resp.status_code in (429, 503):
            retry = None if daily else (delay if delay is not None else 5.0)
            raise RateLimited(message, retry)
        raise LLMError(message)


@dataclass
class GeminiLLM:
    model: str = "gemini-flash-lite-latest"
    api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""), repr=False)
    timeout: float = 30.0
    provider: str = "gemini"
    base: str = "https://generativelanguage.googleapis.com/v1beta"
    # Retries on 429 or 503 before the first token. Off for live requests (the answer
    # falls back instead); the benchmark turns it on. Daily quotas are never retried.
    retries: int = 0
    max_wait_s: float = 60.0

    async def _wait(self, attempt: int, err: RateLimited) -> bool:
        if attempt >= self.retries or err.retry_after is None or err.retry_after > self.max_wait_s:
            return False
        await asyncio.sleep(err.retry_after + 1)
        return True

    def _body(
        self, system: str, user: str, max_tokens: int, extra: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        cfg: dict[str, Any] = {"temperature": 0, "maxOutputTokens": max_tokens}
        # Thinking tokens count against maxOutputTokens. With a 400-token cap a thinking
        # model can spend it all and return an empty answer, so Flash models get no
        # thinking budget. Pro models cannot turn thinking off; they get room for it.
        # Flash Lite does not think by default and rejects thinkingBudget 0 with
        # HTTP 400 (measured 17 Dec 2026), so it gets no thinkingConfig at all.
        if "pro" in self.model:
            cfg["maxOutputTokens"] = max_tokens + 2048
        elif "lite" not in self.model:
            cfg["thinkingConfig"] = {"thinkingBudget": 0}
        if extra:
            cfg.update(extra)
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": cfg,
        }

    async def stream(
        self, system: str, user: str, usage: Usage, max_tokens: int = 400
    ) -> AsyncIterator[str]:
        attempt = 0
        while True:
            try:
                async for piece in self._stream_once(system, user, usage, max_tokens):
                    yield piece
                return
            except RateLimited as err:
                if not await self._wait(attempt, err):
                    raise
                attempt += 1

    async def _stream_once(
        self, system: str, user: str, usage: Usage, max_tokens: int
    ) -> AsyncIterator[str]:
        url = f"{self.base}/models/{self.model}:streamGenerateContent?alt=sse"
        headers = {"x-goog-api-key": self.api_key}
        async with (
            httpx.AsyncClient(timeout=self.timeout) as client,
            client.stream(
                "POST", url, headers=headers, json=self._body(system, user, max_tokens)
            ) as r,
        ):
            if r.status_code >= 400:
                _raise_for(r, await r.aread())
            async for ev in _sse_lines(r):
                meta = ev.get("usageMetadata") or {}
                usage.input_tokens = int(meta.get("promptTokenCount", usage.input_tokens))
                usage.output_tokens = int(meta.get("candidatesTokenCount", 0)) + int(
                    meta.get("thoughtsTokenCount", 0)
                )
                for cand in ev.get("candidates", [])[:1]:
                    for part in (cand.get("content") or {}).get("parts", []):
                        if part.get("text") and not part.get("thought"):
                            yield part["text"]

    async def complete_json(
        self, system: str, user: str, schema: dict[str, Any], usage: Usage
    ) -> Any:
        url = f"{self.base}/models/{self.model}:generateContent"
        body = self._body(
            system, user, 800, {"responseMimeType": "application/json", "responseSchema": schema}
        )
        attempt = 0
        while True:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(url, headers={"x-goog-api-key": self.api_key}, json=body)
            try:
                _raise_for(r, r.content)
                break
            except RateLimited as err:
                if not await self._wait(attempt, err):
                    raise
                attempt += 1
        data = r.json()
        meta = data.get("usageMetadata") or {}
        usage.input_tokens += int(meta.get("promptTokenCount", 0))
        usage.output_tokens += int(meta.get("candidatesTokenCount", 0)) + int(
            meta.get("thoughtsTokenCount", 0)
        )
        parts = data["candidates"][0]["content"]["parts"]
        return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))


@dataclass
class AnthropicLLM:
    model: str = "claude-haiku-5-5"
    api_key: str = field(
        default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""), repr=False
    )
    timeout: float = 30.0
    provider: str = "anthropic"
    base: str = "https://api.anthropic.com/v1"

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

    async def stream(
        self, system: str, user: str, usage: Usage, max_tokens: int = 400
    ) -> AsyncIterator[str]:
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "system": system,
            "stream": True,
            "messages": [{"role": "user", "content": user}],
        }
        async with (
            httpx.AsyncClient(timeout=self.timeout) as client,
            client.stream("POST", f"{self.base}/messages", headers=self._headers(), json=body) as r,
        ):
            if r.status_code >= 400:
                _raise_for(r, await r.aread())
            async for ev in _sse_lines(r):
                kind = ev.get("type")
                if kind == "message_start":
                    u = ev.get("message", {}).get("usage", {})
                    usage.input_tokens = int(u.get("input_tokens", 0))
                elif kind == "message_delta":
                    usage.output_tokens = int(ev.get("usage", {}).get("output_tokens", 0))
                elif kind == "content_block_delta":
                    text = ev.get("delta", {}).get("text")
                    if text:
                        yield text

    async def complete_json(
        self, system: str, user: str, schema: dict[str, Any], usage: Usage
    ) -> Any:
        body = {
            "model": self.model,
            "max_tokens": 800,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "tools": [
                {"name": "report", "description": "Report the result.", "input_schema": schema}
            ],
            "tool_choice": {"type": "tool", "name": "report"},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(f"{self.base}/messages", headers=self._headers(), json=body)
        _raise_for(r, r.content)
        data = r.json()
        u = data.get("usage", {})
        usage.input_tokens += int(u.get("input_tokens", 0))
        usage.output_tokens += int(u.get("output_tokens", 0))
        for block in data.get("content", []):
            if block.get("type") == "tool_use":
                return block["input"]
        raise LLMError("no structured output in the response")


@dataclass
class OpenAICompatLLM:
    model: str = "gpt-4o-mini"
    api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""), repr=False)
    base: str = field(
        default_factory=lambda: os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    timeout: float = 30.0
    provider: str = "openai"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    async def stream(
        self, system: str, user: str, usage: Usage, max_tokens: int = 400
    ) -> AsyncIterator[str]:
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        async with (
            httpx.AsyncClient(timeout=self.timeout) as client,
            client.stream(
                "POST", f"{self.base}/chat/completions", headers=self._headers(), json=body
            ) as r,
        ):
            if r.status_code >= 400:
                _raise_for(r, await r.aread())
            async for ev in _sse_lines(r):
                if ev.get("usage"):
                    usage.input_tokens = int(ev["usage"].get("prompt_tokens", 0))
                    usage.output_tokens = int(ev["usage"].get("completion_tokens", 0))
                for choice in ev.get("choices", [])[:1]:
                    text = (choice.get("delta") or {}).get("content")
                    if text:
                        yield text

    async def complete_json(
        self, system: str, user: str, schema: dict[str, Any], usage: Usage
    ) -> Any:
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "report", "schema": schema},
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base}/chat/completions", headers=self._headers(), json=body
            )
        _raise_for(r, r.content)
        data = r.json()
        u = data.get("usage", {})
        usage.input_tokens += int(u.get("prompt_tokens", 0))
        usage.output_tokens += int(u.get("completion_tokens", 0))
        return json.loads(data["choices"][0]["message"]["content"])


Script = Callable[[str, str], str]


@dataclass
class MockLLM:
    """Deterministic model for tests. `script(system, user)` returns the full output."""

    script: Script
    judge: Callable[[str, str], Any] | None = None
    model: str = "mock-1"
    provider: str = "mock"
    chunk_size: int = 7
    fail: Exception | None = None

    async def stream(
        self, system: str, user: str, usage: Usage, max_tokens: int = 400
    ) -> AsyncIterator[str]:
        if self.fail is not None:
            raise self.fail
        text = self.script(system, user)
        usage.input_tokens = len(system + user) // 4
        usage.output_tokens = len(text) // 4
        for i in range(0, len(text), self.chunk_size):
            yield text[i : i + self.chunk_size]

    async def complete_json(
        self, system: str, user: str, schema: dict[str, Any], usage: Usage
    ) -> Any:
        if self.judge is None:
            raise LLMError("mock has no judge")
        return self.judge(system, user)


def make_llm(name: str, model: str | None = None, timeout: float = 30.0) -> LLM | None:
    """Build an adapter. 'auto' picks the first provider with a key; 'none' disables."""
    name = name.lower()
    if name == "none":
        return None
    if name == "auto":
        for candidate, key in (
            ("gemini", "GEMINI_API_KEY"),
            ("anthropic", "ANTHROPIC_API_KEY"),
            ("openai", "OPENAI_API_KEY"),
        ):
            if os.environ.get(key):
                return make_llm(candidate, model, timeout)
        return None
    if name == "gemini":
        return GeminiLLM(
            model=model or os.environ.get("ATR_GEMINI_MODEL", "gemini-flash-lite-latest"),
            timeout=timeout,
        )
    if name == "anthropic":
        return AnthropicLLM(model=model or "claude-haiku-5-5", timeout=timeout)
    if name in ("openai", "openai-compatible"):
        return OpenAICompatLLM(
            model=model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), timeout=timeout
        )
    raise ValueError(f"unknown LLM provider {name!r}")
