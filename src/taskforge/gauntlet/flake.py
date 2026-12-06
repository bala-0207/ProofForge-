"""G4: oracle 1.0 and nop 0.0 on every one of --flake-runs inner-loop runs."""
from __future__ import annotations

from taskforge.models import CheckResult
from taskforge.util import write_json


def run_flake(run, cid: str, pkg, ev_dir) -> CheckResult:
    runs = []
    for i in range(1, run.cfg.gauntlet.flake_runs + 1):
        o = run.docker.verify(pkg, ev_dir / "flake" / f"oracle-{i}")
        n = run.docker.verify(pkg, ev_dir / "flake" / f"nop-{i}", apply_solution=False)
        nb = n.breakdown or {}
        runs.append({"run": i, "oracle": o.reward, "nop": n.reward,
                     "nop_p2p_failed": nb.get("p2p_failed_count"),
                     "ok": o.reward == 1.0 and n.reward == 0.0 and nb.get("p2p_failed_count") == 0})
    details = {"runs": runs}
    write_json(ev_dir / "flake.json", details)
    return CheckResult(id="G4", passed=bool(runs) and all(r["ok"] for r in runs), details=details,
                       evidence_path=str(ev_dir / "flake.json"))
