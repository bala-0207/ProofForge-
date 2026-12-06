import json

import pytest

from taskforge.llm.cache import Cache, CacheMiss
from taskforge.llm.client import LLM, extract_json
from taskforge.models import NoveltyVerdict
from taskforge.util import SecretLeak, guard_secrets

REPLY = 'Sure!\n```json\n{"verdict": "novel", "evidence": ["none"], "reasoning": "absent upstream"}\n```'
VARS = {"card": "c", "instruction": "i", "upstream_sources": "u", "grep_hits": "g", "base_tag": "8.5.1",
        "changes": "x"}


def make(cfg, tmp_path, mode, monkeypatch, reply=REPLY):
    llm = LLM(cfg, mode, Cache(tmp_path / "cache"), rpm=0)
    calls = []
    monkeypatch.setattr(llm, "_call_with_backoff", lambda rc, m, p: calls.append(1) or reply)
    return llm, calls


def test_live_writes_record_and_reuses_it(cfg, tmp_path, monkeypatch):
    monkeypatch.setenv("GEN_API_KEY", "sk-test-secret-value-123")
    llm, calls = make(cfg, tmp_path, "live", monkeypatch)
    v = llm.ask("gen", "novelty", VARS, NoveltyVerdict, judge=True)
    assert v.verdict == "novel" and len(calls) == 1
    files = list((tmp_path / "cache").glob("*.json"))
    assert len(files) == 1
    text = files[0].read_text()
    assert "sk-test-secret-value-123" not in text
    assert json.loads(text)["model"] == "gen-model"
    llm.ask("gen", "novelty", VARS, NoveltyVerdict, judge=True)
    assert len(calls) == 1  # second call is a cache hit


def test_replay_hit_and_miss(cfg, tmp_path, monkeypatch):
    live, _ = make(cfg, tmp_path, "live", monkeypatch)
    live.ask("gen", "novelty", VARS, NoveltyVerdict, judge=True)
    replay, calls = make(cfg, tmp_path, "replay", monkeypatch)
    assert replay.ask("gen", "novelty", VARS, NoveltyVerdict, judge=True).verdict == "novel"
    assert calls == []
    with pytest.raises(CacheMiss):
        replay.ask("gen", "novelty", VARS | {"card": "different"}, NoveltyVerdict, judge=True)


def test_schema_retry_then_success(cfg, tmp_path, monkeypatch):
    llm = LLM(cfg, "live", Cache(tmp_path / "cache"), rpm=0)
    replies = iter(['{"verdict": "maybe"}', REPLY])
    monkeypatch.setattr(llm, "_call_with_backoff", lambda rc, m, p: next(replies))
    assert llm.ask("gen", "novelty", VARS, NoveltyVerdict, judge=True).verdict == "novel"


def test_secret_guard_blocks_writes(monkeypatch):
    monkeypatch.setenv("SECOND_API_KEY", "sk-another-secret-999")
    with pytest.raises(SecretLeak):
        guard_secrets("payload with sk-another-secret-999 inside")


def test_extract_json_ignores_think_blocks():
    v = extract_json('<think>{"verdict": "exists"}</think>' + REPLY, NoveltyVerdict)
    assert v.verdict == "novel"


def test_malformed_reply_with_inner_braces_is_rejected():
    from taskforge.models import EditSet
    # Real failure from the trial: an unclosed edit object, plus a stray {} inside a code string.
    bad = '{"edits": [{"path": "src/click/a.py", "search": "x = {}", "replace": "y", {"path": "b"}]}'
    with pytest.raises(ValueError, match="not valid JSON"):
        extract_json(bad, EditSet)


def test_volatile_test_output_is_masked_but_source_hex_kept():
    from taskforge.llm.client import stable
    a = stable("<X object at 0x76c54dfb0a10> 3 failed in 9.08s; _ascii = 0x30")
    b = stable("<X object at 0x78dc6f7004a0> 3 failed in 12.70s; _ascii = 0x30")
    assert a == b and "0x30" in a
