"""G6: an independent model family implements the same spec; its patch faces the official tests."""
from __future__ import annotations

from pathlib import Path

from taskforge.gauntlet.docker_runner import pytest_failure_sections, render
from taskforge.llm.client import RateLimited
from taskforge.models import CheckResult, FeatureCard, SecondImplVerdict
from taskforge.repo.edits import ensure_worktree, remove_worktree
from taskforge.stages.implement import implement
from taskforge.stages.testgen import function_source
from taskforge.util import atomic_write, write_json


def check_second_impl(run, card: FeatureCard, instruction: str, tests: str, pkg: Path, ev_dir: Path) -> CheckResult:
    policy = run.cfg.gauntlet.second_impl_policy
    out = ev_dir / "second_impl"
    wt = ensure_worktree(run.cfg.click_repo_path, run.cand_dir(card.id) / "second_worktree",
                         run.cfg.repo.base_commit)
    details: dict = {"policy": policy, "model": run.llm.model_name("second")}
    try:
        patch, err, _ = implement(run, card, instruction, wt, role="second", stage="G6")  # retries apply errors
    except RateLimited as e:
        if policy != "report":
            raise
        # Report-only check: an exhausted free quota must not stop the whole run.
        details |= {"outcome": "rate_limited", "error": str(e)[:300], "reward": None}
        write_json(ev_dir / "second_impl.json", details)
        return CheckResult(id="G6", passed=True, details=details, evidence_path=str(ev_dir / "second_impl.json"))
    finally:
        remove_worktree(run.cfg.click_repo_path, wt)
    if err:
        details |= {"outcome": "no_applicable_patch", "error": err[:2000], "reward": None}
        passed = policy == "report"
    else:
        sol = out / "solution"
        atomic_write(sol / "patch.diff", patch)
        atomic_write(sol / "solve.sh", render("solve.sh.j2", patch=patch.rstrip("\n")))
        oc = run.docker.verify(pkg, out / "logs", solution=sol)
        details |= {"outcome": "ran", "reward": oc.reward, "breakdown": oc.breakdown}
        if oc.reward == 1.0:
            passed = True
        elif policy == "report":
            passed = True
        elif policy == "strict":
            passed = False
        else:
            failing = (oc.breakdown or {}).get("f2p_failed", [])
            names = [t.split("::")[-1].split("[")[0] for t in failing[:5]]
            log = (Path(oc.log_dir) / "pytest.log")
            tb = pytest_failure_sections(log.read_text(errors="replace") if log.exists() else "", names)
            v = run.llm.ask("gen", "second_impl_adjudicate", {
                "instruction": instruction, "test_source": function_source(tests, names),
                "traceback": tb or oc.stdout[-4000:], "patch": patch,
            }, SecondImplVerdict, judge=True, candidate=card.id, stage="G6")
            details["adjudicator"] = v.model_dump()
            passed = v.verdict == "second_impl_violates_spec" and bool(v.cited_requirement)
    write_json(ev_dir / "second_impl.json", details)
    return CheckResult(id="G6", passed=passed, details=details, evidence_path=str(ev_dir / "second_impl.json"))
