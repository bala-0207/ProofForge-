"""Whole pipeline, zero LLM credits: real git, Docker, mutation, Harbor; only the model is scripted.

Run 1 (live mode, scripted model): mine → build → gauntlet G0–G8 → select/G9 → report → harbor-check.
Run 2 (replay mode, no model at all): the same pipeline from run 1's cache must reproduce the task.
Opt-in because it needs Docker + Harbor and takes ~10–20 minutes:  TF_E2E=1 pytest tests/e2e -s
"""
from __future__ import annotations

import json
import os
import shutil

import pytest
from click.testing import CliRunner

from taskforge.cli import cli
from taskforge.config import ROOT
from taskforge.llm.client import LLM
from taskforge.util import read_json

pytestmark = pytest.mark.skipif(not os.environ.get("TF_E2E"), reason="set TF_E2E=1 (needs Docker + Harbor)")

E2E = ROOT / "runs" / "e2e"  # git-ignored; never the real dataset/
ANCHOR = "def __getattr__(name: str) -> object:"  # module-level, once, in click 8.5.1 src/click/utils.py

CARD = {"title": "Pluralize helper for count messages", "category": "C7", "behaviour_type": "developer_tooling",
        "kind": "feature", "user_story": "As a CLI author I want '3 files' / '1 file' without hand-written ifs.",
        "target_files": ["src/click/utils.py"], "new_public_names": ["pluralize"], "difficulty": "L1",
        "difficulty_explanation": "One small function with an optional irregular plural.",
        "why_realistic": "Count messages are common in CLI output."}
SPEC = {
    "title": "Pluralize helper for count messages",
    "background": "CLI authors often print counts such as \"3 files\". click should offer a small helper "
                  "so they do not write the singular or plural choice by hand.",
    "requirements": [
        {"id": "R1", "text": "`click.utils.pluralize(count, word, plural=None)` returns `f\"{count} {word}\"` "
                             "when `count` is exactly 1, whatever `plural` is."},
        {"id": "R2", "text": "For every other count, including 0 and negative numbers, when `plural` is None "
                             "it returns `f\"{count} {word}s\"`."},
        {"id": "R3", "text": "For every other count, when `plural` is given it returns `f\"{count} {plural}\"`."}],
    "public_api": ["click.utils.pluralize(count: int, word: str, plural: str | None = None) -> str"],
    "examples": [
        {"description": "One item", "code": "from click.utils import pluralize\nprint(pluralize(1, 'file'))",
         "expected_output": "1 file"},
        {"description": "Irregular plural", "code": "print(pluralize(2, 'child', plural='children'))",
         "expected_output": "2 children"}],
    "constraints": []}
TESTS = '''def test_r1_one_is_singular():
    from click.utils import pluralize

    assert pluralize(1, "file") == "1 file"


def test_r1_one_ignores_plural_form():
    from click.utils import pluralize

    assert pluralize(1, "child", plural="children") == "1 child"


def test_r2_other_counts_add_s():
    from click.utils import pluralize

    assert pluralize(0, "file") == "0 files"
    assert pluralize(2, "file") == "2 files"
    assert pluralize(-1, "file") == "-1 files"


def test_r3_plural_form_is_used():
    from click.utils import pluralize

    assert pluralize(3, "child", plural="children") == "3 children"
    assert pluralize(0, "mouse", plural="mice") == "0 mice"
'''
GEN_IMPL = '''def pluralize(count: int, word: str, plural: str | None = None) -> str:
    """Return ``"<count> <word>"``, using the plural form unless ``count`` is 1."""
    if count == 1:
        return f"{count} {word}"
    if plural is None:
        plural = f"{word}s"
    return f"{count} {plural}"
'''
SECOND_IMPL = '''def pluralize(count: int, word: str, plural: str | None = None) -> str:
    """Format ``count`` with ``word``, or its plural form when ``count`` is not 1."""
    noun = word if count == 1 else (plural if plural is not None else word + "s")
    return f"{count} {noun}"
'''


def editset(func: str) -> dict:
    return {"edits": [{"path": "src/click/utils.py", "search": ANCHOR, "replace": f"{func}\n\n{ANCHOR}"}]}


REPLIES = {  # first line of each prompt template -> scripted reply
    "You design realistic feature-development tickets": {"cards": [CARD]},
    "Write the requirement document": SPEC,
    "Write pytest tests for this click feature": {"content": TESTS},
    "Decide whether this feature already exists": {"verdict": "novel", "evidence": [],
                                                   "reasoning": "No pluralize helper in upstream click."},
}


def scripted(calls: list[str]):
    def call(self, rc, messages, params):
        prompt = messages[1]["content"]
        if prompt.startswith("Implement this feature"):
            calls.append(f"implement:{rc.model}")
            return json.dumps(editset(SECOND_IMPL if rc.model == "scripted-second" else GEN_IMPL))
        for head, reply in REPLIES.items():
            if prompt.startswith(head):
                calls.append(head)
                return json.dumps(reply)
        raise AssertionError(f"unexpected prompt (the scripted model has no answer): {prompt[:120]!r}")
    return call


def taskforge(*args: str) -> None:
    r = CliRunner().invoke(cli, ["--cache-dir", str(E2E / "cache"), "--model-gen", "scripted-gen",
                                 "--model-second", "scripted-second", "--rpm", "600", *args], catch_exceptions=False)
    print(r.output)
    assert r.exit_code == 0, r.output


def check_outputs(run_dir, out) -> str:
    assert (read_json(run_dir / "candidates/cand-001/gauntlet/summary.json") or {}).get("status") == "pass"
    tasks = [p for p in (out / "dataset").iterdir() if (p / "task.toml").exists()]
    assert len(tasks) == 1, tasks
    for f in ("instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh", "tests/test.sh"):
        assert (tasks[0] / f).exists(), f
    for f in ("summary.json", "summary.md", "report.html", "variation.json"):
        assert (out / "evidence" / f).exists(), f
    return tasks[0].name


def test_whole_pipeline_live_then_replay(monkeypatch):
    shutil.rmtree(E2E, ignore_errors=True)
    calls: list[str] = []
    monkeypatch.setattr(LLM, "_call_with_backoff", scripted(calls))

    live, out1 = E2E / "live", E2E / "live_out"
    taskforge("--llm-mode", "live", "--run-dir", str(live), "run-all", "--count", "1", "--k", "1",
              "--out-dir", str(out1))
    task = check_outputs(live, out1)
    hc = read_json(out1 / "evidence" / "harbor_check.json")
    assert [(t["nop"], t["oracle"]) for t in hc["tasks"]] == [(0.0, 1.0)], hc
    for want in (*REPLIES, "implement:scripted-gen", "implement:scripted-second"):
        assert want in calls, (want, calls)

    # Replay: no model at all. Any prompt that differs from run 1 is a cache miss and fails the run.
    monkeypatch.setattr(LLM, "_call_with_backoff", lambda *a: pytest.fail("replay reached the network"))
    replay, out2 = E2E / "replay", E2E / "replay_out"
    replay.mkdir(parents=True)
    for f in ("baseline.json", "repo_map.json", "upstream_index.json"):  # deterministic, skip re-running
        shutil.copy(live / f, replay / f)
    if (live / "upstream").exists():
        shutil.copytree(live / "upstream", replay / "upstream")
    taskforge("--llm-mode", "replay", "--run-dir", str(replay), "run-all", "--count", "1", "--k", "1",
              "--no-harbor-check", "--out-dir", str(out2))
    assert check_outputs(replay, out2) == task
    assert (out1 / "dataset" / task / "solution/solve.sh").read_bytes() == \
           (out2 / "dataset" / task / "solution/solve.sh").read_bytes()
    print(f"\nE2E OK: {task} built, passed G0-G9, nop=0.0 oracle=1.0 in Harbor, "
          f"and replayed from cache with no model ({len(calls)} scripted calls).")
