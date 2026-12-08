"""Settings from environment variables and an optional .env file. Keys are never logged."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Read KEY=VALUE lines into os.environ without overriding existing values."""
    path = path or ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _onnx_available() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import tokenizers  # noqa: F401
    except ImportError:
        return False
    return True


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(slots=True)
class Settings:
    data_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("ATR_DATA_DIR", ROOT / "data"))
    )
    db_path: Path | None = None
    corpus_manifest: Path = field(
        default_factory=lambda: Path(
            os.environ.get("ATR_CORPUS", ROOT / "corpus" / "demo" / "manifest.json")
        )
    )
    embedder: str = ""
    rerank: str = field(default_factory=lambda: os.environ.get("ATR_RERANK", "lexical"))
    llm: str = field(default_factory=lambda: os.environ.get("ATR_LLM", "auto"))
    llm_model: str | None = field(default_factory=lambda: os.environ.get("ATR_LLM_MODEL"))
    abstain_threshold: float = field(default_factory=lambda: _float("ATR_ABSTAIN", 0.3))
    redis_url: str | None = field(default_factory=lambda: os.environ.get("ATR_REDIS_URL"))
    admin_password: str | None = field(
        default_factory=lambda: os.environ.get("ATR_ADMIN_PASSWORD")
    )
    session_secret: str = field(default_factory=lambda: os.environ.get("ATR_SESSION_SECRET", ""))
    daily_spend_usd: float = field(default_factory=lambda: _float("ATR_DAILY_SPEND_USD", 1.0))
    rate_per_minute_ip: int = field(default_factory=lambda: _int("ATR_RATE_IP", 30))
    rate_per_minute_user: int = field(default_factory=lambda: _int("ATR_RATE_USER", 20))
    llm_timeout_s: float = field(default_factory=lambda: _float("ATR_LLM_TIMEOUT", 20.0))
    max_upload_mb: int = field(default_factory=lambda: _int("ATR_MAX_UPLOAD_MB", 10))
    cache_ttl_s: int = field(default_factory=lambda: _int("ATR_CACHE_TTL", 3600))

    def __post_init__(self) -> None:
        if self.db_path is None:
            self.db_path = Path(os.environ.get("ATR_DB", self.data_dir / "asktherules.db"))
        if not self.embedder:
            self.embedder = os.environ.get("ATR_EMBEDDER") or (
                "onnx:e5-small" if _onnx_available() else "hashing"
            )


def get_settings() -> Settings:
    load_dotenv()
    return Settings()
