"""G3: AST mutation of patch-added lines only (§7.3, §23.3)."""
from __future__ import annotations

import ast
import copy
import random
import re
from dataclasses import dataclass

CMP_FLIP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt,
            ast.Gt: ast.LtE, ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In}
SIMPLE_STMTS = (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Return, ast.Raise)


@dataclass
class Mutant:
    path: str
    op: str
    lineno: int
    source: str


def added_lines(patch: str) -> dict[str, set[int]]:
    """New-file line numbers of '+' lines per file in a unified diff."""
    out: dict[str, set[int]] = {}
    cur: str | None = None
    line = 0
    for raw in patch.splitlines():
        if raw.startswith("+++ "):
            p = raw[4:].strip()
            cur = None if p == "/dev/null" else re.sub(r"^b/", "", p)
            if cur:
                out.setdefault(cur, set())
        elif raw.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
            line = int(m.group(1)) if m else 0
        elif cur is None or raw.startswith("--- ") or raw.startswith("diff "):
            continue
        elif raw.startswith("+"):
            out[cur].add(line)
            line += 1
        elif raw.startswith("-") or raw.startswith("\\"):
            continue
        else:
            line += 1
    return out


def _is_docstring(parent_body: list, node) -> bool:
    return (parent_body and parent_body[0] is node and isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str))


def _docstring_nodes(tree) -> set[int]:
    ids = set()
    for n in ast.walk(tree):
        body = getattr(n, "body", None)
        if isinstance(body, list) and body and _is_docstring(body, body[0]):
            ids.add(id(body[0]))
            ids.add(id(body[0].value))
    return ids


def applicable_ops(node, docstrings: set[int]) -> list[str]:
    ops = []
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in CMP_FLIP:
        ops.append("cmp_flip")
    if isinstance(node, ast.BoolOp):
        ops.append("bool_swap")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        ops.append("drop_not")
    if isinstance(node, ast.Constant) and id(node) not in docstrings:
        if isinstance(node.value, int) and not isinstance(node.value, bool):
            ops.append("int_plus_one")
        elif isinstance(node.value, str) and node.value:
            ops.append("str_empty")
    if isinstance(node, ast.Return) and node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None):
        ops.append("return_none")
    if isinstance(node, ast.If):
        ops.append("if_negate")
    if isinstance(node, SIMPLE_STMTS) and id(node) not in docstrings:
        ops.append("stmt_pass")
    return ops


def apply_op(node, op: str):
    """Returns the replacement node (may be the same object mutated in place)."""
    if op == "cmp_flip":
        node.ops = [CMP_FLIP[type(node.ops[0])]()]
    elif op == "bool_swap":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif op == "drop_not":
        return node.operand
    elif op == "int_plus_one":
        node.value = node.value + 1
    elif op == "str_empty":
        node.value = ""
    elif op == "return_none":
        node.value = ast.Constant(None)
    elif op == "if_negate":
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    elif op == "stmt_pass":
        return ast.Pass()
    return node


class _Replace(ast.NodeTransformer):
    def __init__(self, index: int, op: str):
        self.index, self.op, self.i = index, op, -1

    def visit(self, node):
        self.i += 1
        if self.i == self.index:
            return apply_op(node, self.op)
        return self.generic_visit(node)


def mutants_for_source(path: str, source: str, lines: set[int]) -> list[Mutant]:
    tree = ast.parse(source)
    base = ast.unparse(tree)
    docstrings = _docstring_nodes(tree)
    # Same pre-order as NodeTransformer.visit/generic_visit, so indexes line up.
    order: list = []

    def walk(n):
        order.append(n)
        for child in ast.iter_child_nodes(n):
            walk(child)
    walk(tree)
    out = []
    for idx, node in enumerate(order):
        if getattr(node, "lineno", None) not in lines:
            continue
        for op in applicable_ops(node, docstrings):
            t = _Replace(idx, op).visit(copy.deepcopy(tree))
            ast.fix_missing_locations(t)
            try:
                src = ast.unparse(t)
                compile(src, path, "exec")
            except (SyntaxError, ValueError, TypeError):
                continue
            if src != base:
                out.append(Mutant(path=path, op=op, lineno=node.lineno, source=src))
    return out


def generate(sources: dict[str, str], patch: str, n: int, seed: int) -> list[Mutant]:
    lines = added_lines(patch)
    pool = []
    for path, nums in sorted(lines.items()):
        if path.endswith(".py") and path in sources and nums:
            pool += mutants_for_source(path, sources[path], nums)
    rng = random.Random(seed)
    return sorted(rng.sample(pool, min(n, len(pool))), key=lambda m: (m.path, m.lineno, m.op))


def run_mutation(run, cid: str, pkg, patched: dict[str, str], patch: str, ev_dir):
    """Runs each mutant through the inner-loop oracle; G3 compares the chosen kill basis to the threshold."""
    from taskforge.models import CheckResult
    from taskforge.util import atomic_write, write_json

    g = run.cfg.gauntlet
    mutants = generate(patched, patch, g.mutants, run.seed)
    rows = []
    # Kill basis f2p: only the feature tests decide, so skip the full regression suite (baseline proves it stable).
    fast = g.kill_basis == "f2p"
    for i, m in enumerate(mutants, 1):
        mdir = ev_dir / "mutants" / f"m-{i:02d}"
        atomic_write(mdir / "src" / m.path, m.source)
        oc = run.docker.verify(pkg, mdir / "logs", mutant=(mdir / "src", m.path), timeout=g.mutant_timeout,
                               feature_only=fast)
        b = oc.breakdown or {}
        killed_any = oc.timeout or oc.reward is None or oc.reward < 1.0
        killed_f2p = oc.timeout or oc.reward is None or b.get("f2p_passed") != b.get("f2p_total")
        rows.append({"id": f"m-{i:02d}", "path": m.path, "line": m.lineno, "op": m.op,
                     "reward": oc.reward, "timeout": oc.timeout,
                     "killed_any": killed_any, "killed_f2p": killed_f2p})
        run.log.log("mutant", "G3", cid, **rows[-1])
    n = len(rows)
    rate_any = None if fast else (sum(r["killed_any"] for r in rows) / n if n else 0.0)
    rate_f2p = sum(r["killed_f2p"] for r in rows) / n if n else 0.0
    rate = rate_f2p if g.kill_basis == "f2p" else rate_any
    details = {"mutants": n, "kill_basis": g.kill_basis, "kill_rate": rate, "kill_rate_any": rate_any,
               "kill_rate_f2p": rate_f2p, "threshold": g.kill_threshold, "low_mutant_count": n < 6,
               "survivors": [r for r in rows if not r[f"killed_{g.kill_basis}"]], "rows": rows}
    res = CheckResult(id="G3", passed=n > 0 and rate >= g.kill_threshold, details=details,
                      evidence_path=str(ev_dir / "mutation.json"))
    write_json(ev_dir / "mutation.json", details)
    return res
