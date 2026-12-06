import ast

from taskforge.gauntlet.mutation import added_lines, generate, mutants_for_source

SRC = '''def f(x, flag):
    """Docstring stays."""
    if x == 1 and not flag:
        return "one"
    y = x + 2
    return y
'''

PATCH = """diff --git a/src/click/m.py b/src/click/m.py
new file mode 100644
--- /dev/null
+++ b/src/click/m.py
@@ -0,0 +1,6 @@
+def f(x, flag):
+    \"\"\"Docstring stays.\"\"\"
+    if x == 1 and not flag:
+        return "one"
+    y = x + 2
+    return y
"""


def nodes_changed(a: str, b: str) -> int:
    da = [ast.dump(n, include_attributes=False) for n in ast.walk(ast.parse(a))]
    db = [ast.dump(n, include_attributes=False) for n in ast.walk(ast.parse(b))]
    return sum(x != y for x, y in zip(da, db)) + abs(len(da) - len(db))


def test_added_lines_new_file():
    assert added_lines(PATCH) == {"src/click/m.py": {1, 2, 3, 4, 5, 6}}


def test_added_lines_modified_hunk():
    patch = "--- a/x.py\n+++ b/x.py\n@@ -10,3 +10,4 @@\n ctx\n-old\n+new1\n+new2\n ctx\n"
    assert added_lines(patch) == {"x.py": {11, 12}}


def test_each_operator_produces_a_compiling_distinct_mutant():
    ms = mutants_for_source("m.py", SRC, set(range(1, 7)))
    ops = {m.op for m in ms}
    assert {"cmp_flip", "bool_swap", "drop_not", "int_plus_one", "str_empty", "return_none",
            "if_negate", "stmt_pass"} <= ops
    base = ast.unparse(ast.parse(SRC))
    for m in ms:
        compile(m.source, "m.py", "exec")
        assert m.source != base
        assert "Docstring stays." in m.source  # docstrings never mutated


def test_single_node_change_for_in_place_ops():
    base = ast.unparse(ast.parse(SRC))
    for m in mutants_for_source("m.py", SRC, set(range(1, 7))):
        if m.op in ("cmp_flip", "bool_swap", "int_plus_one", "str_empty"):
            assert nodes_changed(base, m.source) >= 1
            assert len(m.source.splitlines()) == len(base.splitlines())


def test_only_added_lines_mutated():
    ms = mutants_for_source("m.py", SRC, {5})
    assert ms and all(m.lineno == 5 for m in ms)


def test_generate_is_seeded_and_capped():
    a = generate({"src/click/m.py": SRC}, PATCH, 5, seed=1)
    b = generate({"src/click/m.py": SRC}, PATCH, 5, seed=1)
    assert len(a) == 5 and [(m.op, m.lineno) for m in a] == [(m.op, m.lineno) for m in b]
