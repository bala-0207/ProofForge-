"""G7: spec lint & requirement traceability (§7.2)."""
from __future__ import annotations

import ast
import re

from taskforge.models import CheckResult, Spec
from taskforge.stages.testgen import TEST_NAME, find_test_functions
from taskforge.util import write_json

BANNED_WORDS = ["appropriate", "etc.", "gracefully", "as needed", "and so on", "reasonable", "properly"]
LEAK_PATTERNS = [r"/tests\b", r"\bhidden test", r"\btest suite\b", r"fail_to_pass", r"pass_to_pass",
                 r"reference (solution|implementation)", r"\bgrader\b", r"\bpytest\b", r"\btaskforge\b"]


def click_names_used(tests: str) -> set[str]:
    """Names a test takes from click: `from click... import X` and `click.X` attributes."""
    names = set()
    for node in ast.walk(ast.parse(tests)):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "click":
            names |= {a.name for a in node.names}
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
              and node.value.id == "click"):
            names.add(node.attr)
    return names


def base_names(repo_map: dict) -> set[str]:
    out = set()
    for m in repo_map["modules"]:
        out |= set(m["exports"]) | {c["name"] for c in m["classes"]}
        out |= {f["sig"].split("(")[0] for f in m["functions"]}
        out.add(m["path"].split("/")[-1].removesuffix(".py"))  # submodules: click.testing, ...
    return out


def check_spec_lint(spec: Spec, instruction: str, tests: str, repo_map: dict, ev_dir) -> CheckResult:
    req_ids = {int(r.id[1:]) for r in spec.requirements}
    funcs = [f.name for f in find_test_functions(tests)]
    covered, unmapped = set(), []
    for name in funcs:
        m = TEST_NAME.match(name)
        if m and int(m.group(1)) in req_ids:
            covered.add(int(m.group(1)))
        else:
            unmapped.append(name)
    low = instruction.lower()
    banned = [w for w in BANNED_WORDS if re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", low)]
    leaks = [p for p in LEAK_PATTERNS if re.search(p, instruction, re.I)]
    known = base_names(repo_map)
    undocumented = sorted(n for n in click_names_used(tests) if n not in known and n not in instruction)
    details = {"requirements": sorted(f"R{k}" for k in req_ids),
               "uncovered": sorted(f"R{k}" for k in req_ids - covered), "unmapped_tests": unmapped,
               "banned_words": banned, "leaks": leaks, "undocumented_names": undocumented,
               "tests_per_requirement": {f"R{k}": sum(1 for n in funcs if n.startswith(f"test_r{k}_"))
                                         for k in sorted(req_ids)}}
    passed = not (details["uncovered"] or unmapped or banned or leaks or undocumented)
    write_json(ev_dir / "spec_lint.json", details)
    return CheckResult(id="G7", passed=passed, details=details, evidence_path=str(ev_dir / "spec_lint.json"))
