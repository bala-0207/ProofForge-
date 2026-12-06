"""`taskforge doctor`: environment checks (§28). Each line OK / WARN / FAIL with a fix hint."""
from __future__ import annotations

import json
import shutil
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from taskforge.config import ROOT, ConfigError, ModelRole, load_config
from taskforge.util import sh


def _key_check(role: ModelRole) -> tuple[str, str]:
    if not role.configured:
        return "FAIL", f"set {role.base_url_env} and {role.model_env} in .env"
    if role.key_env and not role.api_key:
        return "FAIL", f"set {role.key_env} in .env"
    host = urlparse(role.base_url).netloc
    try:
        if host == "openrouter.ai":
            # Free: validates the key without spending one of the 50 daily :free requests.
            req = urllib.request.Request(role.base_url.rstrip("/") + "/key",
                                         headers={"Authorization": f"Bearer {role.api_key}"})
            data = json.load(urllib.request.urlopen(req, timeout=30)).get("data", {})
            free = data.get("free_model_daily_requests") or {}
            extra = f", free requests left today: {free.get('remaining')}/{free.get('limit')}" if free else ""
            return "OK", f"{role.model} (key valid{extra})"
        from openai import OpenAI
        OpenAI(base_url=role.base_url, api_key=role.api_key, max_retries=0, timeout=60).chat.completions.create(
            model=role.model, messages=[{"role": "user", "content": "Say OK"}], max_tokens=1)
        return "OK", role.model
    except Exception as e:
        return "FAIL", f"{role.model}: {str(e)[:160]}"


def run_doctor(config_path: Path) -> int:
    rows: list[tuple[str, str, str]] = []

    def add(name, status, msg):
        rows.append((name, status, msg))

    p = sh(["docker", "info", "--format", "{{.ServerVersion}}"])
    add("Docker daemon", "OK" if p.returncode == 0 else "FAIL",
        p.stdout.strip() if p.returncode == 0 else "start Docker Desktop (WSL integration on)")
    if p.returncode == 0:
        p = sh(["docker", "run", "--rm", "hello-world"], timeout=300)
        add("Docker can run", "OK" if p.returncode == 0 else "FAIL",
            "hello-world ran" if p.returncode == 0 else p.stderr.strip()[-160:])
    p = sh(["git", "--version"])
    add("git", "OK" if p.returncode == 0 else "FAIL", p.stdout.strip() or "install git")
    if shutil.which("harbor"):
        v = sh(["harbor", "--version"]).stdout.strip()
        add("Harbor", "OK" if v.startswith("0.25") else "FAIL", v or "unknown version")
    else:
        add("Harbor", "FAIL", 'pip install "harbor==0.25.*" in the active venv')
    ok_py = sys.version_info >= (3, 12)
    add("Python", "OK" if ok_py else "FAIL", sys.version.split()[0] + ("" if ok_py else " (need >= 3.12)"))
    cfg = None
    try:
        cfg = load_config(config_path)
        add("Config", "OK", f"{config_path} (base {cfg.repo.base_tag} {cfg.repo.base_commit[:12]})")
    except ConfigError as e:
        add("Config", "FAIL", str(e)[:200])
    if cfg:
        try:
            repo = cfg.click_repo_path
            r = sh(["git", "-C", str(repo), "rev-parse", "--verify", f"{cfg.repo.base_commit}^{{commit}}"])
            add("Click clone", "OK" if r.returncode == 0 else "FAIL",
                str(repo) if r.returncode == 0 else f"{repo}: commit not found (git fetch --tags)")
        except ConfigError as e:
            add("Click clone", "FAIL", str(e))
        for name, role in (("Gen key", cfg.models.gen), ("Second key", cfg.models.second)):
            add(name, *_key_check(role))
        fb = cfg.models.fallback
        if fb and fb.configured and fb.api_key:  # keyed provider (AI Studio): optional, so FAIL shows as WARN
            status, msg = _key_check(fb)
            add("Fallback", "OK" if status == "OK" else "WARN", msg)
        elif fb and fb.configured:  # local Ollama, no key
            try:
                urllib.request.urlopen(fb.base_url.rstrip("/") + "/models", timeout=10)
                add("Fallback", "OK", fb.model)
            except Exception as e:
                add("Fallback", "WARN", f"unreachable: {str(e)[:120]}")
        else:
            add("Fallback", "OK", "skipped (not configured)")
    tracked = sh(["git", "-C", str(ROOT), "ls-files", ".env"]).stdout.strip()
    add(".env safety", "FAIL" if tracked else "OK", "git rm --cached .env" if tracked else ".env not tracked")
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    add("Disk", "OK" if free_gb >= 10 else "WARN", f"{free_gb:.0f} GB free")

    width = max(len(r[0]) for r in rows)
    for name, status, msg in rows:
        print(f"{name.ljust(width)}  {status:<4}  {msg}")
    return 1 if any(s == "FAIL" for _, s, _ in rows) else 0
