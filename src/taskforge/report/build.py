"""S12: evidence/summary.json + summary.md + report.html from real run data (§6.9)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from taskforge.config import load_catalog
from taskforge.context import Run
from taskforge.gauntlet.run import ORDER, gauntlet_status
from taskforge.models import CheckResult, TaskScorecard
from taskforge.select import rejection_reason
from taskforge.stages.build import built_ok
from taskforge.util import atomic_write, read_json, write_json

CHECK_NAMES = {
    "G0": "Baseline integrity", "G1": "Harbor nop = 0.0", "G2": "Harbor oracle = 1.0",
    "G3": "Mutation kill rate", "G4": "Flakiness", "G5": "Upstream novelty",
    "G6": "Second implementer", "G7": "Spec lint", "G8": "Scope & safety", "G9": "Variation",
}
ALL_CHECKS = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9"]


def _log_metrics(run: Run) -> dict:
    calls = Counter()
    hits = 0
    stages = Counter()
    per_cand = Counter()
    path = run.run_dir / "pipeline.log"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec["event"] == "llm_call":
                calls[rec["details"].get("model", "?")] += 1
                hits += bool(rec["details"].get("cache_hit"))
                stages[rec["stage"] or "?"] += 1
                per_cand[rec["candidate"]] += 1
    total = sum(calls.values())
    return {"llm_requests": total, "cache_hits": hits, "api_calls": total - hits,
            "by_model": dict(calls), "by_stage": dict(sorted(stages.items())),
            "per_candidate": dict(per_cand)}


def collect(run: Run, out_root: Path) -> dict:
    catalog = load_catalog()["categories"]
    manifest = read_json(out_root / "dataset" / "MANIFEST.json", {"tasks": []})
    selected = {t["candidate"]: t for t in manifest["tasks"]}
    variation = read_json(out_root / "evidence" / "variation.json")
    harbor = {r["task"]: r for r in (read_json(out_root / "evidence" / "harbor_check.json", {}) or {}).get("tasks", [])}
    log_metrics = _log_metrics(run)
    reached, passed = Counter(), Counter()
    tasks, rejected, candidates = [], [], []

    for cid in run.candidate_ids():
        card = read_json(run.cand_dir(cid) / "card.json") or {}
        state = (read_json(run.cand_dir(cid) / "state.json") or {}).get("stages", {})
        results = {g: CheckResult.model_validate(state[g]["result"]) for g in ORDER if g in state}
        for g, r in results.items():
            reached[g] += 1
            passed[g] += r.passed
        b = built_ok(run, cid)
        candidates.append({"id": cid, "title": card.get("title"), "category": card.get("category"),
                           "built": bool(b), "gauntlet": (gauntlet_status(run, cid) or {}).get("status")})
        if cid in selected and b:
            if variation:
                results["G9"] = CheckResult.model_validate(variation)
            mut = results.get("G3")
            sc = TaskScorecard(
                task_name=b["task_name"], candidate_id=cid, category=card["category"],
                behaviour_type=card["behaviour_type"], base_commit=run.cfg.repo.base_commit,
                checks=[results[g] for g in ALL_CHECKS if g in results],
                mutation_score=(mut.details.get("kill_rate") if mut and not mut.details.get("skipped") else None),
                f2p_count=b.get("f2p_count", 0),
                p2p_count=run.baseline["p2p_count"] - len(b.get("p2p_excluded", [])),
                repair_attempts=b.get("repair_attempts", 0), llm_calls=log_metrics["per_candidate"].get(cid, 0))
            spec = read_json(run.cand_dir(cid) / "spec.json") or {}
            tasks.append({
                "scorecard": sc.model_dump(), "title": card.get("title"), "kind": card.get("kind"),
                "category_name": catalog.get(card.get("category"), {}).get("name"),
                "difficulty": card.get("difficulty"), "user_story": card.get("user_story"),
                "requirements": spec.get("requirements", []),
                "novelty": results["G5"].details if "G5" in results else None,
                "mutation": results["G3"].details if "G3" in results else None,
                "second_impl": results["G6"].details if "G6" in results else None,
                "harbor": harbor.get(b["task_name"]),
                "checks": {g: {"passed": r.passed, "skipped": bool(r.details.get("skipped")),
                               "name": CHECK_NAMES[g]} for g, r in results.items()},
            })
        else:
            reason, _ = rejection_reason(run, cid)
            rejected.append({"id": cid, "title": card.get("title"), "category": card.get("category"),
                             "kind": card.get("kind"), "reason": reason,
                             "reason_group": _group(reason), "failed_check": _failed(reason),
                             "history": [h.get("failure") or "ok" for h in (state.get("build") or {}).get("history", [])]})

    meta = read_json(run.run_dir / "run.json", {})
    bl = read_json(run.run_dir / "baseline.json", {}) or {}
    return {
        "run": {"run_dir": str(run.run_dir), "models": meta.get("models"), "llm_mode": meta.get("llm_mode"),
                "started": meta.get("first_start"), "last_command": meta.get("start"),
                "base_tag": run.cfg.repo.base_tag, "base_commit": run.cfg.repo.base_commit,
                "upstream_head": (read_json(run.run_dir / "upstream_index.json", {}) or {}).get("head")},
        "baseline": {k: bl.get(k) for k in ("p2p_count", "passed", "image")} | {
            "durations": [r.get("duration_s") for r in bl.get("runs", [])]},
        "metrics": {"candidates": len(candidates), "built": sum(c["built"] for c in candidates),
                    "gauntlet_passed": sum(c["gauntlet"] == "pass" for c in candidates),
                    "selected": len(tasks),
                    "check_pass_rate": {g: {"reached": reached[g], "passed": passed[g], "name": CHECK_NAMES[g]}
                                        for g in ORDER if reached[g]},
                    "repairs": sum(t["scorecard"]["repair_attempts"] for t in tasks),
                    **{k: v for k, v in log_metrics.items() if k != "per_candidate"}},
        "tasks": tasks, "rejected": rejected, "candidates": candidates,
        "variation": variation, "check_names": CHECK_NAMES, "all_checks": ALL_CHECKS,
    }


def _failed(reason: str) -> str | None:
    return reason.split()[-1] if reason.startswith("failed G") else None


def _group(reason: str) -> str:
    if reason.startswith("failed G"):
        return reason.split()[-1]
    if reason.startswith("build failed"):
        return "build"
    if reason.startswith("passed every check"):
        return "not selected"
    return "not run"


def to_markdown(data: dict) -> str:
    m = data["metrics"]
    lines = ["# TaskForge results", "",
             f"Base: click {data['run']['base_tag']} (`{data['run']['base_commit']}`)  ",
             f"Candidates {m['candidates']}, built {m['built']}, passed the gauntlet {m['gauntlet_passed']}, "
             f"selected {m['selected']}.", "", "| Task | Category | Feature tests | Mutation | " +
             " | ".join(data["all_checks"]) + " |", "|---|---|---|---|" + "---|" * len(data["all_checks"])]
    for t in data["tasks"]:
        sc = t["scorecard"]
        marks = []
        for g in data["all_checks"]:
            c = t["checks"].get(g)
            marks.append("–" if not c else ("skip" if c["skipped"] else ("✔" if c["passed"] else "✘")))
        ms = f"{sc['mutation_score']:.2f}" if sc["mutation_score"] is not None else "–"
        lines.append(f"| `{sc['task_name']}` | {sc['category']} | {sc['f2p_count']} | {ms} | " + " | ".join(marks) + " |")
    lines += ["", "## Rejected", ""]
    lines += [f"- {r['id']} ({r['category']}): {r['title']} — {r['reason']}" for r in data["rejected"]] or ["None."]
    lines += ["", f"LLM requests {m['llm_requests']} ({m['cache_hits']} from cache)."]
    return "\n".join(lines) + "\n"


def build_report(run: Run, out_root: Path) -> list[Path]:
    data = collect(run, out_root)
    ev = out_root / "evidence"
    env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                      autoescape=select_autoescape(["html", "j2"]))
    env.filters["pct"] = lambda v: "–" if v is None else f"{v * 100:.0f}%"
    html = env.get_template("report.html.j2").render(d=data)
    return [write_json(ev / "summary.json", data), atomic_write(ev / "summary.md", to_markdown(data)),
            atomic_write(ev / "report.html", html)]
