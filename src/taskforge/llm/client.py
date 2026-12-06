"""One client for every OpenAI-compatible endpoint: schema checks, cache, throttle, fallback (§6)."""
from __future__ import annotations

import json
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from taskforge.config import PROMPTS_DIR, Config, ModelRole
from taskforge.llm.cache import Cache, CacheMiss
from taskforge.llm.throttle import Throttle
from taskforge.util import NULL_LOGGER, Logger

T = TypeVar("T", bound=BaseModel)

SYSTEM = ("You are a senior Python engineer working on the click library. "
          "Follow the instructions exactly and reply with a single JSON object only.")
MAX_SCHEMA_RETRIES = 2
BACKOFF = [5, 15, 30, 60, 120]
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
# Test output varies per run (object addresses, durations); masked so prompts, and so cache keys, replay.
VOLATILE = [(re.compile(r"\b0x[0-9a-f]{6,}\b"), "0x?"), (re.compile(r"\bin \d+\.\d+s\b"), "in ?s")]


def stable(text: str) -> str:
    for rx, rep in VOLATILE:
        text = rx.sub(rep, text)
    return text


class RateLimited(Exception):
    """Provider kept returning 429 after backoff and fallback (exit code 75)."""


class LLMError(Exception):
    pass


def render_prompt(name: str, variables: dict[str, str]) -> str:
    template = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    missing = set(PLACEHOLDER.findall(template)) - set(variables)
    if missing:
        raise LLMError(f"prompt {name} is missing variables: {sorted(missing)}")
    # Single pass so substituted source code containing {braces} is never re-expanded.
    return PLACEHOLDER.sub(lambda m: str(variables[m.group(1)]), template)


def prompt_hash(name: str) -> str:
    from taskforge.util import sha256
    return sha256((PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8"))


def extract_json(text: str, schema: type[T]) -> T:
    """Find the JSON object in a model reply (tolerates fences, prose and <think> blocks)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    decoder = json.JSONDecoder()
    found: list[dict] = []
    outer_err: json.JSONDecodeError | None = None
    i = text.find("{")
    while i != -1:
        try:
            obj, end = decoder.raw_decode(text, i)
            if isinstance(obj, dict):
                found.append(obj)
            i = text.find("{", end)
        except json.JSONDecodeError as e:
            outer_err = outer_err or e  # the first '{' is the object the model meant to send
            i = text.find("{", i + 1)
    err: Exception | None = None
    for obj in sorted(found, key=lambda o: -len(json.dumps(o))):
        try:
            return schema.model_validate(obj)
        except ValidationError as e:
            err = e
    if outer_err:
        p = outer_err.pos
        raise ValueError(f"the reply is not valid JSON ({outer_err.msg} at char {p}, near "
                         f"{text[max(0, p - 80):p + 40]!r}). Escape every quote, backslash and newline "
                         "inside strings and close every object.")
    raise err or ValueError("no JSON object found in the reply")


class LLM:
    def __init__(self, cfg: Config, mode: str, cache: Cache, rpm: int = 8, seed: int = 42,
                 logger: Logger = NULL_LOGGER):
        if mode not in ("live", "record", "replay"):
            raise ValueError(f"bad llm mode {mode}")
        self.cfg, self.mode, self.cache, self.seed, self.log = cfg, mode, cache, seed, logger
        self.throttle = Throttle(rpm)
        self.roles: dict[str, ModelRole] = {"gen": cfg.models.gen, "second": cfg.models.second}
        fb = cfg.models.fallback
        self.fallback = fb if fb is not None and fb.configured else None
        self.calls: Counter[str] = Counter()      # per candidate, every request incl. cache hits
        self.api_calls: Counter[str] = Counter()  # per candidate, real network calls
        self._clients: dict[tuple[str, str], object] = {}
        self._lock = threading.Lock()

    def model_name(self, role: str) -> str:
        return self.roles[role].model

    # ---- public -------------------------------------------------------------
    def ask(self, role: str, prompt: str, variables: dict[str, str], schema: type[T], *,
            judge: bool = False, candidate: str = "", stage: str = "") -> T:
        g = self.cfg.generation
        params = {"temperature": g.temperature_judge if judge else g.temperature_gen,
                  "max_tokens": g.max_tokens, "seed": self.seed}
        text = stable(render_prompt(prompt, {**variables,
                                             "schema": json.dumps(schema.model_json_schema())}))
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
        for attempt in range(MAX_SCHEMA_RETRIES + 1):
            reply = self._complete(role, messages, params, candidate, stage, attempt + 1)
            try:
                return extract_json(reply, schema)
            except (ValidationError, ValueError) as e:
                msg = str(e)[:3000]
                self.log.log("schema_invalid", stage, candidate, attempt=attempt + 1, error=msg[:300])
                messages = messages + [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": f"Your reply did not match the schema:\n{msg}\n"
                                                "Return ONLY the corrected JSON object."}]
        raise LLMError(f"{prompt}: no schema-valid reply after {MAX_SCHEMA_RETRIES + 1} attempts")

    # ---- internals ----------------------------------------------------------
    def _complete(self, role: str, messages: list[dict], params: dict, candidate: str,
                  stage: str, attempt: int) -> str:
        rc = self.roles[role]
        if not rc.model:
            raise LLMError(f"no model configured for role '{role}' (set {rc.model_env})")
        key = Cache.key(rc.model, rc.base_url, messages, params)
        with self._lock:
            self.calls[candidate] += 1
        if self.mode != "record":
            hit = self.cache.get(key)
            if hit is not None:
                self.log.log("llm_call", stage, candidate, model=rc.model, cache_hit=True,
                             attempt=attempt, prompt_chars=sum(len(m["content"]) for m in messages))
                return hit
        if self.mode == "replay":
            raise CacheMiss(f"replay cache miss for {stage or role} ({candidate or 'global'}): {key}")
        t0 = time.monotonic()
        self.log.log("llm_start", stage, candidate, model=rc.model, attempt=attempt)
        try:
            reply, used = self._call_with_backoff(rc, messages, params), rc
        except RateLimited:
            if not self.fallback:
                raise
            self.log.log("fallback", stage, candidate, model=self.fallback.model)
            reply, used = self._call_with_backoff(self.fallback, messages, params), self.fallback
        with self._lock:
            self.api_calls[candidate] += 1
        self.cache.put(key, used.model, used.base_url, messages, params, reply)
        self.log.log("llm_call", stage, candidate, model=used.model, cache_hit=False, attempt=attempt,
                     latency_ms=int((time.monotonic() - t0) * 1000),
                     prompt_chars=sum(len(m["content"]) for m in messages), response_chars=len(reply))
        return reply

    def _client(self, rc: ModelRole):
        from openai import OpenAI
        k = (rc.base_url, rc.key_env)
        with self._lock:
            if k not in self._clients:
                self._clients[k] = OpenAI(base_url=rc.base_url, api_key=rc.api_key or "none",
                                          max_retries=0, timeout=600)
            return self._clients[k]

    def _call_with_backoff(self, rc: ModelRole, messages: list[dict], params: dict) -> str:
        import openai
        kwargs = dict(model=rc.model, messages=messages, **params)
        if "googleapis.com" in rc.base_url:
            kwargs.pop("seed", None)  # Gemini's OpenAI endpoint rejects seed with a 400 (still part of the cache key)
        if rc.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        last: Exception | None = None
        for delay in [0, *BACKOFF]:
            if delay:
                time.sleep(delay)
            self.throttle.wait()
            try:
                resp = self._client(rc).chat.completions.create(**kwargs)
                if not resp.choices:
                    raise LLMError("provider returned no choices")
                return resp.choices[0].message.content or ""
            except openai.RateLimitError as e:
                last = e
                if _daily_quota_exhausted(e):
                    break
            except (openai.APIConnectionError, openai.APITimeoutError,
                    openai.InternalServerError, LLMError) as e:
                last = e
        raise RateLimited(f"{rc.model}: {last}")


def _daily_quota_exhausted(e) -> bool:
    """OpenRouter's free daily cap resets at UTC midnight: retrying for minutes is pointless."""
    try:
        reset_ms = int(e.response.headers.get("X-RateLimit-Reset", "0"))
        return reset_ms / 1000 - time.time() > 300
    except Exception:
        return False


def cache_dir_default() -> Path:
    from taskforge.config import ROOT
    return ROOT / "cache" / "llm"
