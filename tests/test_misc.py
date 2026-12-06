from taskforge.gauntlet.docker_runner import pytest_failure_sections
from taskforge.repo.profiler import profile_sources, public_names
from taskforge.repo.upstream import changes_newer_than
from taskforge.stages.miner import accept_cards


def test_public_names_index():
    names = public_names({"a.py": "class Foo:\n    def bar(self, x, *, y=1): pass\ndef baz(q): pass\nX = 1\n"})
    assert {"Foo", "Foo.bar", "Foo.bar(x)", "Foo.bar(y)", "baz", "baz(q)", "X"} <= names


def test_profile_sources():
    rm = profile_sources({"src/click/a.py": '"""m"""\n__all__ = ["Foo"]\nclass Foo:\n    """Doc."""\n    def go(self): pass\n'},
                         {"tests/test_a.py": "import click\nfrom click.testing import CliRunner\n"})
    assert rm["modules"][0]["exports"] == ["Foo"]
    assert rm["modules"][0]["classes"][0]["methods"] == ["go(self)"]
    assert rm["tests"]["tests/test_a.py"] == ["click", "click.testing"]


def test_changes_newer_than():
    text = "## Version 8.6.0\n\n- new\n\n## Version 8.5.1\n\n- old\n"
    assert changes_newer_than(text, "8.5.1") == "## Version 8.6.0\n\n- new\n\n"


def test_failure_sections():
    log = "....F\n=== FAILURES ===\n___________ test_r1_a ___________\nassert 1 == 2\n___________ test_r2_b ___________\nboom\n"
    out = pytest_failure_sections(log, ["test_r2_b"])
    assert "boom" in out and "assert 1 == 2" not in out


def test_accept_cards_rules(card):
    import yaml
    from taskforge.config import CATALOG_PATH
    catalog = yaml.safe_load(CATALOG_PATH.read_text())
    a = card.model_copy(update={"behaviour_type": "interaction"})
    b = card.model_copy(update={"title": "Duration parameter type"})              # duplicate
    c = card.model_copy(update={"title": "Other", "target_files": ["src/click/nope.py"]})
    kept, dropped = accept_cards([a, b, c], [], catalog, {"C1"}, {"src/click/types.py"})
    assert len(kept) == 1 and kept[0].behaviour_type == "parse_validate" and len(dropped) == 2


def test_board_reads_only_complete_log_lines(tmp_path):
    from taskforge.board import read_events
    log = tmp_path / "pipeline.log"
    log.write_bytes(b'{"ts": "1", "event": "a"}\n{"ts": "2", "eve')  # second line still being written
    events, off = read_events(log, 0)
    assert [e["event"] for e in events] == ["a"] and off == 26
    with open(log, "ab") as f:
        f.write(b'nt": "b"}\n')
    events, off2 = read_events(log, off)
    assert [e["event"] for e in events] == ["b"] and off2 == log.stat().st_size
    assert read_events(tmp_path / "missing.log", 0) == ([], 0)
