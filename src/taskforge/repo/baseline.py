"""S0: build the base image, run click's suite N times, record pass_to_pass (§6.0, G0)."""
from __future__ import annotations

import re
import time
from pathlib import Path

from taskforge.config import Config, ConfigError
from taskforge.gauntlet.docker_runner import DockerRunner, dockerfile_text
from taskforge.util import Logger, sh, write_json


class BaselineFailed(Exception):
    """Exit code 3."""


def check_commit(repo: Path, commit: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ConfigError(f"commit must be 40 hex characters: {commit!r}")
    if sh(["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"]).returncode != 0:
        raise ConfigError(f"commit {commit} not found in {repo} (git fetch --tags?)")


def run_baseline(cfg: Config, run_dir: Path, flake_runs: int, log: Logger) -> dict:
    check_commit(cfg.click_repo_path, cfg.repo.base_commit)
    runner = DockerRunner(cfg.image_tag, cfg.gauntlet.run_timeout)
    log.info(f"S0 baseline: building {cfg.image_tag}", stage="S0")
    runner.build(dockerfile_text(cfg))
    head = runner.head()
    runs, passed_sets = [], []
    for i in range(1, flake_runs + 1):
        t0 = time.monotonic()
        results, exit_code = runner.baseline(run_dir / "baseline" / f"run{i}")
        dur = round(time.monotonic() - t0, 1)
        failed = sorted(t for t, o in results.items() if o == "failed")
        runs.append({"run": i, "exit_code": exit_code, "duration_s": dur, "total": len(results),
                     "passed": sum(o == "passed" for o in results.values()),
                     "skipped": sum(o == "skipped" for o in results.values()), "failed": failed[:50]})
        passed_sets.append({t for t, o in results.items() if o == "passed"})
        log.info(f"S0 baseline run {i}/{flake_runs}: exit={exit_code} passed={runs[-1]['passed']} "
                 f"failed={len(failed)} ({dur}s)", stage="S0")
    p2p = sorted(set.intersection(*passed_sets)) if passed_sets else []
    ok = head == cfg.repo.base_commit and all(r["exit_code"] == 0 for r in runs) and bool(p2p)
    data = {"image": cfg.image_tag, "base_commit": cfg.repo.base_commit, "image_head": head,
            "runs": runs, "p2p_count": len(p2p), "p2p": p2p, "passed": ok}
    write_json(run_dir / "baseline.json", data)
    if not ok:
        raise BaselineFailed("baseline is not fully green (or image HEAD mismatch); pick another commit. "
                             f"See {run_dir / 'baseline.json'}")
    return data
