"""S2: shallow clone of click main for novelty checks (§6.1b)."""
from __future__ import annotations

import re
from pathlib import Path

from taskforge.config import Config
from taskforge.repo.profiler import public_names, read_tree
from taskforge.util import sh, write_json


def changes_newer_than(changes: str, base_tag: str) -> str:
    """Changelog text above the '## Version <base_tag>' heading (click uses CHANGES.md)."""
    m = re.search(rf"^#+\s*Version {re.escape(base_tag)}\b", changes, re.M)
    return changes[: m.start()] if m else changes[:20000]


def fetch_upstream(cfg: Config, run_dir: Path, ref: str = "main") -> dict:
    dest = run_dir / "upstream"
    if not (dest / ".git").exists():
        sh(["git", "clone", "-q", "--depth", "1", "--branch", ref, cfg.repo.url, str(dest)],
           timeout=600, check=True)
    head = sh(["git", "-C", str(dest), "rev-parse", "HEAD"], check=True).stdout.strip()
    sources = read_tree(dest, cfg.repo.src_dir)
    changes_path = dest / cfg.repo.changes_file
    changes = changes_path.read_text(encoding="utf-8") if changes_path.exists() else ""
    index = {
        "ref": ref, "head": head,
        "public_names": sorted(public_names(sources)),
        "changes_headings": re.findall(r"^#{1,3}\s+(.+)$", changes, re.M)[:40],
        "changes_newer": changes_newer_than(changes, cfg.repo.base_tag),
    }
    write_json(run_dir / "upstream_index.json", index)
    return index
