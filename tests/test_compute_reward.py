import json
import subprocess
import sys

from conftest import TEMPLATES

F2P = ["tests/test_tf_x.py::test_r1_a", "tests/test_tf_x.py::test_r1_b",
       "tests/test_tf_x.py::test_r2_c", "tests/test_tf_x.py::test_r3_d"]
P2P = ["tests/test_basic.py::test_one", "tests/test_basic.py::test_two"]


def run(tmp_path, results):
    (tmp_path / "f2p.json").write_text(json.dumps(F2P))
    (tmp_path / "p2p.json").write_text(json.dumps(P2P))
    if results is not None:
        (tmp_path / "results.json").write_text(json.dumps(results))
    p = subprocess.run([sys.executable, str(TEMPLATES / "compute_reward.py"),
                        "--results", str(tmp_path / "results.json"), "--f2p", str(tmp_path / "f2p.json"),
                        "--p2p", str(tmp_path / "p2p.json"), "--reward-out", str(tmp_path / "reward.txt"),
                        "--breakdown-out", str(tmp_path / "breakdown.json")])
    return p.returncode


def all_passed():
    return {t: "passed" for t in F2P + P2P}


def test_all_pass_gives_one(tmp_path):
    assert run(tmp_path, all_passed()) == 0
    assert float((tmp_path / "reward.txt").read_text()) == 1.0


def test_one_p2p_failure_gives_zero(tmp_path):
    r = all_passed() | {P2P[0]: "failed"}
    run(tmp_path, r)
    assert float((tmp_path / "reward.txt").read_text()) == 0.0
    assert json.loads((tmp_path / "breakdown.json").read_text())["p2p_failed_count"] == 1


def test_partial_f2p_share(tmp_path):
    r = all_passed() | {F2P[3]: "failed"}
    run(tmp_path, r)
    assert float((tmp_path / "reward.txt").read_text()) == 0.75


def test_missing_results_exits_1_without_reward(tmp_path):
    assert run(tmp_path, None) == 1
    assert not (tmp_path / "reward.txt").exists()


def test_missing_test_counts_as_failed(tmp_path):
    r = all_passed()
    del r[F2P[0]]
    run(tmp_path, r)
    assert float((tmp_path / "reward.txt").read_text()) == 0.75


def test_per_requirement_breakdown(tmp_path):
    r = all_passed() | {F2P[1]: "failed"}
    run(tmp_path, r)
    b = json.loads((tmp_path / "breakdown.json").read_text())
    assert b["per_requirement"] == {"R1": [1, 2], "R2": [1, 1], "R3": [1, 1]}
