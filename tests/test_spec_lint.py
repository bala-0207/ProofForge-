from taskforge.gauntlet.spec_lint import check_spec_lint
from taskforge.models import Example, Requirement, Spec
from taskforge.stages.testgen import static_problems

REPO_MAP = {"modules": [{"path": "src/click/__init__.py", "exports": ["Command", "option"], "classes": [],
                         "functions": []}]}


def spec():
    return Spec(title="Duration", background="b",
                requirements=[Requirement(id=f"R{i}", text="t") for i in (1, 2, 3)],
                public_api=["class Duration(ParamType)"],
                examples=[Example(description="d", code="c", expected_output="o")] * 2, constraints=[])


TESTS = """
from click import Command
def test_r1_a():
    from click import Duration
def test_r2_b(): pass
def test_r3_c(): pass
def test_r3_d(): pass
"""


def test_clean_spec_passes(tmp_path):
    r = check_spec_lint(spec(), "Use Duration to parse values.", TESTS, REPO_MAP, tmp_path)
    assert r.passed, r.details


def test_missing_requirement_coverage_fails(tmp_path):
    tests = TESTS.replace("def test_r2_b(): pass\n", "")
    r = check_spec_lint(spec(), "Use Duration.", tests, REPO_MAP, tmp_path)
    assert not r.passed and r.details["uncovered"] == ["R2"]


def test_banned_word_fails(tmp_path):
    r = check_spec_lint(spec(), "Handle errors gracefully with Duration.", TESTS, REPO_MAP, tmp_path)
    assert not r.passed and r.details["banned_words"] == ["gracefully"]


def test_test_name_without_requirement_fails(tmp_path):
    r = check_spec_lint(spec(), "Duration.", TESTS + "def test_misc(): pass\n", REPO_MAP, tmp_path)
    assert not r.passed and r.details["unmapped_tests"] == ["test_misc"]


def test_undocumented_new_name_fails(tmp_path):
    r = check_spec_lint(spec(), "A new parameter type.", TESTS, REPO_MAP, tmp_path)
    assert not r.passed and r.details["undocumented_names"] == ["Duration"]


def test_leak_of_tests_fails(tmp_path):
    r = check_spec_lint(spec(), "Duration. The hidden tests in /tests check this.", TESTS, REPO_MAP, tmp_path)
    assert not r.passed and r.details["leaks"]


def test_static_problems_counts_and_names():
    assert static_problems(TESTS, 3) == []
    probs = static_problems("import subprocess\ndef test_x(): pass\n", 2)
    assert any("between 4 and 40" in p for p in probs)
    assert any("subprocess" in p for p in probs)


def test_write_tests_retries_static_problems_once(monkeypatch):
    from types import SimpleNamespace

    from taskforge.models import TestFile
    from taskforge.stages.testgen import write_tests

    replies = [TestFile(content="def test_bad_name():\n    pass\n"), TestFile(content=TESTS)]
    seen = []
    llm = SimpleNamespace(ask=lambda role, name, v, schema, **kw: (seen.append(v), replies.pop(0))[1])
    run = SimpleNamespace(llm=llm, repo_map={}, base_source=lambda p: "",
                          cfg=SimpleNamespace(repo=SimpleNamespace(style_example="x")))
    monkeypatch.setattr("taskforge.stages.testgen.public_api_text", lambda _: "")
    content, problems = write_tests(run, "c", "spec", 3)
    assert problems == [] and content == TESTS and "test_bad_name" in seen[1]["repair_section"]
