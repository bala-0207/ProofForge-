"""Loads configs/click.yaml + .env into validated settings."""
from __future__ import annotations

import os
import re
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = ROOT / "prompts"
CATALOG_PATH = ROOT / "catalog" / "click_categories.yaml"
TEMPLATES_DIR = Path(__file__).resolve().parent / "task_templates"


class ConfigError(Exception):
    """Bad usage or configuration (exit code 2)."""


class Team(BaseModel):
    author_name: str
    author_email: str


class Repo(BaseModel):
    name: str
    url: str
    base_tag: str
    base_commit: str
    license: str
    src_dir: str = "src/click"
    tests_dir: str = "tests"
    changes_file: str = "CHANGES.md"
    style_example: str = "tests/test_options.py"

    @field_validator("base_commit")
    @classmethod
    def _sha40(cls, v: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{40}", v):
            raise ValueError("base_commit must be 40 lowercase hex characters")
        return v

    @property
    def sha12(self) -> str:
        return self.base_commit[:12]


class Runtime(BaseModel):
    python_image: str
    test_requirements: list[str]


class Generation(BaseModel):
    candidates: int = 15
    final_k: int = 5
    max_repair: int = 3
    max_spec_revisions: int = 1
    max_context_chars: int = 120000
    temperature_gen: float = 0.2
    temperature_judge: float = 0.0
    max_tokens: int = 16384


class Gauntlet(BaseModel):
    mutants: int = 12
    kill_threshold: float = 0.8
    kill_basis: str = "f2p"
    flake_runs: int = 3
    second_impl_policy: str = "report"
    max_p2p_excluded: int = 5
    run_timeout: int = 900
    mutant_timeout: int = 300


class Variation(BaseModel):
    max_file_jaccard: float = 0.5
    max_text_cosine: float = 0.45
    max_test_overlap: float = 0.3
    min_behaviour_types: int = 4


class ModelRole(BaseModel):
    base_url_env: str
    key_env: str = ""
    model_env: str
    json_mode: bool = False
    model_override: str | None = None  # set from --model-* flags

    @property
    def base_url(self) -> str:
        return os.environ.get(self.base_url_env, "")

    @property
    def api_key(self) -> str:
        return os.environ.get(self.key_env, "") if self.key_env else "ollama"

    @property
    def model(self) -> str:
        return self.model_override or os.environ.get(self.model_env, "")

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)


class Models(BaseModel):
    gen: ModelRole
    second: ModelRole
    fallback: ModelRole | None = None


class Config(BaseModel):
    team: Team
    repo: Repo
    runtime: Runtime
    generation: Generation = Generation()
    gauntlet: Gauntlet = Gauntlet()
    variation: Variation = Variation()
    models: Models

    @property
    def image_tag(self) -> str:
        # Dockerfile hash in the tag: a changed template never reuses a stale image.
        from taskforge.gauntlet.docker_runner import dockerfile_text
        from taskforge.util import sha256
        return f"taskforge/click:{self.repo.sha12}-{sha256(dockerfile_text(self))[:8]}"

    @property
    def click_repo_path(self) -> Path:
        p = os.environ.get("CLICK_REPO_PATH", "")
        if p:
            return Path(p)
        # Judges' container: no .env, so keep a private clone inside the (git-ignored) runs/ folder.
        clone = ROOT / "runs" / "_click"
        if not (clone / ".git").exists():
            import subprocess
            r = subprocess.run(["git", "clone", "-q", self.repo.url, str(clone)], cwd=ROOT,
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise ConfigError(f"CLICK_REPO_PATH unset and cloning {self.repo.url} failed: {r.stderr[-300:]}")
        return clone


def load_config(path: str | Path) -> Config:
    load_dotenv(ROOT / ".env")
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return Config.model_validate(data)
    except FileNotFoundError as e:
        raise ConfigError(f"config not found: {path}") from e
    except (ValidationError, yaml.YAMLError) as e:
        raise ConfigError(f"invalid config {path}: {e}") from e


def load_catalog() -> dict:
    return yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
