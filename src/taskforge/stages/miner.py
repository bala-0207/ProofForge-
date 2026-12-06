"""S3: FeatureCards across the catalogue categories (§6.2)."""
from __future__ import annotations

import json

from taskforge.config import load_catalog
from taskforge.context import Run
from taskforge.models import CardList, FeatureCard
from taskforge.repo.profiler import compact_map
from taskforge.util import write_json

MAX_ROUNDS = 3


def _norm(title: str) -> str:
    return " ".join(title.lower().split())


def accept_cards(new: list[FeatureCard], existing: list[FeatureCard], catalog: dict,
                 categories: set[str], src_files: set[str]) -> tuple[list[FeatureCard], list[str]]:
    """Deterministic post-filter of model cards. Returns (kept, reasons for dropped)."""
    cap = catalog["rules"]["max_cards_per_category"]
    kept, dropped = [], []
    titles = {_norm(c.title) for c in existing}
    per_cat: dict[str, int] = {}
    for c in existing:
        per_cat[c.category] = per_cat.get(c.category, 0) + 1
    for c in new:
        c = c.model_copy()
        c.target_files = [t.replace("\\", "/").lstrip("./") for t in c.target_files]
        if c.category not in categories:
            dropped.append(f"{c.title}: category {c.category} not requested")
        elif per_cat.get(c.category, 0) >= cap:
            dropped.append(f"{c.title}: category {c.category} already has {cap} cards")
        elif _norm(c.title) in titles:
            dropped.append(f"{c.title}: duplicate title")
        elif not all(t in src_files for t in c.target_files):
            dropped.append(f"{c.title}: unknown target files {c.target_files}")
        else:
            # Behaviour type is a property of the category (variation axis), not a model choice.
            c.behaviour_type = catalog["categories"][c.category]["behaviour_type"]
            kept.append(c)
            titles.add(_norm(c.title))
            per_cat[c.category] = per_cat.get(c.category, 0) + 1
    return kept, dropped


def mine(run: Run, count: int, categories: str = "all") -> list[FeatureCard]:
    catalog = load_catalog()
    cats = set(catalog["categories"]) if categories == "all" else {c.strip().upper() for c in categories.split(",")}
    src_files = {m["path"] for m in run.repo_map["modules"]}
    path = run.run_dir / "cards.json"
    cards: list[FeatureCard] = run.cards() if path.exists() else []
    dropped_all: list[str] = []
    for _ in range(MAX_ROUNDS):
        if len(cards) >= count:
            break
        want = count - len(cards)
        reply = run.llm.ask("gen", "miner", {
            "base_commit": run.cfg.repo.base_commit,
            "repo_map": compact_map(run.repo_map),
            "catalog": "\n".join(f"{k}: {v['name']} (behaviour type {v['behaviour_type']}) - {v['hint']}"
                                 for k, v in catalog["categories"].items() if k in cats),
            "upstream_names": ", ".join(n for n in run.upstream["public_names"] if "(" not in n),
            "changes_headings": "\n".join(run.upstream["changes_headings"]),
            "existing_cards": json.dumps([{"title": c.title, "category": c.category} for c in cards]) or "[]",
            "count": str(want),
        }, CardList, stage="S3")
        kept, dropped = accept_cards(reply.cards, cards, catalog, cats, src_files)
        dropped_all += dropped
        for c in kept[:want]:
            c.id = f"cand-{len(cards) + 1:03d}"
            cards.append(c)
        write_json(path, {"cards": [c.model_dump() for c in cards], "dropped": dropped_all})
    for c in cards:
        cdir = run.cand_dir(c.id)
        cdir.mkdir(parents=True, exist_ok=True)
        write_json(cdir / "card.json", c.model_dump())
    run.log.info(f"S3 mine: {len(cards)} cards ({len(dropped_all)} dropped by rules)", stage="S3")
    return cards
