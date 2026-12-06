"""S9: run G0–G8 for one built candidate, cheapest first, stopping at the first failure."""
from __future__ import annotations

import re

from taskforge.context import CandState, Run, input_hash
from taskforge.gauntlet.flake import run_flake
from taskforge.gauntlet.harbor_checks import check_nop, check_oracle
from taskforge.gauntlet.mutation import run_mutation
from taskforge.gauntlet.novelty import check_novelty
from taskforge.gauntlet.scope import check_scope, patch_paths
from taskforge.gauntlet.second_impl import check_second_impl
from taskforge.gauntlet.spec_lint import check_spec_lint
from taskforge.llm.client import prompt_hash
from taskforge.models import CheckResult, Spec
from taskforge.repo.edits import ensure_worktree, remove_worktree
from taskforge.stages.build import built_ok
from taskforge.stages.package import feature_test_name
from taskforge.util import read_json, sh, write_json

ORDER = ["G0", "G7", "G8", "G1", "G2", "G4", "G5", "G3", "G6"]


def check_params(run: Run, gid: str) -> list:
    g = run.cfg.gauntlet
    return {
        "G3": [g.mutants, g.kill_threshold, g.kill_basis, g.mutant_timeout, run.seed],
        "G4": [g.flake_runs],
        "G5": [prompt_hash("novelty"), run.upstream.get("head"), run.llm.model_name("gen")],
        "G6": [g.second_impl_policy, run.llm.model_name("second"), prompt_hash("implement"),
               prompt_hash("second_impl_adjudicate")],
    }.get(gid, [])


def gauntlet_candidate(run: Run, cid: str, skip: set[str]) -> dict:
    b = built_ok(run, cid)
    if not b:
        return {"candidate": cid, "status": "not_built"}
    card = run.card(cid)
    cdir = run.cand_dir(cid)
    ev = cdir / "gauntlet"
    pkg = cdir / "package"
    spec = Spec.model_validate(read_json(cdir / "spec.json"))
    instruction = (cdir / "instruction.md").read_text(encoding="utf-8")
    patch = (cdir / "final" / "patch.diff").read_text(encoding="utf-8")
    tests = (cdir / "final" / feature_test_name(card)).read_text(encoding="utf-8")
    st = CandState(cdir, run.force)
    cache: dict = {}

    def sources() -> tuple[dict, dict]:
        if not cache:
            paths = [p for p in patch_paths(patch) if p.endswith(".py")]
            base = {}
            for p in paths:
                try:
                    base[p] = run.base_source(p)
                except RuntimeError:
                    pass  # new file
            wt = ensure_worktree(run.cfg.click_repo_path, cdir / "worktree", run.cfg.repo.base_commit)
            sh(["git", "-C", str(wt), "apply", "--whitespace=nowarn", "-"], input=patch, check=True)
            cache["base"], cache["patched"] = base, {p: (wt / p).read_text(encoding="utf-8") for p in paths}
        return cache["base"], cache["patched"]

    def compute(gid: str) -> CheckResult:
        if gid in skip:
            return CheckResult(id=gid, passed=True, details={"skipped": True})
        if gid == "G0":
            bl = run.baseline
            toml = (pkg / "task.toml").read_text(encoding="utf-8")
            details = {"baseline_passed": bl["passed"], "image_head": bl["image_head"],
                       "p2p_count": bl["p2p_count"], "runs": len(bl["runs"]),
                       "task_toml_base_commit": bool(re.search(rf'base_commit = "{bl["base_commit"]}"', toml))}
            write_json(ev / "G0.json", details)
            return CheckResult(id="G0", passed=bl["passed"] and details["task_toml_base_commit"]
                               and bl["image_head"] == run.cfg.repo.base_commit, details=details,
                               evidence_path=str(run.run_dir / "baseline.json"))
        if gid == "G7":
            return check_spec_lint(spec, instruction, tests, run.repo_map, ev)
        if gid == "G8":
            return check_scope(card, instruction, patch, tests, ev)
        if gid == "G1":
            return check_nop(pkg, ev)
        if gid == "G2":
            return check_oracle(pkg, ev)
        if gid == "G4":
            return run_flake(run, cid, pkg, ev)
        if gid == "G5":
            base, patched = sources()
            return check_novelty(run, card, instruction, base, patched, ev)
        if gid == "G3":
            _, patched = sources()
            return run_mutation(run, cid, pkg, patched, patch, ev)
        if gid == "G6":
            return check_second_impl(run, card, instruction, tests, pkg, ev)
        raise ValueError(gid)

    results: dict[str, dict] = {}
    status, failed = "pass", None
    try:
        for gid in ORDER:
            h = input_hash(gid, b["hash"], check_params(run, gid), gid in skip)
            if st.fresh(gid, h):
                res = st.get(gid)["result"]
            else:
                run.log.log("check_start", gid, cid)
                r = compute(gid)
                res = r.model_dump()
                st.mark(gid, h, "pass" if r.passed else "fail", result=res)
            results[gid] = res
            mark = "SKIP" if res["details"].get("skipped") else ("OK" if res["passed"] else "FAIL")
            run.log.log("check", gid, cid, console=f"{cid} {gid} ... {mark}", passed=res["passed"])
            if not res["passed"]:
                status, failed = "fail", gid
                break
    finally:
        if cache:
            remove_worktree(run.cfg.click_repo_path, cdir / "worktree")
    summary = {"candidate": cid, "status": status, "failed_check": failed,
               "checks": {k: v["passed"] for k, v in results.items()}}
    write_json(ev / "summary.json", summary)
    return summary


def gauntlet_status(run: Run, cid: str) -> dict | None:
    return read_json(run.cand_dir(cid) / "gauntlet" / "summary.json")

