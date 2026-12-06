"""S10: G9 variation + greedy max-min-distance selection → dataset/, evidence/, rejected/ (§6.8)."""
from __future__ import annotations

import shutil
from pathlib import Path

from taskforge.context import Run
from taskforge.gauntlet.run import gauntlet_status
from taskforge.gauntlet.scope import patch_paths
from taskforge.gauntlet.variation import distance, pair_metrics, pair_ok
from taskforge.models import CheckResult
from taskforge.stages.build import built_ok
from taskforge.stages.package import feature_test_name
from taskforge.util import atomic_write, read_json, write_json


class NotEnough(Exception):
    """Fewer than k candidates survived (exit code 4)."""


def _item(run: Run, cid: str) -> dict:
    card = run.card(cid)
    cdir = run.cand_dir(cid)
    patch = (cdir / "final" / "patch.diff").read_text(encoding="utf-8")
    mut = read_json(cdir / "gauntlet" / "mutation.json") or {}
    sec = read_json(cdir / "gauntlet" / "second_impl.json") or {}
    b = built_ok(run, cid)
    return {"id": cid, "task_name": b["task_name"], "category": card.category,
            "behaviour_type": card.behaviour_type, "files": set(patch_paths(patch)),
            "instruction": (cdir / "instruction.md").read_text(encoding="utf-8"),
            "tests": (cdir / "final" / feature_test_name(card)).read_text(encoding="utf-8"),
            "score": (mut.get("kill_rate") or 0.0, 1.0 if sec.get("reward") == 1.0 else 0.0,
                      b.get("requirements", 0))}


def choose(items: list[dict], k: int, v) -> tuple[list[dict], dict]:
    metrics = pair_metrics(items)

    def m(a, b):
        return metrics.get((a["id"], b["id"])) or metrics[(b["id"], a["id"])]

    pool = sorted(items, key=lambda i: i["score"], reverse=True)
    chosen: list[dict] = []
    while pool and len(chosen) < k:
        ok = [c for c in pool if c["category"] not in {x["category"] for x in chosen}
              and all(pair_ok(m(c, x), v) for x in chosen)]
        if not ok:
            break
        best = max(ok, key=lambda c: (min((distance(m(c, x)) for x in chosen), default=1.0), c["score"]))
        chosen.append(best)
        pool.remove(best)
    return chosen, metrics


def g9(chosen: list[dict], metrics: dict, v, k: int) -> CheckResult:
    def m(a, b):
        return metrics.get((a["id"], b["id"])) or metrics[(b["id"], a["id"])]
    pairs = {f"{a['task_name']} | {b['task_name']}": m(a, b)
             for i, a in enumerate(chosen) for b in chosen[i + 1:]}
    cats = [c["category"] for c in chosen]
    types = {c["behaviour_type"] for c in chosen}
    details = {"k": k, "selected": len(chosen), "categories": cats, "behaviour_types": sorted(types),
               "pairs": pairs, "thresholds": v.model_dump()}
    passed = (len(chosen) == k and len(set(cats)) == len(cats) and len(types) >= min(v.min_behaviour_types, k)
              and all(pair_ok(p, v) for p in pairs.values()))
    return CheckResult(id="G9", passed=passed, details=details, evidence_path="evidence/variation.json")


def select(run: Run, k: int, out_root: Path) -> dict:
    v = run.cfg.variation
    ids = run.candidate_ids()
    survivors = [cid for cid in ids if (gauntlet_status(run, cid) or {}).get("status") == "pass"]
    items = [_item(run, cid) for cid in survivors]
    chosen, metrics = choose(items, k, v)
    check = g9(chosen, metrics, v, k)

    dataset, evidence, rejected = out_root / "dataset", out_root / "evidence", out_root / "rejected"
    for d in (dataset, rejected):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    evidence.mkdir(parents=True, exist_ok=True)
    for old in evidence.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    write_json(evidence / "variation.json", check.model_dump())

    manifest = []
    for c in chosen:
        cdir = run.cand_dir(c["id"])
        shutil.copytree(cdir / "package", dataset / c["task_name"])
        shutil.copytree(cdir / "gauntlet", evidence / c["task_name"],
                        ignore=shutil.ignore_patterns("*.tmp"))
        write_json(evidence / c["task_name"] / "G9.json", check.model_dump())
        status = gauntlet_status(run, c["id"])
        manifest.append({"task": c["task_name"], "candidate": c["id"], "category": c["category"],
                         "behaviour_type": c["behaviour_type"], "base_commit": run.cfg.repo.base_commit,
                         "checks": status["checks"], "mutation_score": c["score"][0],
                         "second_impl_passed": bool(c["score"][1]), "requirements": c["score"][2]})
    write_json(dataset / "MANIFEST.json", {"base_commit": run.cfg.repo.base_commit,
                                           "base_tag": run.cfg.repo.base_tag, "tasks": manifest})

    chosen_ids = {c["id"] for c in chosen}
    for cid in ids:
        if cid not in chosen_ids:
            write_rejection(run, cid, rejected)
    result = {"selected": [c["task_name"] for c in chosen], "survivors": len(survivors),
              "candidates": len(ids), "G9": check.passed}
    run.log.info(f"S10 select: {len(chosen)}/{k} selected from {len(survivors)} survivors", stage="S10")
    if len(chosen) < k:
        raise NotEnough(f"only {len(chosen)} of {k} tasks could be selected ({len(survivors)} survivors)")
    return result


def rejection_reason(run: Run, cid: str) -> tuple[str, str | None]:
    cdir = run.cand_dir(cid)
    state = (read_json(cdir / "state.json") or {}).get("stages", {})
    build = state.get("build")
    if not build:
        return "not built", None
    if build["status"] != "ok":
        return f"build failed: {build.get('reason')}", None
    g = gauntlet_status(run, cid)
    if not g:
        return "gauntlet not run", None
    if g["status"] == "fail":
        res = state.get(g["failed_check"], {}).get("result", {})
        return f"failed {g['failed_check']}", res.get("evidence_path")
    return "passed every check but was not selected (variation constraints or k reached)", None


def write_rejection(run: Run, cid: str, rejected: Path) -> None:
    cdir = run.cand_dir(cid)
    out = rejected / cid
    out.mkdir(parents=True, exist_ok=True)
    reason, evidence = rejection_reason(run, cid)
    card = read_json(cdir / "card.json") or {}
    lines = [f"# {cid}: {card.get('title', '')}", "", f"**Category:** {card.get('category')}  ",
             f"**Reason:** {reason}", ""]
    build = (read_json(cdir / "state.json") or {}).get("stages", {}).get("build") or {}
    for h in build.get("history", []):
        lines.append(f"- attempt {h['attempt']}: {h.get('failure') or 'ok'}")
    atomic_write(out / "REASON.md", "\n".join(lines) + "\n")
    for f in ("card.json", "instruction.md"):
        if (cdir / f).exists():
            shutil.copy(cdir / f, out / f)
    if evidence and Path(evidence).is_file():
        shutil.copy(evidence, out / Path(evidence).name)
    write_json(out / "reason.json", {"candidate": cid, "reason": reason, "title": card.get("title"),
                                     "category": card.get("category")})
