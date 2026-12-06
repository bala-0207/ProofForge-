"""Day-1 Harbor smoke test fixture (§30): a hand-written feature, packaged by the real packager.

Usage (WSL, venv active):  python tests/fixtures/smoke/make_smoke.py runs/smoke
Then run the two `harbor run` commands it prints. Never shipped in dataset/.
"""
import sys
from pathlib import Path

from taskforge.config import ROOT, load_config
from taskforge.gauntlet.docker_runner import DockerRunner
from taskforge.models import FeatureCard
from taskforge.repo.edits import ensure_worktree, make_patch, remove_worktree
from taskforge.stages.package import feature_test_name, package
from taskforge.util import read_json

HERE = Path(__file__).parent
FUNC = '''

def pluralize(count: int, word: str) -> str:
    """Return ``"<count> <word>"``, adding an ``s`` unless ``count`` is 1."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
'''

run_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/smoke")
cfg = load_config(ROOT / "configs" / "click.yaml")
card = FeatureCard(id="smoke-001", title="Smoke pluralize", category="C7", behaviour_type="developer_tooling",
                   kind="feature", user_story="smoke", target_files=["src/click/utils.py"],
                   new_public_names=["pluralize"], difficulty="L1", difficulty_explanation="smoke fixture",
                   why_realistic="smoke fixture")
wt = ensure_worktree(cfg.click_repo_path, run_dir / "smoke_worktree", cfg.repo.base_commit)
with open(wt / "src/click/utils.py", "a", encoding="utf-8", newline="") as f:
    f.write(FUNC)
patch = make_patch(wt)
remove_worktree(cfg.click_repo_path, wt)
tests = (HERE / "test_tf_smoke_pluralize.py").read_text()
p2p = read_json(run_dir / "baseline.json")["p2p"]
out = run_dir / "package"
pkg = package(cfg, card, (HERE / "instruction.md").read_text(), patch, tests, [], p2p, out)
ids, err = DockerRunner(cfg.image_tag).collect(pkg, feature_test_name(card))
assert ids, err
pkg = package(cfg, card, (HERE / "instruction.md").read_text(), patch, tests, ids, p2p, out)
print("f2p:", ids)
dr = DockerRunner(cfg.image_tag)
print("inner oracle:", dr.verify(pkg, run_dir / "inner_oracle").reward)
print("inner nop:   ", dr.verify(pkg, run_dir / "inner_nop", apply_solution=False).reward)
print(f"harbor run -p {out} -a nop    -k 1 -o {run_dir}/nop    --no-delete -y")
print(f"harbor run -p {out} -a oracle -k 1 -o {run_dir}/oracle --no-delete -y")
