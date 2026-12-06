"""S6: black-box test author. Sees the spec and public signatures only, never the patch (§6.5)."""
from __future__ import annotations

import ast
import re

from taskforge.context import Run
from taskforge.models import TestFile
from taskforge.repo.profiler import public_api_text

TEST_NAME = re.compile(r"^test_r(\d+)_\w+$")
BANNED_IMPORTS = {"socket", "urllib", "requests", "http", "subprocess", "httpx", "aiohttp"}


def find_test_functions(source: str) -> list[ast.FunctionDef]:
    tree = ast.parse(source)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            out.append(node)
    return out


def imported_modules(source: str) -> set[str]:
    mods = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    return mods


def static_problems(source: str, n_requirements: int) -> list[str]:
    """Rules from §6.5 that can be checked without running anything."""
    try:
        funcs = find_test_functions(source)
    except SyntaxError as e:
        return [f"the module does not parse: {e}"]
    problems = []
    if not 4 <= len(funcs) <= 40:
        problems.append(f"there are {len(funcs)} tests; write between 4 and 40")
    covered = set()
    for f in funcs:
        m = TEST_NAME.match(f.name)
        if not m:
            problems.append(f"test {f.name} is not named test_r<k>_<description>")
        elif not 1 <= int(m.group(1)) <= n_requirements:
            problems.append(f"test {f.name} refers to R{m.group(1)}, which does not exist")
        else:
            covered.add(int(m.group(1)))
    missing = sorted(set(range(1, n_requirements + 1)) - covered)
    if missing:
        problems.append("requirements without a test: " + ", ".join(f"R{k}" for k in missing))
    bad = imported_modules(source) & BANNED_IMPORTS
    if bad:
        problems.append(f"forbidden imports (no network or subprocess): {sorted(bad)}")
    if re.search(r"\btime\.sleep\b|\brandom\.", source):
        problems.append("no sleeps or randomness")
    return problems


def write_tests(run: Run, cid: str, instruction: str, n_requirements: int,
                repair: str = "", previous: str = "", retry_static: bool = True) -> tuple[str, list[str]]:
    style = "\n".join(run.base_source(run.cfg.repo.style_example).splitlines()[:60])
    tf = run.llm.ask("gen", "testgen", {
        "instruction": instruction,
        "public_api": public_api_text(run.repo_map),
        "style_example": style,
        # The previous module is shown so a repair fixes it instead of writing new, different mistakes.
        "repair_section": (f"Your previous test module:\n```python\n{previous}```\nIt had problems:\n{repair}\n"
                           "Return the whole corrected module: keep the tests that were right." if repair else ""),
    }, TestFile, candidate=cid, stage="S6")
    content = tf.content if tf.content.endswith("\n") else tf.content + "\n"
    problems = static_problems(content, n_requirements)
    if problems and retry_static:  # static rule breaks are mechanical: retry once, don't spend a repair attempt
        return write_tests(run, cid, instruction, n_requirements, repair="\n".join(problems),
                           previous=content, retry_static=False)
    return content, problems


def function_source(source: str, names: list[str]) -> str:
    out = []
    for f in find_test_functions(source):
        if f.name in names:
            out.append(ast.get_source_segment(source, f) or "")
    return "\n\n".join(out)
