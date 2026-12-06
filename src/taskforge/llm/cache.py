"""sha256-keyed response cache that powers replay mode (§6, §23.4)."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from taskforge.util import read_json, sha256, write_json


class CacheMiss(Exception):
    """Replay mode found no cached response (never a silent fallback)."""


class Cache:
    def __init__(self, root: Path):
        self.root = Path(root)

    @staticmethod
    def key(model: str, base_url: str, messages: list[dict], params: dict) -> str:
        # API keys and headers are never part of the key or the record.
        host = urlparse(base_url).netloc
        return sha256({"model": model, "host": host, "messages": messages, "params": params})

    def path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def get(self, key: str) -> str | None:
        rec = read_json(self.path(key))
        return None if rec is None else rec["response"]

    def put(self, key: str, model: str, base_url: str, messages: list[dict], params: dict,
            response: str) -> None:
        # write_json runs guard_secrets, so a leaked key aborts the write.
        write_json(self.path(key), {
            "model": model, "host": urlparse(base_url).netloc, "params": params,
            "messages": messages, "response": response,
        })

    def __len__(self) -> int:
        return len(list(self.root.glob("*.json"))) if self.root.exists() else 0

