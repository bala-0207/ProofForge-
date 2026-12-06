"""G5: (a) AST name scan against click main HEAD and (b) an LLM judge (§7.2)."""
from __future__ import annotations

import re
from pathlib import Path

from taskforge.models import CheckResult, FeatureCard, NoveltyVerdict
from taskforge.repo.profiler import public_names, read_tree
from taskforge.util import write_json

STOP = {"the", "and", "for", "with", "from", "into", "add", "new", "option", "options", "click",
        "support", "command", "commands", "value", "values", "parameter", "parameters", "a", "an", "to", "of"}


def title_keywords(title: str, k: int = 3) -> list[str]:
    words = [w for w in re.findall(r"[a-zA-Z_]{4,}", title.lower()) if w not in STOP]
    return list(dict.fromkeys(words))[:k]


def grep_hits(sources: dict[str, str], terms: list[str], per_term: int = 8) -> str:
    out = []
    for term in terms:
        hits = []
        for path, src in sources.items():
            for i, line in enumerate(src.splitlines(), 1):
                if re.search(rf"\b{re.escape(term)}\b", line, re.I):
                    hits.append(f"{path}:{i}: {line.strip()[:160]}")
                    if len(hits) >= per_term:
                        break
            if len(hits) >= per_term:
                break
        out.append(f"[{term}] " + ("\n  ".join(hits) if hits else "no hits"))
    return "\n".join(out)


def leaf(name: str) -> str:
    """Option.__init__(aliases) -> aliases ; Duration -> Duration."""
    m = re.search(r"\((\w+)\)$", name)
    return m.group(1) if m else name.split(".")[-1]


def check_novelty(run, card: FeatureCard, instruction: str, base: dict[str, str], patched: dict[str, str],
                  ev_dir: Path) -> CheckResult:
    upstream_dir = run.run_dir / "upstream"
    up_sources = read_tree(upstream_dir, run.cfg.repo.src_dir)
    up_names = set(run.upstream["public_names"])
    new_names = sorted(public_names(patched) - public_names(base))
    clashes = sorted(n for n in new_names if n in up_names)
    terms = list(dict.fromkeys([leaf(n) for n in new_names if not leaf(n).startswith("__")]
                               + title_keywords(card.title)))[:12]
    related = "\n\n".join(f"=== {p} ===\n{up_sources[p]}" for p in card.target_files if p in up_sources)
    verdict = run.llm.ask("gen", "novelty", {
        "card": card.model_dump_json(indent=2), "instruction": instruction,
        "upstream_sources": related[: run.cfg.generation.max_context_chars],
        "grep_hits": grep_hits(up_sources, terms), "base_tag": run.cfg.repo.base_tag,
        "changes": run.upstream["changes_newer"][:20000] or "(no newer entries)",
    }, NoveltyVerdict, judge=True, candidate=card.id, stage="G5")
    details = {"upstream_head": run.upstream["head"], "new_public_names": new_names,
               "name_clashes": clashes, "judge": verdict.model_dump()}
    write_json(ev_dir / "novelty.json", details)
    return CheckResult(id="G5", passed=not clashes and verdict.verdict == "novel", details=details,
                       evidence_path=str(ev_dir / "novelty.json"))
