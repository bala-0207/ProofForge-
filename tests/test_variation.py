from types import SimpleNamespace

from taskforge.gauntlet.variation import cosine, jaccard, pair_metrics, test_identifiers, tfidf_vectors
from taskforge.select import choose

V = SimpleNamespace(max_file_jaccard=0.5, max_text_cosine=0.45, max_test_overlap=0.3)


def test_jaccard():
    assert jaccard({"a", "b"}, {"b", "c"}) == 1 / 3
    assert jaccard(set(), set()) == 0.0


def test_cosine_identical_and_disjoint():
    v = tfidf_vectors(["duration parse minutes hours", "duration parse minutes hours", "zebra quilt yonder"])
    assert abs(cosine(v[0], v[1]) - 1.0) < 1e-9
    assert cosine(v[0], v[2]) == 0.0


def test_identifier_overlap_ignores_common_names():
    ids = test_identifiers("from click.testing import CliRunner\ndef test_r1_x():\n    Duration(seconds)\n")
    assert "Duration" in ids and "CliRunner" not in ids


def item(i, cat, files, text, tests, score=0.5):
    return {"id": i, "task_name": i, "category": cat, "behaviour_type": cat, "files": set(files),
            "instruction": text, "tests": tests, "score": (score, 0, 3)}


def test_selector_respects_constraints():
    items = [item("a", "C1", ["src/click/types.py"], "duration parsing hours", "def t(): Duration()", 0.9),
             item("b", "C1", ["src/click/core.py"], "aliases command lookup", "def t(): aliases()", 0.8),
             item("c", "C2", ["src/click/types.py"], "duration parsing hours", "def t(): Duration()", 0.7),
             item("d", "C3", ["src/click/formatting.py"], "help envvar column", "def t(): envvar()", 0.6)]
    chosen, metrics = choose(items, 3, V)
    ids = [c["id"] for c in chosen]
    assert ids[0] == "a"               # best score first
    assert "b" not in ids              # same category as a
    assert "c" not in ids              # same files + same text as a
    assert "d" in ids
    assert set(metrics) == set(pair_metrics(items))
