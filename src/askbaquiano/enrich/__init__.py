"""Step 4: enrich chunks with Claude (per-chunk context + decision records).

Shared pieces:
- an Anthropic client configured once,
- an on-disk cache: every paid call is saved and never repeated,
- a cost counter built from `usage`.
"""
import hashlib
import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

import anthropic

from askbaquiano.config import settings

DATA_ENRICHED = Path("data/enriched")

# Server-side fallback: if a safety classifier refuses, the API retries on the model
# Anthropic recommends for that category, within the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# USD per million tokens (list prices, Dec 2026)
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
}


def make_client() -> anthropic.Anthropic:
    # The SDK retries 429/5xx with backoff; we raise the retries for long runs.
    # The key comes from .env (via config); without it, the SDK looks for `ant auth login`.
    return anthropic.Anthropic(api_key=settings.anthropic_api_key or None, max_retries=6)


def cache_key(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]


@dataclass
class Cost:
    """Sums tokens and dollars across all calls (thread-safe)."""
    model: str
    calls: int = 0
    tokens: dict = field(default_factory=lambda: {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0})
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, usage) -> dict:
        row = {
            "input": usage.input_tokens or 0,
            "output": usage.output_tokens or 0,
            "cache_write": usage.cache_creation_input_tokens or 0,
            "cache_read": usage.cache_read_input_tokens or 0,
        }
        with self._lock:
            self.calls += 1
            for k, v in row.items():
                self.tokens[k] += v
        return row

    @property
    def usd(self) -> float:
        price = PRICES[self.model]
        return sum(self.tokens[k] * price[k] for k in self.tokens) / 1_000_000

    def summary(self) -> str:
        t = self.tokens
        return (f"{self.model}: {self.calls} calls · in {t['input']:,} · cache_write {t['cache_write']:,} "
                f"· cache_read {t['cache_read']:,} · out {t['output']:,} · ${self.usd:.2f}")


class DiskCache:
    """Append-only JSONL: {key, value}. If a run is interrupted, it resumes for free."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.data: dict[str, dict] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                self.data[row["key"]] = row["value"]

    def get(self, key: str) -> dict | None:
        return self.data.get(key)

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self.data[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")
