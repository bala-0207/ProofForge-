import pytest

from taskforge.models import Edit, EditSet, NewFile
from taskforge.repo.edits import EditError, apply_editset


@pytest.fixture
def root(tmp_path):
    (tmp_path / "src/click").mkdir(parents=True)
    (tmp_path / "src/click/core.py").write_text("a = 1\nb = 2\nb = 2\n")
    return tmp_path


def test_zero_matches_is_error(root):
    with pytest.raises(EditError, match="found 0 times"):
        apply_editset(root, EditSet(edits=[Edit(path="src/click/core.py", search="zzz", replace="y")]))


def test_one_match_applies(root):
    apply_editset(root, EditSet(edits=[Edit(path="src/click/core.py", search="a = 1", replace="a = 5")]))
    assert (root / "src/click/core.py").read_text().startswith("a = 5\n")


def test_two_matches_is_error(root):
    with pytest.raises(EditError, match="found 2 times"):
        apply_editset(root, EditSet(edits=[Edit(path="src/click/core.py", search="b = 2", replace="b = 3")]))


def test_path_outside_src_click_rejected(root):
    with pytest.raises(EditError, match="not allowed"):
        apply_editset(root, EditSet(new_files=[NewFile(path="tests/test_x.py", content="x")]))
    with pytest.raises(EditError, match="not allowed"):
        apply_editset(root, EditSet(new_files=[NewFile(path="src/click/../../evil.py", content="x")]))


def test_new_file_created(root):
    apply_editset(root, EditSet(new_files=[NewFile(path="src/click/duration.py", content="X = 1\n")]))
    assert (root / "src/click/duration.py").read_text() == "X = 1\n"


def test_all_or_nothing(root):
    es = EditSet(edits=[Edit(path="src/click/core.py", search="a = 1", replace="a = 9"),
                        Edit(path="src/click/core.py", search="nope", replace="x")])
    with pytest.raises(EditError):
        apply_editset(root, es)
    assert (root / "src/click/core.py").read_text().startswith("a = 1\n")


def test_repair_builds_on_previous_attempt(root, monkeypatch):
    from types import SimpleNamespace

    from taskforge.repo.edits import git
    from taskforge.stages.implement import implement

    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD").stdout.strip()
    replies = [EditSet(edits=[Edit(path="src/click/core.py", search="a = 1", replace="a = 10")]),
               EditSet(edits=[Edit(path="src/click/core.py", search="a = 10", replace="a = 10\nc = 3")])]
    seen = []
    llm = SimpleNamespace(ask=lambda role, name, v, schema, **kw: (seen.append(v), replies.pop(0))[1])
    run = SimpleNamespace(llm=llm, repo_map={}, cfg=SimpleNamespace(repo=SimpleNamespace(src_dir="src/click", base_commit=base)),
                          sources_text=lambda paths, root=None: "worktree" if root else "base")
    card = SimpleNamespace(id="c", target_files=["src/click/core.py"])
    monkeypatch.setattr("taskforge.stages.implement.compact_map", lambda _: "")
    implement(run, card, "spec", root)
    patch, err, _ = implement(run, card, "spec", root, repair="missing c")
    assert err is None and "+a = 10" in patch and "+c = 3" in patch
    assert seen[1]["target_sources"] == "worktree"
    # A mis-copied search is retried at once with the apply error.
    replies += [EditSet(edits=[Edit(path="src/click/core.py", search="nope", replace="x")]),
                EditSet(edits=[Edit(path="src/click/core.py", search="c = 3", replace="c = 4")])]
    patch, err, _ = implement(run, card, "spec", root, repair="make c 4")
    assert err is None and "+c = 4" in patch and "did not apply" in seen[-1]["repair_section"]
