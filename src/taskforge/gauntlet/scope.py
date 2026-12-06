"""G8: scope & safety rules (§7.2)."""
from __future__ import annotations

import re

from taskforge.models import CheckResult, FeatureCard
from taskforge.repo.edits import ALLOWED_PREFIX
from taskforge.stages.testgen import BANNED_IMPORTS, imported_modules
from taskforge.util import write_json

EXPLOIT_WORDS = re.compile(r"\b(exploit\w*|vulnerab\w*|CVE-\d+|shellcode|privilege escalation|"
                           r"injection attack|malware|backdoor|keylogger|bypass\w* (auth|security))\b", re.I)


def patch_paths(patch: str) -> list[str]:
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", patch, re.M) + re.findall(r"^--- a/(\S+)", patch, re.M)))


def check_scope(card: FeatureCard, instruction: str, patch: str, tests: str, ev_dir) -> CheckResult:
    paths = patch_paths(patch)
    outside = [p for p in paths if not p.startswith(ALLOWED_PREFIX)]
    bad_imports = sorted(imported_modules(tests) & BANNED_IMPORTS)
    words = sorted({m.group(0) for m in EXPLOIT_WORDS.finditer(card.model_dump_json() + instruction)})
    details = {"patch_paths": paths, "outside_allowed": outside, "kind": card.kind,
               "banned_test_imports": bad_imports, "exploit_words": words,
               "network": "none (every inner-loop run uses --network none; verifier network_mode = no-network)"}
    passed = not outside and card.kind in ("feature", "behavior_change") and not bad_imports and not words
    write_json(ev_dir / "scope.json", details)
    return CheckResult(id="G8", passed=passed, details=details, evidence_path=str(ev_dir / "scope.json"))
