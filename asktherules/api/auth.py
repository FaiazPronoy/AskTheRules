"""Admin login: one password, a signed session cookie, no server-side session store."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

COOKIE = "asktherules_admin"
SESSION_SECONDS = 8 * 3600


class Auth:
    def __init__(self, password: str, secret: str) -> None:
        self._password = password
        self._secret = (secret or secrets.token_hex(32)).encode()
        # Each sign-out starts a new generation; tokens of older generations are refused.
        # A counter, not a time: the clock can stay on one value across a sign-out and the
        # sign-in after it. Kept in memory: after a restart with a fixed ATR_SESSION_SECRET,
        # tokens of generation 0 work again until they expire.
        self._generation = 0

    def revoke_all(self) -> None:
        self._generation += 1

    def check_password(self, attempt: str) -> bool:
        return hmac.compare_digest(
            hashlib.sha256(attempt.encode()).digest(),
            hashlib.sha256(self._password.encode()).digest(),
        )

    def issue(self) -> str:
        payload = base64.urlsafe_b64encode(
            json.dumps(
                {
                    "sub": "admin",
                    "iat": time.time(),
                    "gen": self._generation,
                    "exp": int(time.time()) + SESSION_SECONDS,
                }
            ).encode()
        ).decode()
        sig = hmac.new(self._secret, payload.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def verify(self, token: str | None) -> bool:
        if not token or "." not in token:
            return False
        payload, sig = token.rsplit(".", 1)
        good = hmac.new(self._secret, payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return False
        try:
            data = json.loads(base64.urlsafe_b64decode(payload.encode()))
        except (ValueError, json.JSONDecodeError):
            return False
        return bool(
            data.get("sub") == "admin"
            and int(data.get("exp", 0)) > time.time()
            and data.get("gen", 0) == self._generation
        )
