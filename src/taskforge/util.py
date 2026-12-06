"""Small shared helpers: atomic writes, hashing, secret guard, JSON-lines logging, shell."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class SecretLeak(Exception):
    pass


def secret_values() -> list[str]:
    return [v for k, v in os.environ.items() if k.endswith("_API_KEY") and len(v) >= 8]


def guard_secrets(text: str) -> str:
    """Abort before any API key value reaches disk (§23.4)."""
    for v in secret_values():
        if v in text:
            raise SecretLeak("refusing to write text that contains an API key value")
    return text


def atomic_write(path: str | Path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    guard_secrets(text)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)
    return path


def write_json(path: str | Path, data: Any) -> Path:
    return atomic_write(path, json.dumps(data, indent=2, sort_keys=True, default=str) + "\n")


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def sha256(obj: Any) -> str:
    data = obj if isinstance(obj, (bytes, str)) else json.dumps(obj, sort_keys=True, default=str)
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def slugify(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len].rstrip("-") or "task"


def sh(cmd: list[str], cwd: str | Path | None = None, timeout: float | None = None,
       check: bool = False, input: str | None = None) -> subprocess.CompletedProcess:
    # Explicit absolute cwd: on WSL /mnt/c, Docker/Windows writes can invalidate an inherited cwd.
    p = subprocess.run(cmd, cwd=cwd or PROJECT_ROOT, capture_output=True, text=True, timeout=timeout,
                       input=input, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed ({p.returncode}): {p.stderr[-2000:]}")
    return p


class Logger:
    """JSON-lines pipeline.log + one console line per event (§29)."""

    def __init__(self, path: Path | None, level: str = "INFO"):
        self.path = path
        self.debug_enabled = level == "DEBUG"
        self._lock = threading.Lock()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event: str, stage: str = "", candidate: str = "", level: str = "INFO",
            console: str | None = None, **details: Any) -> None:
        if level == "DEBUG" and not self.debug_enabled:
            return
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "level": level, "stage": stage,
               "candidate": candidate, "event": event, "details": details}
        if console:
            rec["msg"] = console  # the agent board shows the same line the terminal prints
        line = guard_secrets(json.dumps(rec, default=str))
        with self._lock:
            if self.path:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            if console is not None:
                print(console, file=sys.stderr, flush=True)

    def info(self, msg: str, **kw: Any) -> None:
        self.log("message", console=msg, **kw)


NULL_LOGGER = Logger(None)
