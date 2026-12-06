"""S5: search/replace edits → patch in a host worktree (§6.4). Also used by the second implementer."""
from __future__ import annotations

from pathlib import Path

from taskforge.context import Run
from taskforge.models import EditSet, FeatureCard
from taskforge.repo.edits import EditError, apply_editset, make_patch, reset_worktree
from taskforge.repo.profiler import compact_map


def implement(run: Run, card: FeatureCard, instruction: str, worktree: Path, repair: str = "",
              role: str = "gen", stage: str = "S5",
              retry_apply: bool = True) -> tuple[str | None, str | None, EditSet]:
    """Returns (patch, error, editset). Exactly one of patch/error is set."""
    paths = [*card.target_files, f"{run.cfg.repo.src_dir}/__init__.py"]
    if not repair:
        reset_worktree(worktree, run.cfg.repo.base_commit)
    # A repair builds on the previous attempt: rewriting from base kept dropping earlier fixes.
    es = run.llm.ask(role, "implement", {
        "instruction": instruction,
        "repo_map": compact_map(run.repo_map),
        "target_sources": run.sources_text(paths, root=worktree if repair else None),
        "repair_section": (f"Your previous attempt failed:\n{repair}\nThe source below already contains "
                           "your previous edits. Give only the further edits that fix this, copying each "
                           "search from that source." if repair else ""),
    }, EditSet, candidate=card.id, stage=stage)
    try:
        apply_editset(worktree, es)
    except EditError as e:
        if retry_apply:  # a mis-copied search is mechanical: retry once (§23.1), don't spend a repair attempt
            return implement(run, card, instruction, worktree,
                             repair=f"{repair}\nYour edits did not apply:\n{e}".strip(),
                             role=role, stage=stage, retry_apply=False)
        return None, str(e), es
    patch = make_patch(worktree)
    if not patch.strip():
        return None, "the edits produced no change to the repository", es
    return patch, None, es
