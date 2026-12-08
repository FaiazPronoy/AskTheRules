"""List the Gemini models this key can call for text generation. Never prints the key."""

from __future__ import annotations

import os

import httpx

from asktherules.config import load_dotenv


def main() -> None:
    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise SystemExit("GEMINI_API_KEY is not set")
    r = httpx.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": key},
        params={"pageSize": 200},
        timeout=20,
    )
    r.raise_for_status()
    for m in r.json().get("models", []):
        if "generateContent" in m.get("supportedGenerationMethods", []):
            print(m["name"].removeprefix("models/"))


if __name__ == "__main__":
    main()
