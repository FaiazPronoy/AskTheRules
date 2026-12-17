from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from asktherules.providers.llm import GeminiLLM, LLMError, RateLimited, _error_summary, _raise_for


def body(quota: str, delay: str | None = "12s") -> bytes:
    details: list[dict[str, object]] = [
        {
            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
            "violations": [{"quotaId": quota}],
        },
    ]
    if delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    return json.dumps(
        {"error": {"code": 429, "message": "You exceeded your current quota", "details": details}}
    ).encode()


def test_error_summary_keeps_quota_and_delay() -> None:
    msg, delay, daily = _error_summary(429, body("GenerateRequestsPerMinutePerProjectPerModel"))
    assert "quota=GenerateRequestsPerMinute" in msg and delay == 12.0 and not daily
    _, _, daily = _error_summary(429, body("GenerateRequestsPerDayPerProjectPerModel", None))
    assert daily


def test_raise_for_classifies_rate_limits() -> None:
    req = httpx.Request("POST", "https://example.invalid")
    with pytest.raises(RateLimited) as minute:
        _raise_for(httpx.Response(429, request=req), body("RequestsPerMinute"))
    assert minute.value.retry_after == 12.0
    with pytest.raises(RateLimited) as day:
        _raise_for(httpx.Response(429, request=req), body("RequestsPerDay"))
    assert day.value.retry_after is None
    with pytest.raises(LLMError) as other:
        _raise_for(httpx.Response(400, request=req), b'{"error": {"message": "bad"}}')
    assert not isinstance(other.value, RateLimited)


def test_retry_policy() -> None:
    llm = GeminiLLM(api_key="unused", retries=1, max_wait_s=0.5)

    async def run() -> list[bool]:
        return [
            await llm._wait(0, RateLimited("m", 0.0)),
            await llm._wait(1, RateLimited("m", 0.0)),
            await llm._wait(0, RateLimited("m", None)),
            await llm._wait(0, RateLimited("m", 5.0)),
        ]

    assert asyncio.run(run()) == [True, False, False, False]


def test_flash_models_get_no_thinking_budget_and_pro_gets_room() -> None:
    flash = GeminiLLM(model="gemini-3.5-flash", api_key="unused")._body("s", "u", 400)
    assert flash["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}
    assert flash["generationConfig"]["maxOutputTokens"] == 400
    pro = GeminiLLM(model="gemini-pro-latest", api_key="unused")._body("s", "u", 400)
    assert "thinkingConfig" not in pro["generationConfig"]
    assert pro["generationConfig"]["maxOutputTokens"] > 400


def test_lite_models_get_no_thinking_config() -> None:
    # Measured 17 Dec 2026: Flash Lite does not think by default and answers HTTP 400
    # "invalid argument" when sent thinkingBudget 0, so it must get no thinkingConfig.
    for model in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
        body = GeminiLLM(model=model, api_key="unused")._body("s", "u", 400)
        assert "thinkingConfig" not in body["generationConfig"]
        assert body["generationConfig"]["maxOutputTokens"] == 400
