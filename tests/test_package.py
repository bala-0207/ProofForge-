import os
import tomllib

from taskforge.stages.package import embedded_patch, package, validate_package

PATCH = """diff --git a/src/click/types.py b/src/click/types.py
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -1,2 +1,3 @@
 import os
+X = 1
 import sys
"""


def build(cfg, card, tmp_path):
    return package(cfg, card, "# Duration\n", PATCH, "def test_r1_a(): pass\n",
                   ["tests/test_tf_x.py::test_r1_a"], ["tests/test_basic.py::test_one"], tmp_path / "pkg")


def test_solve_sh_patch_equals_patch_diff(cfg, card, tmp_path):
    pkg = build(cfg, card, tmp_path)
    assert embedded_patch((pkg / "solution/solve.sh").read_text()) == (pkg / "solution/patch.diff").read_text()


def test_shell_files_lf_shebang_executable(cfg, card, tmp_path):
    pkg = build(cfg, card, tmp_path)
    for f in ("solution/solve.sh", "tests/test.sh"):
        data = (pkg / f).read_bytes()
        assert b"\r" not in data and data.startswith(b"#!")
        if os.name == "posix" and "/mnt/" not in str(pkg):
            assert os.access(pkg / f, os.X_OK)


def test_task_toml_has_base_commit_and_parses(cfg, card, tmp_path):
    pkg = build(cfg, card, tmp_path)
    toml = tomllib.loads((pkg / "task.toml").read_text())
    assert toml["metadata"]["base_commit"] == cfg.repo.base_commit and len(cfg.repo.base_commit) == 40
    assert toml["metadata"]["author_name"] == "COGNIFORCE"
    assert toml["verifier"]["network_mode"] == "no-network"
    validate_package(pkg, cfg.repo.base_commit)


def test_package_layout(cfg, card, tmp_path):
    pkg = build(cfg, card, tmp_path)
    for f in ("instruction.md", "environment/Dockerfile", "tests/fail_to_pass.json", "tests/pass_to_pass.json",
              "tests/feature/test_tf_duration_parameter_type.py", "tests/tf_results_plugin.py",
              "tests/compute_reward.py"):
        assert (pkg / f).exists(), f
    assert cfg.repo.base_commit in (pkg / "environment/Dockerfile").read_text()
