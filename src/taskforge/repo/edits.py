"""Search/replace edit applier + host git worktrees (§6.4, §20.4)."""
from __future__ import annotations

from pathlib import Path, PurePosixPath

from taskforge.models import EditSet
from taskforge.util import sh

ALLOWED_PREFIX = "src/click/"


class EditError(Exception):
    """An edit could not be applied; the message is written for the model to act on."""


def safe_path(path: str) -> str:
    s = path.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    p = PurePosixPath(s)
    if p.is_absolute() or ".." in p.parts or not s.startswith(ALLOWED_PREFIX):
        raise EditError(f"path '{path}' is not allowed: only files under {ALLOWED_PREFIX} may change")
    return s


def apply_editset(root: Path, es: EditSet) -> list[str]:
    """All-or-nothing: either every edit applies or no file is touched."""
    root = Path(root)
    pending: dict[str, str] = {}
    errors: list[str] = []
    for i, e in enumerate(es.edits, 1):
        try:
            rel = safe_path(e.path)
        except EditError as err:
            errors.append(f"edit {i}: {err}")
            continue
        f = root / rel
        if rel not in pending:
            if not f.exists():
                errors.append(f"edit {i}: file {rel} does not exist (use new_files to create files)")
                continue
            with open(f, encoding="utf-8", newline="") as fh:
                pending[rel] = fh.read()
        text = pending[rel]
        if not e.search:
            errors.append(f"edit {i} ({rel}): search text is empty")
            continue
        n = text.count(e.search)
        if n != 1:
            errors.append(f"edit {i} ({rel}): search text found {n} times; it must match exactly once. "
                          "Copy it exactly from the current source and add surrounding lines to make it unique."
                          f"\nSearch text was:\n{e.search[:600]}")
            continue
        pending[rel] = text.replace(e.search, e.replace, 1)
    for i, nf in enumerate(es.new_files, 1):
        try:
            rel = safe_path(nf.path)
        except EditError as err:
            errors.append(f"new file {i}: {err}")
            continue
        if (root / rel).exists() or rel in pending:
            errors.append(f"new file {i}: {rel} already exists; edit it with a search/replace edit instead")
            continue
        pending[rel] = nf.content
    if errors:
        raise EditError("\n".join(errors))
    if not pending:
        raise EditError("the edit set is empty: no change was made")
    for rel, text in pending.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        with open(root / rel, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    return sorted(pending)


def git(path: Path, *args: str, check: bool = True):
    return sh(["git", "-C", str(path), *args], check=check)


def ensure_worktree(repo: Path, path: Path, commit: str) -> Path:
    path = Path(path)
    if (path / ".git").exists():
        reset_worktree(path, commit)
    else:
        git(repo, "worktree", "prune", check=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        git(repo, "worktree", "add", "--force", "--detach", str(path), commit)
    # Worktrees on /mnt/c (DrvFS) report every file as 0777: ignore modes or every diff is noise.
    git(path, "config", "core.fileMode", "false")
    return path


def reset_worktree(path: Path, commit: str) -> None:
    git(path, "reset", "-q", "--hard", commit)
    git(path, "clean", "-fdq")


def remove_worktree(repo: Path, path: Path) -> None:
    if Path(path).exists():
        git(repo, "worktree", "remove", "--force", str(path), check=False)
    git(repo, "worktree", "prune", check=False)


def make_patch(path: Path) -> str:
    git(path, "add", "-N", "--", ALLOWED_PREFIX)  # new files must appear in the diff
    return git(path, "diff", "--no-color").stdout
