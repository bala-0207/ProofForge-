"""S8: render the Harbor task folder (§5, §6.7)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from taskforge import __version__
from taskforge.config import TEMPLATES_DIR, Config, load_catalog
from taskforge.gauntlet.docker_runner import dockerfile_text, render
from taskforge.models import FeatureCard
from taskforge.util import atomic_write, slugify

PATCH_MARKER = "TASKFORGE_PATCH_EOF"


class PackageError(Exception):
    pass


def task_name(card: FeatureCard) -> str:
    return f"click-{card.category.lower()}-{slugify(card.title)}"


def feature_test_name(card: FeatureCard) -> str:
    # "tf_" prefix: never overwrite one of click's own test modules when copied into /app/tests.
    return f"test_tf_{slugify(card.title).replace('-', '_')}.py"


def embedded_patch(solve_sh: str) -> str:
    lines = solve_sh.split("\n")
    start = next(i for i, l in enumerate(lines) if l.endswith(f"<<'{PATCH_MARKER}'"))
    end = lines.index(PATCH_MARKER, start + 1)
    return "\n".join(lines[start + 1:end]) + "\n"


def package(cfg: Config, card: FeatureCard, instruction: str, patch: str, tests: str,
            f2p: list[str], p2p: list[str], out: Path) -> Path:
    if PATCH_MARKER in patch:
        raise PackageError("patch contains the heredoc marker")
    if not patch.endswith("\n"):
        patch += "\n"
    if out.exists():
        shutil.rmtree(out)
    cat = load_catalog()["categories"][card.category]
    files = {
        "instruction.md": instruction,
        "task.toml": render(
            "task.toml.j2", author_name=cfg.team.author_name, author_email=cfg.team.author_email,
            tags=["click", "python", card.category, cat["name"], card.behaviour_type],
            difficulty=card.difficulty, difficulty_explanation=card.difficulty_explanation,
            repo_url=cfg.repo.url.removesuffix(".git"), repo_name=cfg.repo.name,
            base_commit=cfg.repo.base_commit, base_tag=cfg.repo.base_tag, license=cfg.repo.license,
            generator=f"taskforge {__version__}", task_id=card.id),
        "environment/Dockerfile": dockerfile_text(cfg),
        "solution/patch.diff": patch,
        "solution/solve.sh": render("solve.sh.j2", patch=patch.rstrip("\n")),
        "tests/test.sh": render("test.sh.j2", base_commit=cfg.repo.base_commit),
        "tests/fail_to_pass.json": json.dumps(f2p, indent=2) + "\n",
        "tests/pass_to_pass.json": json.dumps(p2p, indent=2) + "\n",
        f"tests/feature/{feature_test_name(card)}": tests,
        "tests/tf_results_plugin.py": (TEMPLATES_DIR / "tf_results_plugin.py").read_text(encoding="utf-8"),
        "tests/compute_reward.py": (TEMPLATES_DIR / "compute_reward.py").read_text(encoding="utf-8"),
    }
    for rel, text in files.items():
        atomic_write(out / rel, text)
    for sh_file in ("solution/solve.sh", "tests/test.sh"):
        os.chmod(out / sh_file, 0o755)
    validate_package(out, cfg.repo.base_commit)
    return out


def validate_package(pkg: Path, base_commit: str) -> None:
    solve = (pkg / "solution/solve.sh").read_bytes()
    if embedded_patch(solve.decode()) != (pkg / "solution/patch.diff").read_text(encoding="utf-8"):
        raise PackageError("solve.sh embedded patch differs from patch.diff")
    for sh_file in ("solution/solve.sh", "tests/test.sh"):
        data = (pkg / sh_file).read_bytes()
        if b"\r" in data:
            raise PackageError(f"{sh_file} has CRLF line endings")
        if not data.startswith(b"#!"):
            raise PackageError(f"{sh_file} has no shebang")
    if f'base_commit = "{base_commit}"' not in (pkg / "task.toml").read_text(encoding="utf-8"):
        raise PackageError("task.toml lacks the 40-char base_commit")
