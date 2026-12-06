"""S1: deterministic AST repo map of click at the base commit (§6.1)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from taskforge.util import sh


def git_show(repo: Path, commit: str, path: str) -> str:
    return sh(["git", "-C", str(repo), "show", f"{commit}:{path}"], check=True).stdout


def git_ls(repo: Path, commit: str, prefix: str) -> list[str]:
    out = sh(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit, prefix], check=True).stdout
    return [p for p in out.splitlines() if p.endswith(".py")]


def read_tree(root: Path, prefix: str) -> dict[str, str]:
    """All .py files under root/prefix of a plain checkout (used for upstream and worktrees)."""
    base = Path(root)
    return {p.relative_to(base).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted((base / prefix).rglob("*.py"))}


def _sig(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns else ""
    return f"{fn.name}({ast.unparse(fn.args)}){ret}"


def _doc(node) -> str:
    d = ast.get_docstring(node) or ""
    return d.strip().splitlines()[0][:100] if d.strip() else ""


def _public(name: str) -> bool:
    return not name.startswith("_") or name == "__init__"


def profile_module(path: str, source: str) -> dict:
    tree = ast.parse(source)
    mod = {"path": path, "lines": source.count("\n") + 1, "exports": [], "classes": [], "functions": []}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__"
                                                 for t in node.targets):
            try:
                mod["exports"] = list(ast.literal_eval(node.value))
            except ValueError:
                pass
        elif isinstance(node, ast.ImportFrom) and path.endswith("__init__.py"):
            mod["exports"] += [a.asname or a.name for a in node.names if _public(a.asname or a.name)]
        elif isinstance(node, ast.ClassDef) and _public(node.name):
            mod["classes"].append({
                "name": node.name, "bases": [ast.unparse(b) for b in node.bases], "doc": _doc(node),
                "methods": [_sig(m) for m in node.body
                            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(m.name)],
            })
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(node.name):
            mod["functions"].append({"sig": _sig(node), "doc": _doc(node)})
    return mod


def profile_sources(src: dict[str, str], tests: dict[str, str]) -> dict:
    modules = [profile_module(p, s) for p, s in sorted(src.items())]
    test_map = {}
    for p, s in sorted(tests.items()):
        mods = sorted(set(re.findall(r"^\s*(?:from|import)\s+(click[\w.]*)", s, re.M)))
        test_map[p] = mods
    return {"modules": modules, "tests": test_map}


def profile(repo: Path, commit: str, src_dir: str, tests_dir: str) -> dict:
    src = {p: git_show(repo, commit, p) for p in git_ls(repo, commit, src_dir)}
    tests = {p: git_show(repo, commit, p) for p in git_ls(repo, commit, tests_dir)}
    return profile_sources(src, tests)


def compact_map(repo_map: dict, with_docs: bool = True) -> str:
    out = []
    for m in repo_map["modules"]:
        out.append(f"{m['path']} ({m['lines']} lines)")
        for c in m["classes"]:
            bases = f"({', '.join(c['bases'])})" if c["bases"] else ""
            out.append(f"  class {c['name']}{bases}" + (f"  # {c['doc']}" if with_docs and c["doc"] else ""))
            out += [f"    def {s}" for s in c["methods"]]
        for f in m["functions"]:
            out.append(f"  def {f['sig']}" + (f"  # {f['doc']}" if with_docs and f["doc"] else ""))
    return "\n".join(out)


def public_api_text(repo_map: dict) -> str:
    """Signatures only: what the black-box test author may see."""
    return compact_map(repo_map, with_docs=False)


def public_names(sources: dict[str, str]) -> set[str]:
    """Name index for novelty: Name, Class.method, func(param), Class.method(param)."""
    names: set[str] = set()

    def add_fn(prefix: str, fn) -> None:
        names.add(prefix)
        a = fn.args
        for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs]:
            if arg.arg not in ("self", "cls") and not arg.arg.startswith("_"):
                names.add(f"{prefix}({arg.arg})")

    for path, src in sources.items():
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                add_fn(node.name, node)
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                names.add(node.name)
                for m in node.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(m.name):
                        add_fn(f"{node.name}.{m.name}", m)
                    elif isinstance(m, (ast.Assign, ast.AnnAssign)):
                        for t in (m.targets if isinstance(m, ast.Assign) else [m.target]):
                            if isinstance(t, ast.Name) and not t.id.startswith("_"):
                                names.add(f"{node.name}.{t.id}")
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and not t.id.startswith("_") and t.id != "__all__":
                        names.add(t.id)
    return names
