"""G1/G2 with the exact guideline commands (§7.1). Reward is read from the trial's verifier dir."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from taskforge.models import CheckResult
from taskforge.util import atomic_write, sh, write_json


def harbor_cmd(task_dir: Path, agent: str, out_dir: Path) -> list[str]:
    return ["harbor", "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out_dir),
            "--no-delete", "-y"]


def harbor_run(task_dir: Path, agent: str, out_dir: Path, timeout: int = 3600) -> dict:
    """Runs harbor; finds <out>/<job>/<trial>/verifier/reward.txt (verified layout, Harbor 0.25.0)."""
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    cmd = harbor_cmd(task_dir, agent, out_dir)
    try:
        p = sh(cmd, timeout=timeout)
        log, code = p.stdout + p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        log, code = "timeout", None
    atomic_write(out_dir.parent / f"{out_dir.name}.console.log", log)
    rewards = sorted(out_dir.rglob("verifier/reward.txt"))
    reward, breakdown, exception = None, None, None
    if rewards:
        try:
            reward = float(rewards[-1].read_text().strip())
        except ValueError:
            pass
        bf = rewards[-1].parent / "breakdown.json"
        breakdown = json.loads(bf.read_text()) if bf.exists() else None
    for rj in out_dir.rglob("result.json"):
        data = json.loads(rj.read_text())
        if data.get("exception_info"):
            exception = data["exception_info"]
    return {"command": " ".join(cmd), "exit_code": code, "reward": reward, "breakdown": breakdown,
            "exception": exception, "out_dir": str(out_dir)}


def check_nop(task_dir: Path, ev_dir: Path) -> CheckResult:
    r = harbor_run(task_dir, "nop", ev_dir / "harbor_nop")
    b = r["breakdown"] or {}
    passed = r["reward"] == 0.0 and b.get("p2p_failed_count", 1) == 0
    res = CheckResult(id="G1", passed=passed, details=r, evidence_path=str(ev_dir / "harbor_nop"))
    write_json(ev_dir / "G1.json", res.model_dump())
    return res


def check_oracle(task_dir: Path, ev_dir: Path) -> CheckResult:
    r = harbor_run(task_dir, "oracle", ev_dir / "harbor_oracle")
    res = CheckResult(id="G2", passed=r["reward"] == 1.0, details=r,
                      evidence_path=str(ev_dir / "harbor_oracle"))
    write_json(ev_dir / "G2.json", res.model_dump())
    return res
