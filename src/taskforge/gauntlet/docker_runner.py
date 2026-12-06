"""Inner-loop Docker runs: always --rm --network none, same test.sh as Harbor (§7.1, §22)."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from taskforge.config import TEMPLATES_DIR, Config
from taskforge.util import sh

# Bind-mounted outputs are written by root; make them deletable by the host user.
OPEN_UP = "; chmod -R a+rwX {d} 2>/dev/null; true"


@dataclass
class Outcome:
    reward: float | None
    breakdown: dict | None = None
    timeout: bool = False
    stdout: str = ""
    log_dir: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def f2p_all_passed(self) -> bool:
        b = self.breakdown or {}
        return bool(b) and b.get("f2p_total", 0) > 0 and b.get("f2p_passed") == b.get("f2p_total")

    def to_dict(self) -> dict:
        return {"reward": self.reward, "timeout": self.timeout, "breakdown": self.breakdown,
                "log_dir": self.log_dir, **self.extra}


def render(name: str, **ctx) -> str:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), keep_trailing_newline=True,
                      undefined=StrictUndefined, autoescape=False)
    env.filters["toml"] = lambda v: json.dumps(v, ensure_ascii=False)
    return env.get_template(name).render(**ctx)


def dockerfile_text(cfg: Config) -> str:
    return render("Dockerfile.j2", python_image=cfg.runtime.python_image, repo_url=cfg.repo.url,
                  base_commit=cfg.repo.base_commit,
                  test_requirements=" ".join(cfg.runtime.test_requirements))


class DockerRunner:
    def __init__(self, image: str, run_timeout: int = 900):
        self.image = image
        self.run_timeout = run_timeout

    # ---- plumbing -----------------------------------------------------------
    def run(self, mounts: list[tuple[Path, str, bool]], script: str, env: dict[str, str] | None = None,
            timeout: int | None = None) -> tuple[int | None, str]:
        """Returns (exit code or None on timeout, combined output)."""
        name = f"tf-{uuid.uuid4().hex[:12]}"
        cmd = ["docker", "run", "--rm", "--name", name, "--network", "none"]
        for host, ctr, ro in mounts:
            cmd += ["-v", f"{Path(host).resolve()}:{ctr}{':ro' if ro else ''}"]
        for k, v in (env or {}).items():
            cmd += ["-e", f"{k}={v}"]
        cmd += [self.image, "bash", "-c", script]
        try:
            p = sh(cmd, timeout=timeout or self.run_timeout)
            return p.returncode, (p.stdout + p.stderr)[-20000:]
        except subprocess.TimeoutExpired:
            sh(["docker", "kill", name])
            return None, "timeout"

    def image_exists(self) -> bool:
        return sh(["docker", "image", "inspect", self.image]).returncode == 0

    def build(self, dockerfile: str, force: bool = False, timeout: int = 1800) -> None:
        if self.image_exists() and not force:
            return
        with tempfile.TemporaryDirectory() as d:
            Path(d, "Dockerfile").write_text(dockerfile, encoding="utf-8", newline="\n")
            sh(["docker", "build", "-t", self.image, d], timeout=timeout, check=True)

    def head(self) -> str:
        code, out = self.run([], "git -C /app rev-parse HEAD", timeout=120)
        return out.strip().splitlines()[-1] if code == 0 and out.strip() else ""

    # ---- runs ---------------------------------------------------------------
    def baseline(self, out: Path) -> tuple[dict, int | None]:
        out = _fresh(out)
        script = ("cd /app && python -m pytest tests/ -p tf_results_plugin -p no:cacheprovider -q "
                  "> /out/pytest.log 2>&1; echo $? > /out/exit_code" + OPEN_UP.format(d="/out"))
        code, _ = self.run([(TEMPLATES_DIR, "/tf", True), (out, "/out", False)], script,
                           env={"TF_RESULTS": "/out/results.json", "PYTHONPATH": "/tf"})
        exit_file = out / "exit_code"
        exit_code = int(exit_file.read_text().strip()) if exit_file.exists() else None
        results = json.loads((out / "results.json").read_text()) if (out / "results.json").exists() else {}
        return results, (None if code is None else exit_code)

    def verify(self, pkg: Path, out: Path, solution: Path | None = None, mutant: tuple[Path, str] | None = None,
               apply_solution: bool = True, timeout: int | None = None, feature_only: bool = False) -> Outcome:
        """Oracle (apply_solution) or nop run of tests/test.sh; reward read from /logs/verifier.
        feature_only runs a copy of test.sh limited to the feature tests (empty p2p list); the shipped file
        is untouched."""
        out = _fresh(out)
        mounts = [(pkg / "tests", "/tests", True), (out, "/logs/verifier", False)]
        steps = []
        if apply_solution:
            mounts.append((solution or pkg / "solution", "/solution", True))
            steps.append("bash /solution/solve.sh")
        if mutant:
            mounts.append((mutant[0], "/mutant", True))
            steps.append(f"cp /mutant/{mutant[1]} /app/{mutant[1]}")
        if feature_only:
            steps.append("echo '[]' > /tmp/p2p.json && sed -e 's#pytest tests/ #pytest tests/test_tf_*.py #' "
                         "-e 's#/tests/pass_to_pass.json#/tmp/p2p.json#' /tests/test.sh > /tmp/test.sh "
                         "&& bash /tmp/test.sh")
        else:
            steps.append("bash /tests/test.sh")
        script = "(" + " && ".join(steps) + ")" + OPEN_UP.format(d="/logs/verifier")
        code, output = self.run(mounts, script, timeout=timeout)
        return read_outcome(out, timeout=code is None, stdout=output)

    def collect(self, pkg: Path, test_file: str) -> tuple[list[str], str]:
        """Node IDs of the feature tests on the patched repo; ([], error) on collection failure."""
        script = (f"bash /solution/solve.sh >/dev/null && cp /tests/feature/test_*.py tests/ "
                  f"&& python -m pytest tests/{test_file} --collect-only -q -p no:cacheprovider")
        code, out = self.run([(pkg / "solution", "/solution", True), (pkg / "tests", "/tests", True)],
                             script, timeout=300)
        ids = [line.strip() for line in out.splitlines() if "::" in line and line.startswith("tests/")]
        if code != 0 or not ids:
            return [], out[-6000:]
        return ids, ""


def read_outcome(out: Path, timeout: bool = False, stdout: str = "") -> Outcome:
    reward = None
    rf = out / "reward.txt"
    if rf.exists():
        try:
            reward = float(rf.read_text().strip())
        except ValueError:
            reward = None
    bf = out / "breakdown.json"
    breakdown = json.loads(bf.read_text()) if bf.exists() else None
    return Outcome(reward=reward, breakdown=breakdown, timeout=timeout, stdout=stdout[-6000:],
                   log_dir=str(out))


def _fresh(path: Path) -> Path:
    path = Path(path)
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)
    return path


def pytest_failure_sections(log_text: str, names: list[str], max_chars: int = 4000) -> str:
    """Extract the pytest -q FAILURES blocks for the given test function names."""
    import re
    parts = re.split(r"\n_{3,} (.+?) _{3,}\n", log_text)
    # parts = [preamble, title1, body1, title2, body2, ...]
    picked = []
    for title, body in zip(parts[1::2], parts[2::2]):
        if any(n in title for n in names):
            picked.append(f"___ {title} ___\n{body.strip()[:max_chars]}")
    return "\n\n".join(picked)[: max_chars * 3]
