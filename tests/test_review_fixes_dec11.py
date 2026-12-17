"""Regression tests for the 11 Dec 2026 code review fixes."""

from __future__ import annotations

from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient

from asktherules.api.app import _sniff, create_app
from asktherules.ingest.parse import parse_document
from asktherules.ops.limits import SpendCap
from tests.test_api import PASSWORD, events, login, settings

# spend cap: a reservation released after UTC midnight -----------------------------


@pytest.mark.parametrize("redis", [False, True])
def test_release_after_midnight_returns_to_the_reserving_day(
    redis: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    cap = SpendCap(0.05, fakeredis.FakeRedis(decode_responses=True) if redis else None)
    day = ["2026-12-11"]
    monkeypatch.setattr(SpendCap, "_day", staticmethod(lambda: day[0]))
    assert cap.reserve(0.01)
    day[0] = "2026-12-12"
    cap.release(0.01)
    cap.record(0.002)
    # The new day holds only the real cost, never a negative total that raises its cap.
    assert abs(cap.spent() - 0.002) < 1e-9
    day[0] = "2026-12-11"
    assert abs(cap.spent()) < 1e-9


# upload type sniffing ----------------------------------------------------------------


def test_html_with_a_bom_or_other_leading_tags_is_html() -> None:
    bom = b"\xef\xbb\xbf<!DOCTYPE html><html><body><h1>Fees</h1><p>Lockers cost 200 BDT.</p>"
    assert _sniff(bom) == ".html"
    assert _sniff(b"<meta charset='utf-8'><h2>Rule</h2><p>x</p>") == ".html"
    assert _sniff(b"<!-- saved page -->\n<div><p>x</p></div>") == ".html"
    assert _sniff(b"Lockers cost 200 BDT.\n< 5 per student") == ".txt"
    _, blocks = parse_document(bom, "a.html")
    assert blocks[-1].text == "Lockers cost 200 BDT."
    _, blocks = parse_document(b"\xef\xbb\xbfLockers cost 200 BDT.", "a.txt")
    assert not blocks[0].text.startswith("﻿")


# admin sessions ---------------------------------------------------------------------


def test_sign_out_ends_copied_sessions(tmp_path: Path, demo_db: Path) -> None:
    app = create_app(settings(tmp_path, demo_db), llm=None, start_worker=False)
    with TestClient(app) as c:
        login(c)
        copied = c.cookies.get("asktherules_admin")
        assert copied and c.get("/api/admin/jobs").status_code == 200
        assert c.post("/api/admin/logout").status_code == 200
        c.cookies.set("asktherules_admin", copied, path="/api")
        assert c.get("/api/admin/jobs").status_code == 401
        # A fresh sign-in, as a browser would make it. Without httpx2 the test client keeps
        # the hand-set copy beside the new cookie (different domain), so drop it first.
        c.cookies.clear()
        assert c.post("/api/admin/login", json={"password": PASSWORD}).status_code == 200
        assert c.get("/api/admin/jobs").status_code == 200


# answer cache and rate limits --------------------------------------------------------


def test_cached_answers_do_not_survive_an_abstain_threshold_change(
    tmp_path: Path, demo_db: Path
) -> None:
    r = fakeredis.FakeRedis(decode_responses=True)
    q = {"question": "What is the minimum attendance required?"}
    for threshold, state in ((0.3, "searching"), (0.3, "cached"), (0.45, "searching")):
        app = create_app(
            settings(tmp_path, demo_db, abstain_threshold=threshold),
            llm=None,
            redis_client=r,
            start_worker=False,
        )
        with TestClient(app) as c:
            assert events(c.post("/api/ask", json=q))[0]["state"] == state


def test_clients_without_the_cookie_are_still_counted_per_user(
    tmp_path: Path, demo_db: Path
) -> None:
    app = create_app(
        settings(tmp_path, demo_db, rate_per_minute_user=2), llm=None, start_worker=False
    )
    with TestClient(app) as c:
        codes = []
        for i in range(3):
            c.cookies.clear()
            codes.append(c.post("/api/ask", json={"question": f"attendance {i}"}).status_code)
    assert codes == [200, 200, 429]


def test_sign_in_in_the_same_clock_tick_as_sign_out_works(monkeypatch: pytest.MonkeyPatch) -> None:
    # Windows' clock moves in steps of a few ms; a sign-in right after a sign-out used to get
    # a token with iat equal to the revocation time, which was refused.
    from asktherules.api import auth as auth_mod

    monkeypatch.setattr(auth_mod.time, "time", lambda: 1_800_000_000.0)
    a = auth_mod.Auth("pw", "secret")
    old = a.issue()
    a.revoke_all()
    assert not a.verify(old)
    assert a.verify(a.issue())
