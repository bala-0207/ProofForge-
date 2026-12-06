import subprocess

from taskforge.gauntlet import docker_runner
from taskforge.gauntlet.docker_runner import DockerRunner


def test_verify_command_is_offline_and_readonly(tmp_path, monkeypatch):
    seen = []

    def fake_sh(cmd, **kw):
        seen.append(cmd)
        out = tmp_path / "out"
        (out / "reward.txt").write_text("1.0\n")
        (out / "breakdown.json").write_text('{"f2p_passed": 2, "f2p_total": 2, "p2p_failed_count": 0}')
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(docker_runner, "sh", fake_sh)
    pkg = tmp_path / "pkg"
    oc = DockerRunner("img:tag").verify(pkg, tmp_path / "out")
    cmd = seen[0]
    assert cmd[:3] == ["docker", "run", "--rm"] and cmd[cmd.index("--network") + 1] == "none"
    mounts = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-v"]
    assert any(m.endswith(":/tests:ro") for m in mounts) and any(m.endswith(":/solution:ro") for m in mounts)
    assert "bash /solution/solve.sh && bash /tests/test.sh" in cmd[-1]
    assert oc.reward == 1.0 and oc.f2p_all_passed


def test_nop_does_not_mount_solution(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(docker_runner, "sh", lambda cmd, **kw: seen.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
    oc = DockerRunner("img").verify(tmp_path / "pkg", tmp_path / "out", apply_solution=False)
    assert not any(":/solution" in a for a in seen[0]) and oc.reward is None


def test_image_tag_tracks_dockerfile(cfg):
    assert cfg.image_tag.startswith(f"taskforge/click:{cfg.repo.base_commit[:12]}-")
