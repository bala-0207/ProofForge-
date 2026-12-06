"""S4–S8 for one candidate, with the S7 repair loop (§6.6)."""
from __future__ import annotations

import json
from pathlib import Path

from taskforge.context import CandState, Run, input_hash
from taskforge.gauntlet.docker_runner import pytest_failure_sections
from taskforge.llm.cache import CacheMiss
from taskforge.llm.client import RateLimited, prompt_hash
from taskforge.models import AdjudicatorVerdict, FeatureCard, Spec
from taskforge.repo.edits import ensure_worktree
from taskforge.stages.implement import implement
from taskforge.stages.package import feature_test_name, package, task_name
from taskforge.stages.spec import render_instruction, write_spec
from taskforge.stages.testgen import function_source, write_tests
from taskforge.util import atomic_write, read_json, write_json

BUILD_PROMPTS = ["spec", "implement", "testgen", "adjudicate"]


def build_hash(run: Run, card: FeatureCard) -> str:
    g = run.cfg.generation
    return input_hash("build", card.model_dump(), [prompt_hash(p) for p in BUILD_PROMPTS],
                      run.llm.model_name("gen"), g.max_repair, g.max_spec_revisions,
                      run.cfg.repo.base_commit, run.baseline["p2p_count"], run.cfg.gauntlet.max_p2p_excluded)


def build_candidate(run: Run, cid: str) -> dict:
    card = run.card(cid)
    cdir = run.cand_dir(cid)
    st = CandState(cdir, run.force)
    h = build_hash(run, card)
    if st.fresh("build", h):
        return st.get("build")
    try:
        result = _build(run, card, cdir)
    except (RateLimited, CacheMiss):
        raise
    except Exception as e:  # one candidate never crashes the run (§29)
        run.log.log("error", "S7", cid, level="ERROR", console=f"{cid} build ... ERROR {e}", error=repr(e))
        result = {"status": "fail", "reason": f"exception: {e!r}"}
    status = result.pop("status")
    return st.mark("build", h, status, **result)


def _build(run: Run, card: FeatureCard, cdir: Path) -> dict:
    cfg, log, cid = run.cfg, run.log, card.id
    wt = ensure_worktree(cfg.click_repo_path, cdir / "worktree", cfg.repo.base_commit)
    p2p_all = run.baseline["p2p"]
    excluded: list[str] = []
    revisions = 0

    spec: Spec = write_spec(run, card)
    instruction = render_instruction(spec)
    tests, test_problems = write_tests(run, cid, instruction, len(spec.requirements))
    patch, patch_err, es = implement(run, card, instruction, wt)
    history = []

    for attempt in range(1, cfg.generation.max_repair + 2):
        adir = cdir / "attempts" / f"{attempt:02d}"
        write_json(adir / "editset.json", es.model_dump())
        atomic_write(adir / "tests.py", tests)
        atomic_write(adir / "patch.diff", patch or "")
        write_json(cdir / "spec.json", spec.model_dump())
        atomic_write(cdir / "instruction.md", instruction)

        verdict: dict = {"attempt": attempt}
        last = attempt == cfg.generation.max_repair + 1
        if test_problems or patch_err:
            # Both sides are independent, so repair both in the same attempt.
            verdict |= {"failure": "patch_apply" if patch_err else "test_rules",
                        "detail": {"tests": test_problems, "patch": (patch_err or "")[:3000]}}
            if not last:
                if test_problems:
                    tests, test_problems = write_tests(run, cid, instruction, len(spec.requirements),
                                                       repair="\n".join(test_problems), previous=tests)
                if patch_err:
                    patch, patch_err, es = implement(run, card, instruction, wt, repair=patch_err)
        else:
            p2p = [t for t in p2p_all if t not in excluded]
            pkg = package(cfg, card, instruction, patch, tests, [], p2p, cdir / "package")
            ids, cerr = run.docker.collect(pkg, feature_test_name(card))
            if cerr:
                verdict |= {"failure": "collection", "detail": cerr[-3000:]}
                if not last:
                    tests, test_problems = write_tests(
                        run, cid, instruction, len(spec.requirements),
                        repair=f"Collecting the module failed:\n{cerr[-3000:]}", previous=tests)
            else:
                pkg = package(cfg, card, instruction, patch, tests, ids, p2p, cdir / "package")
                log.log("oracle_start", "S7", cid, attempt=attempt)
                oc = run.docker.verify(pkg, adir / "oracle_logs")
                b = oc.breakdown or {}
                verdict |= {"reward": oc.reward, "breakdown": b, "timeout": oc.timeout}
                if oc.reward == 1.0:
                    verdict["failure"] = None
                    history.append(verdict)
                    write_json(adir / "verdict.json", verdict)
                    log.info(f"{cid} S7 oracle ... OK (attempt {attempt})", stage="S7", candidate=cid)
                    return _finish(run, card, cdir, spec, instruction, patch, tests, ids, excluded,
                                   attempt, history)
                pylog = _read(Path(oc.log_dir) / "pytest.log")
                if oc.reward is None:
                    verdict |= {"failure": "crash", "detail": (oc.stdout or pylog)[-3000:]}
                    if not last:
                        patch, patch_err, es = implement(
                            run, card, instruction, wt,
                            repair=f"Applying the patch or running the suite crashed:\n{oc.stdout[-3000:]}")
                elif b.get("p2p_failed_count"):
                    failing = b["p2p_failed"]
                    allow = (card.kind == "behavior_change" and b.get("f2p_passed") == b.get("f2p_total")
                             and len(excluded) + b["p2p_failed_count"] <= cfg.gauntlet.max_p2p_excluded)
                    if allow:
                        excluded += failing
                        verdict |= {"failure": "p2p_excluded", "detail": failing}
                    else:
                        names = [t.split("::")[-1].split("[")[0] for t in failing[:5]]
                        detail = pytest_failure_sections(pylog, names)
                        verdict |= {"failure": "regression", "detail": failing[:20]}
                        if not last:
                            patch, patch_err, es = implement(
                                run, card, instruction, wt,
                                repair=("These existing click tests now fail; existing behaviour must keep "
                                        f"working:\n{json.dumps(failing[:20])}\n{detail}"))
                else:
                    failing = b.get("f2p_failed", [])
                    names = [t.split("::")[-1].split("[")[0] for t in failing[:5]]
                    tb = pytest_failure_sections(pylog, names)
                    adj = run.llm.ask("gen", "adjudicate", {
                        "instruction": instruction, "test_source": function_source(tests, names),
                        "traceback": tb or pylog[-4000:], "patch": patch,
                    }, AdjudicatorVerdict, judge=True, candidate=cid, stage="S7")
                    verdict |= {"failure": "feature_tests", "detail": failing, "adjudicator": adj.model_dump()}
                    if not last:
                        fix = f"{adj.reasoning}\n{adj.fix_instructions}"
                        if adj.verdict != "spec_ambiguous":
                            test_fix = fix if adj.verdict == "test_wrong" else adj.test_fix_instructions.strip()
                            if adj.verdict == "impl_wrong":
                                patch, patch_err, es = implement(run, card, instruction, wt, repair=fix)
                            if test_fix:
                                # Failures are often mixed: fix the tests that overreach in the same attempt.
                                tests, test_problems = write_tests(run, cid, instruction, len(spec.requirements),
                                                                   repair=test_fix, previous=tests)
                        elif revisions < cfg.generation.max_spec_revisions:
                            revisions += 1
                            spec = write_spec(run, card, revision_note=f"{adj.reasoning}\n{adj.fix_instructions}")
                            instruction = render_instruction(spec)
                            tests, test_problems = write_tests(run, cid, instruction, len(spec.requirements))
                            patch, patch_err, es = implement(run, card, instruction, wt)
                        else:
                            history.append(verdict)
                            write_json(adir / "verdict.json", verdict)
                            return {"status": "fail", "reason": "spec_ambiguous after revision limit",
                                    "attempts": attempt, "history": history}
        history.append(verdict)
        write_json(adir / "verdict.json", verdict)
        log.info(f"{cid} S7 attempt {attempt} ... {verdict['failure']}", stage="S7", candidate=cid)
    return {"status": "fail", "reason": f"repair limit reached (last failure: {history[-1]['failure']})",
            "attempts": len(history), "history": history}


def _finish(run: Run, card: FeatureCard, cdir: Path, spec: Spec, instruction: str, patch: str,
            tests: str, f2p: list[str], excluded: list[str], attempt: int, history: list) -> dict:
    final = cdir / "final"
    atomic_write(final / "patch.diff", patch)
    atomic_write(final / feature_test_name(card), tests)
    write_json(final / "f2p.json", f2p)
    if excluded:
        write_json(cdir / "gauntlet" / "p2p_excluded.json",
                   {"reason": "behavior_change: existing tests legitimately changed by the feature",
                    "tests": excluded})
    return {"status": "ok", "task_name": task_name(card), "attempts": attempt,
            "repair_attempts": attempt - 1, "f2p_count": len(f2p), "p2p_excluded": excluded,
            "requirements": len(spec.requirements), "history": history}


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def built_ok(run: Run, cid: str) -> dict | None:
    rec = (read_json(run.cand_dir(cid) / "state.json") or {}).get("stages", {}).get("build")
    return rec if rec and rec["status"] == "ok" else None

