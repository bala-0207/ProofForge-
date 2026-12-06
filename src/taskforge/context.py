"""Run-wide context and per-candidate resume state (§20.2, §20.3)."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from taskforge.config import Config
from taskforge.gauntlet.docker_runner import DockerRunner
from taskforge.llm.client import LLM
from taskforge.models import FeatureCard
from taskforge.repo.profiler import git_show
from taskforge.util import Logger, read_json, sha256, write_json


@dataclass
class Run:
    cfg: Config
    run_dir: Path
    log: Logger
    llm: LLM | None = None
    seed: int = 42
    jobs: int = 1
    force: set[str] = field(default_factory=set)  # stage ids from --force-stage

    @cached_property
    def docker(self) -> DockerRunner:
        return DockerRunner(self.cfg.image_tag, self.cfg.gauntlet.run_timeout)

    def need(self, name: str) -> dict:
        data = read_json(self.run_dir / f"{name}.json")
        if data is None:
            raise FileNotFoundError(f"{self.run_dir / (name + '.json')} is missing: run the earlier step first")
        return data

    @cached_property
    def repo_map(self) -> dict:
        return self.need("repo_map")

    @cached_property
    def baseline(self) -> dict:
        return self.need("baseline")

    @cached_property
    def upstream(self) -> dict:
        return self.need("upstream_index")

    def cards(self) -> list[FeatureCard]:
        return [FeatureCard.model_validate(c) for c in self.need("cards")["cards"]]

    def card(self, cid: str) -> FeatureCard:
        return FeatureCard.model_validate(read_json(self.cand_dir(cid) / "card.json"))

    def cand_dir(self, cid: str) -> Path:
        return self.run_dir / "candidates" / cid

    def candidate_ids(self) -> list[str]:
        d = self.run_dir / "candidates"
        return sorted(p.name for p in d.iterdir() if p.is_dir()) if d.exists() else []

    def base_source(self, path: str) -> str:
        return git_show(self.cfg.click_repo_path, self.cfg.repo.base_commit, path)

    def sources_text(self, paths: list[str], budget: int | None = None, root: Path | None = None) -> str:
        """Full source of the given files (base commit, or a worktree), dropping the largest non-first
        file first to fit the budget."""
        budget = budget or self.cfg.generation.max_context_chars
        files = {}
        for p in dict.fromkeys(paths):
            try:
                files[p] = (root / p).read_text(encoding="utf-8") if root else self.base_source(p)
            except (RuntimeError, FileNotFoundError):
                continue
        while len(files) > 1 and sum(len(s) for s in files.values()) > budget:
            first = next(iter(files))
            drop = max((p for p in files if p != first), key=lambda p: len(files[p]))
            files.pop(drop)
        return "\n\n".join(f"=== {p} ===\n{s[:budget]}" for p, s in files.items())


class CandState:
    """state.json: stage → {hash, status, info}. A stage is skipped when its input hash matches."""

    _lock = threading.Lock()

    def __init__(self, cand_dir: Path, force: set[str] | None = None):
        self.path = Path(cand_dir) / "state.json"
        self.force = force or set()
        self.data = read_json(self.path, {"stages": {}})

    def fresh(self, stage: str, input_hash: str) -> bool:
        s = self.data["stages"].get(stage)
        return bool(s) and stage not in self.force and s["hash"] == input_hash

    def get(self, stage: str) -> dict | None:
        return self.data["stages"].get(stage)

    def mark(self, stage: str, input_hash: str, status: str, **info) -> dict:
        rec = {"hash": input_hash, "status": status, **info}
        with self._lock:
            self.data["stages"][stage] = rec
            write_json(self.path, self.data)
        return rec


def input_hash(*parts) -> str:
    return sha256(list(parts))
