import os
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src" / "taskforge" / "task_templates"


@pytest.fixture
def cfg(monkeypatch):
    from taskforge.config import load_config
    monkeypatch.setenv("GEN_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("GEN_MODEL", "gen-model")
    monkeypatch.setenv("SECOND_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("SECOND_MODEL", "second-model")
    return load_config(ROOT / "configs" / "click.yaml")


@pytest.fixture
def card():
    from taskforge.models import FeatureCard
    return FeatureCard(id="cand-001", title="Duration parameter type", category="C1",
                       behaviour_type="parse_validate", kind="feature",
                       user_story="As a CLI author I want durations.", target_files=["src/click/types.py"],
                       new_public_names=["Duration"], difficulty="L2",
                       difficulty_explanation="new ParamType", why_realistic="common need")

collect_ignore = ["fixtures"]  # smoke fixture tests target the patched click, not taskforge
