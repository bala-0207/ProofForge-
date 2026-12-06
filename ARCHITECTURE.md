# TaskForge — Architecture & End-to-End Build Plan
Innodata AI Hackathon · Track 1: Coding Task Factory · Repo: pallets/click · Harbor 0.25.x

Legend: [AI] = Claude writes/does it · [MANUAL] = you do it · [VERIFY] = confirm on Day 1, not yet proven

---

## 0. One-paragraph summary

TaskForge is a command-line pipeline. It takes a local clone of `pallets/click` at a pinned release commit and automatically produces feature-development tasks in Harbor 0.25.x format. Every task contains:
- a self-contained `instruction.md` with numbered requirements
- a reference implementation as a patch
- hidden feature tests (fail_to_pass) and the repo's own regression tests (pass_to_pass)
- a Dockerfile pinned to the base commit
- `task.toml` with `base_commit`

Every candidate task goes through a "Gauntlet" of automated checks:
- Harbor nop → 0.0 and Harbor oracle → 1.0
- mutation testing
- flakiness re-runs
- upstream novelty
- second-implementer fairness
- scope rules
- variation

Only survivors ship. The final dataset is the 5 most diverse passing tasks. Everything is reproducible with one command, including a replay mode that re-runs from cached model responses with no API keys.

---

## 1. Requirements traceability (guideline → how TaskForge satisfies it)

| Guideline requirement | Where satisfied |
|---|---|
| Automated factory, not hand-crafted tasks | §4 pipeline; `taskforge run-all` |
| New features / behaviour changes only, no bug fixes | Miner `kind` field + Scope check G8 |
| Start from a real commit where all tests pass | `taskforge baseline` (G0) |
| 5 distinct, substantively different tasks | Variation check G9 + selector §6.8 |
| Each task runs with click's own language, deps and pytest | Dockerfile §5.3, test.sh §5.5 |
| 40-char `base_commit` in task.toml | §5.2, validated by G0 |
| Features must not exist upstream | Novelty check G5 |
| instruction.md is the only file the agent sees | Spec rules §6.3 |
| solution/ = code patch | §5.4 (`patch.diff` + `solve.sh`) |
| tests/fail_to_pass.json, tests/pass_to_pass.json | §5.5 |
| nop = 0.0, oracle = 1.0 (exact commands) | G1, G2 use the official commands |
| Reward formula (regression fail → 0; else share of passing feature tests; null = crash) | `compute_reward.py` §5.7 |
| Validation evidence: logs, metrics, failures, manual fixes, mutation | `evidence/`, `rejected/`, `MANUAL_FIXES.md`, G3 |
| Technical explanation (design, assumptions, reuse, models, variation) | `TECHNICAL.md` §18 |
| Walkthrough demo video | §13 |
| No exploit tasks, no network or credentials in tests | G8 + `--network none` |
| Declare all tools and models | `TECHNICAL.md` "Models & tools" |
| Judges re-run in standardized Docker; automation beats manual fixes | §9 (pipeline Docker image + replay mode) |

---

## 2. Tech stack

| Part | Choice | Why |
|---|---|---|
| Pipeline language | Python 3.12 | Matches click; simple |
| Pipeline CLI | `click` (yes, the target library) | Reliable; nice demo touch |
| Data models | `pydantic` v2 | Validates every model output against a schema |
| Templates | `jinja2` | Task files, HTML report |
| Config | YAML (`pyyaml`) | `configs/click.yaml` |
| LLM client | `openai` Python SDK pointed at OpenAI-compatible endpoints | One client for Gemini / OpenRouter / Ollama |
| Containers | Docker (inner-loop checks) + Harbor 0.25.x (official nop/oracle) | Speed + official compliance |
| Mutation | Own AST mutator (stdlib `ast`) | No extra dependency; mutates only patch-added lines |
| Similarity | Pure-Python TF-IDF cosine | No heavy ML dependency |
| Host OS | Windows + WSL2 Ubuntu 24.04 | Bash scripts and Docker paths behave like Linux |

### Model roles (all configurable by flag)

| Role | Default provider | Flag |
|---|---|---|
| Generator (miner, spec, implementer, test author, adjudicator) | Gemini free tier | `--model-gen` |
| Second implementer (must be a different family) | OpenRouter `:free` model | `--model-second` |
| Fallback | Ollama local | `--model-fallback` |

Endpoints, set in `.env`. All three base URLs are [VERIFY]:
- `GEN_BASE_URL` (Gemini's OpenAI-compatible endpoint)
- `SECOND_BASE_URL=https://openrouter.ai/api/v1`
- `FALLBACK_BASE_URL=http://localhost:11434/v1`

Free-model notes:
- Gemini free tier: limits are per project, daily quota resets at midnight Pacific. Free-tier prompts may be used to improve Google products (fine here: click is public code). Check which models are free on the AI Studio rate-limit page on Day 1.
- OpenRouter `:free` models are $0 but rate limited, and individual free models get retired. Check the live free list on Day 1.
- Ollama is fully local and always free, but slower and weaker. Fallback only.

---

## 3. Repository layout (the project you submit)

```
taskforge/
├── README.md                 # setup + one-command run
├── ARCHITECTURE.md           # this file
├── TECHNICAL.md              # required technical explanation
├── MANUAL_FIXES.md           # every human edit to outputs (target: none)
├── pyproject.toml
├── Makefile                  # make doctor | demo | live | report | test
├── Dockerfile.pipeline       # judges' standardized run
├── .env.example              # keys + endpoints (no secrets)
├── .gitattributes            # *.sh text eol=lf  (critical on Windows)
├── .gitignore                # .env, runs/, __pycache__
├── configs/
│   └── click.yaml            # repo URL, base_commit, python version, test deps, thresholds
├── catalog/
│   └── click_categories.yaml # feature categories + behaviour types (variation axes)
├── prompts/                  # versioned prompt files (miner.md, spec.md, implement.md, ...)
├── src/taskforge/
│   ├── cli.py
│   ├── config.py
│   ├── models.py             # pydantic schemas (FeatureCard, Spec, EditSet, TestFile, Evidence)
│   ├── llm/        client.py  cache.py  throttle.py
│   ├── repo/       baseline.py  profiler.py  upstream.py  edits.py
│   ├── stages/     miner.py  spec.py  implement.py  testgen.py  package.py
│   ├── gauntlet/   docker_runner.py  harbor_checks.py  mutation.py  flake.py
│   │               novelty.py  second_impl.py  scope.py  variation.py  spec_lint.py
│   ├── select.py
│   ├── report/     build.py  templates/report.html.j2
│   └── task_templates/  Dockerfile.j2  task.toml.j2  instruction.md.j2  solve.sh.j2
│                        test.sh.j2  tf_results_plugin.py  compute_reward.py
├── cache/llm/                # committed replay cache (sha256-keyed JSON)
├── dataset/                  # FINAL 5 task packages + MANIFEST.json
├── evidence/                 # per-task logs, scorecards, harbor outputs
├── rejected/                 # rejected candidates + reason (failure cases)
└── tests/                    # unit tests for the pipeline itself
```

---

## 4. Pipeline overview

```
[click clone @ base_commit]
   │
   ▼
S0 Baseline ── build image, run full suite 3x, record pass_to_pass ── fail → STOP
   │
S1 Profiler ── AST repo map: modules, public API, signatures, test layout
   │
S2 Upstream ── shallow clone click main HEAD + CHANGES.rst (for novelty)
   │
S3 Miner ───── N FeatureCards across catalog categories (LLM)
   │
   ├── per candidate ─────────────────────────────────────────────┐
   │ S4 Spec Writer      instruction.md with R1..Rn (LLM)         │
   │ S5 Implementer      search/replace edits → patch (LLM)       │  sees spec + source
   │ S6 Test Author      pytest file, test_rK_* names (LLM)       │  sees spec ONLY (black box)
   │ S7 Repair loop      run in Docker, feed failures back,       │
   │                     up to --max-repair                       │
   │ S8 Packager         Harbor task folder                       │
   │ S9 Gauntlet G0–G8   any fail → rejected/<id>/REASON.md       │
   └──────────────────────────────────────────────────────────────┘
   │
S10 Selector ── G9 variation → choose best 5 diverse tasks → dataset/
   │
S11 Official ── harbor nop/oracle on the final 5 (exact guideline commands)
   │
S12 Report ──── evidence/summary.json + report.html + summary.md
```

**Key design choice:** the implementer and the test author are independent. The test author never sees the implementation, only the spec. So when the oracle passes, two independent artifacts written from the same spec agree, which is real evidence that the spec is clear.

---

## 5. Task package specification (exact files)

### 5.1 Folder

```
dataset/click-<slug>/
├── instruction.md
├── task.toml
├── environment/Dockerfile
├── solution/
│   ├── patch.diff          # the reference implementation (human-readable)
│   └── solve.sh            # applies the identical patch (embedded heredoc)
└── tests/
    ├── test.sh
    ├── fail_to_pass.json   # new feature test node IDs
    ├── pass_to_pass.json   # existing click test node IDs (green at baseline, 3/3 runs)
    ├── feature/test_<slug>.py
    ├── tf_results_plugin.py
    └── compute_reward.py
```

### 5.2 task.toml

```toml
version = "1.0"

[metadata]
author_name = "<TEAM>"
author_email = "<EMAIL>"
category = "feature-development"
tags = ["click", "python", "<catalog-category>"]
difficulty_explanation = "<from FeatureCard>"
repo_url = "https://github.com/pallets/click"
repo_name = "pallets/click"
base_commit = "<40-char sha>"
base_tag = "<release tag>"
license = "BSD-3-Clause"          # [VERIFY] from click's LICENSE file
generator = "taskforge <version>"
taskforge_task_id = "<id>"

[verifier]
timeout_sec = 600.0

[agent]
timeout_sec = 1800.0

[environment]
build_timeout_sec = 900.0
```

[VERIFY Day 1] Harbor 0.25 accepts extra keys under `[metadata]`. If it rejects them, `base_commit` moves to wherever the smoke test shows it's accepted, and that decision gets logged in TECHNICAL.md.

### 5.3 environment/Dockerfile

```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# Single-commit history: the agent cannot browse future upstream commits.
RUN git init -q /app && cd /app \
 && git remote add origin https://github.com/pallets/click.git \
 && git fetch -q --depth 1 origin {{ base_commit }} \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "{{ base_commit }}" \
 && git remote remove origin
RUN pip install --no-cache-dir -e . {{ test_requirements }}   # pinned, e.g. pytest==X.Y.Z
ENV PYTHONDONTWRITEBYTECODE=1
```

`test_requirements` is read from click's own test dependency spec by S0. It's pinned in `configs/click.yaml` and proven by the S0 baseline run.

### 5.4 solution/solve.sh

```bash
#!/usr/bin/env bash
set -euo pipefail
cd /app
git apply --whitespace=nowarn <<'TASKFORGE_PATCH_EOF'
{{ patch }}
TASKFORGE_PATCH_EOF
```

The patch is embedded so `solve.sh` doesn't depend on where Harbor mounts `solution/`. The packager asserts that the embedded patch is byte-identical to `patch.diff`.

### 5.5 tests/test.sh

```bash
#!/usr/bin/env bash
set -uo pipefail
BASE_COMMIT="{{ base_commit }}"
mkdir -p /logs/verifier
cd /app || exit 1
# Anti-tamper: restore click's original tests, drop anything the agent added there.
git checkout -q "$BASE_COMMIT" -- tests/ || exit 1
git clean -fdq tests/ || exit 1
cp /tests/feature/test_*.py /app/tests/ || exit 1
export TF_RESULTS=/logs/verifier/results.json
PYTHONPATH=/tests python -m pytest tests/ -p tf_results_plugin \
  --continue-on-collection-errors -q > /logs/verifier/pytest.log 2>&1
python /tests/compute_reward.py \
  --results "$TF_RESULTS" \
  --f2p /tests/fail_to_pass.json --p2p /tests/pass_to_pass.json \
  --reward-out /logs/verifier/reward.txt \
  --breakdown-out /logs/verifier/breakdown.json
exit 0
```

- `--continue-on-collection-errors` matters. Under nop, the feature test file may fail to import the new API. That must count as failed feature tests (reward 0.0), not abort the whole run.
- Feature tests import new names inside each test function, so every test fails individually.

### 5.6 tests/tf_results_plugin.py

```python
import json, os

_results: dict[str, str] = {}

def pytest_runtest_logreport(report):
    if report.when == "call":
        _results[report.nodeid] = report.outcome
    elif report.failed:                      # setup/teardown error
        _results[report.nodeid] = "failed"
    elif report.when == "setup" and report.skipped:
        _results[report.nodeid] = "skipped"

def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("TF_RESULTS")
    if path:
        with open(path, "w") as f:
            json.dump(_results, f, indent=0, sort_keys=True)
```

### 5.7 tests/compute_reward.py (implements the guideline formula exactly)

```python
import argparse, json, re, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--results", required=True)
ap.add_argument("--f2p", required=True)
ap.add_argument("--p2p", required=True)
ap.add_argument("--reward-out", required=True)
ap.add_argument("--breakdown-out", required=True)
a = ap.parse_args()

res_path = Path(a.results)
if not res_path.exists():
    sys.exit(1)          # pytest never ran → no reward written → Harbor null = env crash

results = json.loads(res_path.read_text())
f2p = json.loads(Path(a.f2p).read_text())
p2p = json.loads(Path(a.p2p).read_text())

p2p_failed = [t for t in p2p if results.get(t) != "passed"]
f2p_passed = [t for t in f2p if results.get(t) == "passed"]

if p2p_failed:
    reward = 0.0
else:
    reward = len(f2p_passed) / len(f2p) if f2p else 0.0

per_req: dict[str, list[int]] = {}
for t in f2p:
    m = re.search(r"::test_(r\d+)_", t)
    key = m.group(1).upper() if m else "UNTAGGED"
    per_req.setdefault(key, [0, 0])
    per_req[key][1] += 1
    if t in f2p_passed:
        per_req[key][0] += 1

Path(a.reward_out).write_text(f"{reward}\n")
Path(a.breakdown_out).write_text(json.dumps({
    "reward": reward,
    "f2p_passed": len(f2p_passed), "f2p_total": len(f2p),
    "p2p_failed": p2p_failed[:50], "p2p_failed_count": len(p2p_failed),
    "per_requirement": per_req,
}, indent=2))
```

### 5.8 instruction.md structure (generated; the only file the agent sees)

```
# <Feature title>
## Background        – the user need, 2–4 sentences
## Requirements      – R1..Rn, each one testable sentence, no vague words
## Public API        – exact names, signatures, parameters, defaults, exceptions/messages
## Examples          – CLI snippets with exact expected output / exit codes
## Constraints       – existing behaviour must keep working; repo is at /app; Python 3.12
```

---

## 6. Stage-by-stage design

All model calls go through `llm/client.py`:
- **Schema checks:** the reply is validated against a pydantic schema. If invalid, it retries up to 2 times with the validation error attached.
- **Cache:** responses are stored under `cache/llm/<sha256(model, messages, params)>.json`.
- **Modes:** `--llm-mode live` (call the API and cache), `record` (call the API and overwrite the cache), `replay` (cache only; a missing entry is a hard error, never a silent fallback).
- **Throttle:** `--rpm` caps requests per minute. On HTTP 429 it backs off exponentially, then switches to `--model-fallback` if configured.

### 6.0 S0 Baseline (`taskforge baseline`)
- Checks that `--commit` is 40 hex characters and exists in the local clone.
- Builds the image from §5.3 (tag `taskforge/click:<sha12>`).
- Runs the full suite `--flake-runs` times (default 3) with `--network none`.
- Requires 100% collection with no errors. pass_to_pass = tests that passed in every run.
- Output: `runs/<id>/baseline.json` (counts, durations, p2p list).
- If any test fails at baseline, the pipeline stops and asks for another commit.

### 6.1 S1 Profiler (deterministic)
- Walks `src/click/*.py` with `ast` to list public classes and functions, signatures, first docstring lines, line counts and the `__all__` exports.
- Maps test files to the modules they import.
- Output: `repo_map.json`, used as compact context in later prompts.

### 6.1b S2 Upstream (`taskforge upstream`)
- Shallow-clones click at `--upstream-ref` (default `main`) into `runs/<id>/upstream/`.
- Extracts all public names (AST) and `CHANGES.rst` into `upstream_index.json` for novelty checks (G5) and for the miner's "already exists" list.

### 6.2 S3 Miner (`taskforge mine`)
- **Input:** `repo_map.json`, `catalog/click_categories.yaml`, the upstream summary (S2), `--count` (default 15) and `--seed`.
- **Output:** a list of `FeatureCard` objects (pydantic):
  `id, title, category, behaviour_type, kind (feature|behavior_change), user_story,`
  `target_files[], new_public_names[], difficulty (L1|L2|L3), difficulty_explanation, why_realistic`
- **Rules given to the model:**
  - at most 3 cards per category
  - no bug fixes
  - nothing that needs network access, credentials or exploits
  - each card must change observable behaviour that a CLI user or library user would notice
- **Category catalogue** (the variation axes). The seed ideas are only hints; G5 decides novelty.

| ID | Category | Behaviour type | Seed idea (hint only) |
|---|---|---|---|
| C1 | New parameter type | parse + validate | duration / byte-size / percentage values |
| C2 | Inter-option rules | rule enforcement | options that require or exclude each other |
| C3 | Help & output formatting | output rendering | extra info or grouping in `--help` |
| C4 | Shell completion | interaction | completion behaviour for a new or existing type |
| C5 | Invocation & context flow | control flow | command aliases, invocation hooks |
| C6 | Defaults & value sources | resolution order | defaults from a mapping, with source tracking |
| C7 | Testing utilities | developer tooling | a `CliRunner` extension |
| C8 | Prompts & interaction | user interaction | typed-keyword confirmation |

### 6.3 S4 Spec Writer
- **Input:** a `FeatureCard`, the repo map, and the source of `target_files`.
- **Output:** `instruction.md` (structure in §5.8). Rules:
  - Each requirement R1..Rn is one testable sentence, with n between 3 and 8.
  - It gives exact names, signatures, defaults, error messages and exit codes.
  - It includes at least 2 runnable examples with exact expected output.
  - It never mentions tests, hidden files, the reference solution or this pipeline.
  - It states that the repo is at `/app`.

### 6.4 S5 Implementer
- **Input:** the spec, the repo map, and the full source of the target files (capped by `--max-context-chars`, default 120000).
- **Output:** an `EditSet` JSON: `{"edits":[{"path","search","replace"}], "new_files":[{"path","content"}]}`.
- **How edits are applied (`repo/edits.py`):**
  - Each `search` must match exactly once, or the edit is rejected with an error the model can act on.
  - Allowed paths are `src/click/**` only; anything else is rejected.
  - The patch is produced with `git diff` in a fresh worktree at `base_commit`.

### 6.5 S6 Test Author (black box: never sees the patch)
- **Input:** the spec, plus the public API section of the repo map.
- **Output:** a single pytest file. Rules:
  - Names follow `test_r<k>_<what>`, and every requirement gets at least 1 test.
  - Tests import new names inside the test function (so each test fails on its own under nop).
  - CLI checks use `click.testing.CliRunner`.
  - Only `tmp_path` for files, no network, no sleeps, no randomness.
  - 4 to 40 tests in total.

### 6.6 S7 Repair loop (`--max-repair`, default 3)
The pipeline runs the oracle in the inner-loop Docker container (§7.1) and sorts each failure:

| Failure | Who fixes it |
|---|---|
| Patch doesn't apply / an edit doesn't match | Implementer gets the exact error |
| Feature test file has a collection error | Test author gets the traceback |
| A feature test fails | Adjudicator gets the spec, the failing test, the error and the patch. It answers one of `impl_wrong \| test_wrong \| spec_ambiguous`, and that side is regenerated. `spec_ambiguous` triggers one spec revision (`--max-spec-revisions 1`), after which tests and implementation are regenerated. |
| A regression test fails | Implementer gets the failing test IDs. If `kind == behavior_change`, see §6.7. |

When the limit is reached, the candidate goes to `rejected/<id>/REASON.md` with every attempt's logs.

### 6.7 S8 Packager
- Renders the §5 templates and writes `fail_to_pass.json` (feature test node IDs collected inside the container) and `pass_to_pass.json` (from the S0 baseline).
- **Behaviour-change tasks:** existing tests that the oracle legitimately breaks are removed from pass_to_pass. They're listed in `evidence/<id>/p2p_excluded.json` with a reason, capped at `--max-p2p-excluded` (default 5). This is only allowed when `kind == behavior_change`.
- Sets every `.sh` file executable with LF line endings, and asserts that `solve.sh`'s embedded patch equals `patch.diff`.

### 6.8 S10 Selector (`taskforge select --k 5`)
- Takes candidates that passed G0–G8, and picks greedily to maximise the minimum pairwise distance, under G9's constraints.
- Tie-break: higher mutation score, then the second-implementer result, then more requirements.
- Writes `dataset/` plus `dataset/MANIFEST.json`, listing each task's id, category, base_commit, reward checks and scores.

### 6.9 S12 Report (`taskforge report`)
- `evidence/summary.json`: per-task scorecards and pipeline metrics (candidates, pass rate per check, repair counts, LLM calls, run time).
- `evidence/report.html`: a static page (jinja2). It has a dataset table, scorecards, mutation survivors, the variation matrix and a rejected-candidate gallery with reasons. It has no buttons; everything is real data.
- `evidence/summary.md`: the same content in markdown for the README.

---

## 7. The Gauntlet (G0–G9)

### 7.1 Two runners
- **Inner loop (`gauntlet/docker_runner.py`):** `docker run --rm --network none` on the task image, with the patch and tests mounted. It's fast and used for repair, mutation and flakiness checks. It runs the same `test.sh`, so the reward is identical.
- **Official (`gauntlet/harbor_checks.py`):** the exact guideline commands:

```bash
harbor run -p dataset/<task> -a nop    -k 1 -o evidence/<task>/harbor_nop    --no-delete -y
harbor run -p dataset/<task> -a oracle -k 1 -o evidence/<task>/harbor_oracle --no-delete -y
```

The reward is read by searching the output folder for `reward.txt`. [VERIFY Day 1: the output layout.]

### 7.2 Checks

| ID | Check | Pass rule (default; all configurable) | Evidence file |
|---|---|---|---|
| G0 | Baseline integrity | Image builds; HEAD = base_commit; baseline suite fully green 3/3; pass_to_pass not empty | `baseline.json` |
| G1 | nop (official) | reward == 0.0 and `p2p_failed_count == 0` (feature fails, regression passes) | `harbor_nop/`, `breakdown.json` |
| G2 | oracle (official) | reward == 1.0 | `harbor_oracle/` |
| G3 | Mutation | At least `--mutants` (12) mutants of patch-added lines; kill rate ≥ `--kill-threshold` (0.8); fewer than 6 mutants is flagged | `mutation.json` (survivors listed) |
| G4 | Flakiness | `--flake-runs` (3) inner-loop runs: oracle 1.0 every time, nop 0.0 every time | `flake.json` |
| G5 | Upstream novelty | (a) None of the patch's new public names exist in click main HEAD (AST scan) **and** (b) the LLM judge, given the relevant upstream code and CHANGES.rst, answers `novel` | `novelty.json` |
| G6 | Second implementer | Policy `--second-impl-policy`: `strict` = must reach 1.0; `adjudicate` (default) = if it fails, the adjudicator must cite the exact R-line the second implementation broke, otherwise reject as ambiguous; `report` = record only | `second_impl.json` |
| G7 | Spec lint & traceability | Every R has ≥1 test; every test maps to an R; banned vague words absent ("appropriate", "etc.", "gracefully", "as needed", "and so on"); every public name used in tests appears in instruction.md; instruction mentions no tests or paths under `/tests` | `spec_lint.json` |
| G8 | Scope & safety | Patch only touches `src/click/**`; `kind` is feature or behavior_change; feature tests have no network or subprocess imports (`socket`, `urllib`, `requests`, `http.client`, `subprocess`); all runs pass with `--network none`; no exploit or vulnerability keywords in the card or spec | `scope.json` |
| G9 | Variation (whole set, at selection) | All 5 categories differ; ≥4 distinct behaviour types; pairwise touched-file Jaccard ≤ 0.5; instruction TF-IDF cosine ≤ 0.45; test-identifier overlap ≤ 0.3 | `variation.json` |

### 7.3 Mutation operators (`gauntlet/mutation.py`)
Only lines added by the patch are mutated:
- comparison flip (`==`↔`!=`, `<`↔`>=`, `>`↔`<=`, `in`↔`not in`)
- `and`↔`or`
- dropping a `not`
- integer constant ±1
- string constant → `""`
- `return X` → `return None`
- `if c:` → `if not c:`
- a single statement → `pass`

Sampling uses `--seed`. Each mutant runs the feature tests only; it counts as killed if any feature test fails or the run times out. An optional `--judge-survivors` flag asks the adjudicator whether a survivor is behaviourally equivalent. Equivalent mutants are dropped from the denominator, and every such decision is logged.

---

## 8. CLI reference

```
taskforge [GLOBAL] <command> [OPTIONS]

GLOBAL
  --config PATH            default configs/click.yaml
  --run-dir PATH           default runs/<timestamp>
  --llm-mode [live|record|replay]   default live
  --model-gen TEXT         provider/model for generation
  --model-second TEXT      provider/model for second implementer
  --model-fallback TEXT    used on repeated 429s (optional)
  --rpm INT                max requests/min (default 8)
  --jobs INT               parallel candidates (default 2)
  --seed INT               default 42
  --log-level [INFO|DEBUG]

COMMANDS
  doctor                   check docker, git, harbor==0.25.*, keys (1 tiny call each), disk
  baseline   --repo-path PATH --commit SHA40 --flake-runs 3
  profile
  upstream   --upstream-ref main
  mine       --count 15 --categories all
  build      (--candidate ID | --all) --max-repair 3 --max-spec-revisions 1
  gauntlet   (--candidate ID | --all) --mutants 12 --kill-threshold 0.8
             --flake-runs 3 --second-impl-policy adjudicate --skip G6 (optional)
  select     --k 5 --max-file-jaccard 0.5 --max-text-cosine 0.45 --max-test-overlap 0.3
  harbor-check --dataset dataset/
  report
  run-all    runs every step above in order, with the same flags
```

**Makefile:**
- `make doctor`
- `make demo`: `run-all --llm-mode replay` (no keys needed)
- `make live`: `run-all --llm-mode live`
- `make report`
- `make test`: the pipeline's own unit tests

---

## 9. Repeatability for judges

- **Replay:** `cache/llm/` is committed. `make demo` regenerates the same candidates and edits deterministically, then re-runs every Docker and Harbor check for real.
- **Pipeline container** (`Dockerfile.pipeline`): python:3.12-slim, plus git, the Docker CLI, `harbor==0.25.*` and taskforge. Run it with the same path inside and outside the container, so Harbor's bind mounts resolve on the host Docker daemon:

```bash
docker build -f Dockerfile.pipeline -t taskforge .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD:$PWD" -w "$PWD" taskforge make demo
```

- **Pinned everything:** base commit, Python image tag, pytest version, harbor `0.25.*`, prompts (versioned files) and seed.

---

## 10. configs/click.yaml (example)

```yaml
repo:
  name: pallets/click
  url: https://github.com/pallets/click.git
  base_tag: "<TAG>"                 # M7
  base_commit: "<SHA40>"            # M7
  license: "BSD-3-Clause"           # [VERIFY]
  src_glob: "src/click/**/*.py"
  tests_dir: "tests"
runtime:
  python_image: "python:3.12-slim"  # [VERIFY] satisfies click's requires-python
  test_requirements: ["pytest==<PIN>"]   # filled by `baseline`
generation:
  candidates: 15
  final_k: 5
  max_repair: 3
gauntlet:
  mutants: 12
  kill_threshold: 0.8
  flake_runs: 3
  second_impl_policy: adjudicate
variation:
  max_file_jaccard: 0.5
  max_text_cosine: 0.45
  max_test_overlap: 0.3
models:
  gen:      { base_url_env: GEN_BASE_URL,      key_env: GEN_API_KEY,      model: "<free gemini model>" }
  second:   { base_url_env: SECOND_BASE_URL,   key_env: SECOND_API_KEY,   model: "<openrouter :free coder>" }
  fallback: { base_url_env: FALLBACK_BASE_URL, key_env: "",               model: "<ollama model>" }
```

---

## 11. Four-day build plan (Dec 2 night → Dec 6)

**Cut line if behind:** G6 becomes `report` only, and `--judge-survivors` is dropped. Never cut G0–G5, G7, G8 or G9.

### Day 0 — Wed Dec 2 (tonight, ~3 h)
- [MANUAL] M1–M6
- [AI] Repo skeleton, `pyproject.toml`, `.gitattributes`, `.gitignore`, `.env.example`, Makefile
- [AI] Task templates (§5), `compute_reward.py`, `tf_results_plugin.py` + their unit tests
- [AI] `doctor` command
- **Done means:** `make test` passes; `taskforge doctor` shows all OK on your machine.

### Day 1 — Thu Dec 3
- [MANUAL] M7 (commit hash), M8 (free model names)
- [AI] `baseline`, `profile`, `upstream`, LLM client + cache + throttle
- [AI] **Harbor smoke test (the most important de-risk step):**
  - generate 1 small real feature through spec → implement → tests → package
  - run the official nop and oracle commands
  - confirm 0.0 / 1.0
  - settle every [VERIFY] item (§16)
- [AI] Miner + catalogue
- **Done means:** 1 task gives nop 0.0 and oracle 1.0 through real Harbor 0.25; the miner outputs 15 valid cards.

### Day 2 — Fri Dec 4
- [AI] Repair loop, packager, G0, G1, G2, G4, G7, G8
- [MANUAL] M10: run `taskforge run-all --llm-mode record` up to the gauntlet; send the errors
- [AI] Fix the failures that come back
- **Done means:** at least 8 candidates pass G0–G2, G4, G7, G8.

### Day 3 — Sat Dec 5
- [AI] G3 mutation, G5 novelty, G6 second implementer, G9 + selector, `harbor-check`, report
- [MANUAL] M10 full run, then M11 human read of the 5 tasks
- [AI] Freeze: commit `dataset/`, `evidence/` and `cache/llm/`; tag `dataset-v1-click-<sha12>`
- **Done means:** 5 tasks pass G0–G9; report.html is complete; the rejected gallery shows real failures.

### Day 4 — Sun Dec 6 (submission day — confirm the exact deadline time)
- [MANUAL] Judge simulation: clone fresh, then `make demo` inside `Dockerfile.pipeline` → same 5 tasks, all checks green
- [AI] TECHNICAL.md, README, MANUAL_FIXES.md, final deck text
- [MANUAL] M12–M15: video, upload, deck, submit. Aim to finish at least 6 hours before the deadline.

---

## 12. Manual steps (walked through one at a time during the build)

| # | Step | Exactly what to do | What you should see |
|---|---|---|---|
| M1 | WSL2 Ubuntu | Open PowerShell **as Administrator** → `wsl --install -d Ubuntu-24.04` → restart → open "Ubuntu 24.04" from the Start menu → create a username and password | A prompt like `you@PC:~$` |
| M2 | Docker Desktop | Install Docker Desktop → Settings → Resources → WSL integration → turn on Ubuntu-24.04 → Apply & restart. In Ubuntu run `docker run --rm hello-world` | `Hello from Docker!` |
| M3 | Tools + Harbor | In Ubuntu: `sudo apt update && sudo apt install -y git python3-venv python3-pip make` → `python3 -m venv ~/venvs/tf && source ~/venvs/tf/bin/activate && pip install "harbor==0.25.*"` → `harbor --version` | A version starting with `0.25` |
| M4 | Git settings | `git config --global user.name "<name>"`, `git config --global user.email "<email>"`, `git config --global core.autocrlf input` | No output (success) |
| M5 | GitHub repo | github.com/new → name `taskforge`, Public, no README → Create. Then `mkdir -p ~/work && cd ~/work && git clone https://github.com/<you>/taskforge.git`. Keep the project inside Ubuntu (`~/work`), **not** `/mnt/c` | "You appear to have cloned an empty repository" |
| M6 | API keys | AI Studio → Get API key → Create. OpenRouter → Keys → Create. Later: `cp .env.example .env && nano .env`, paste the keys, save (Ctrl+O, Enter, Ctrl+X). Never commit `.env` | `taskforge doctor` (after Day 0) shows `keys: OK` |
| M7 | Base commit | `cd ~/work && git clone https://github.com/pallets/click.git && cd click && git tag --sort=-creatordate \| head -15` → pick the newest stable `8.x.y` (no a/b/rc/dev) → `git rev-parse <tag>^{commit}` → send the tag and the 40-character hash | 40 hex characters |
| M8 | Free models | AI Studio rate-limit page: note which models are free. OpenRouter models page: filter for free, pick a coder model from a different family than Gemini. Send both names | Two model IDs |
| M9 | Doctor | `cd ~/work/taskforge && source ~/venvs/tf/bin/activate && pip install -e . && taskforge doctor` | Every line `OK` |
| M10 | Pipeline runs | Run the command given for that day; paste the last ~40 lines if anything fails | A summary table at the end |
| M11 | Human read | Open each `dataset/*/instruction.md`; check it's clear to you. Any edit you make goes in MANUAL_FIXES.md (goal: zero edits) | 5 clear specs |
| M12 | Record video | Install OBS Studio (free) → Display Capture → 1920×1080 → follow the §13 script | A 5–7 min .mp4 |
| M13 | Upload | YouTube (Unlisted) or Google Drive (Anyone with link can view) | A link that works in an incognito window |
| M14 | Deck | Open the template → File → Make a copy → fill in per §14 → File → Download → PDF | An 11-slide PDF |
| M15 | Submit | Use the organizers' portal [VERIFY where]; include repo URL, tag, video link, deck | Confirmation message or email |

---

## 13. Demo video script (5–7 min, all real)

1. **0:00 The problem (30 s).** Manually written benchmarks don't scale and can't be trusted. TaskForge automates making them *and* proving they're valid.
2. **0:30 Architecture (45 s).** Show the §4 diagram.
3. **1:15 Live generation (90 s).** `taskforge mine --count 1` then `build` on one new candidate. Show the instruction, the patch and the tests being written, and a repair-loop iteration if one happens.
4. **2:45 Gauntlet (90 s).** Run the official Harbor nop (0.0) and oracle (1.0) on a dataset task in the terminal. Show the mutation output with killed and surviving mutants.
5. **4:15 Proof (60 s).** Open report.html: the 5 tasks, the variation matrix, the novelty verdicts, the rejected gallery.
6. **5:15 Repeatability (30 s).** `make demo` in replay mode starting in the pipeline container.
7. **5:45 Close (15 s).** 5 tasks, 0 manual fixes, one command.

---

## 14. Deck content (template has 11 slides)

1. Team name · Problem statement: "Track 1 — Coding Task Factory on pallets/click" · Leader
2. **Idea:** TaskForge, a factory that turns a pinned click release into verified Harbor feature tasks, with a 10-check Gauntlet as proof
3. **Opportunity / USP:**
   - spec-only black-box tests
   - second-implementer fairness check
   - mutation proof
   - upstream novelty proof
   - deterministic replay
4. **Features:** the 6 stages + 10 checks (icons) and the reward formula
5. **Process flow:** the §4 diagram
6. **Mock / UI:** a real report.html screenshot plus CLI output (no mockup)
7. **Architecture:** components, the two runners (inner Docker loop and official Harbor), cache
8. **Technologies:** Python 3.12, click, pydantic, jinja2, Docker, Harbor 0.25, pytest, Gemini free tier, OpenRouter free model, Ollama fallback, Claude (coding assistant). Every one of these must also be declared in TECHNICAL.md.
9. **Cost:** free-tier models + replay cache; real numbers (LLM calls, minutes per task) from summary.json
10. **Hackathon deliverables:** repo URL + tag, dataset, evidence, TECHNICAL.md, video link, real results table
11. Thank you + links

---

## 15. Risks & fallbacks

| Risk | Fallback |
|---|---|
| Free-tier rate limits | `--rpm` throttle, cache, `--model-fallback`, spread runs across days |
| A free model gets removed | Provider and model are config values; switch in `.env`/yaml, then `record` again |
| Harbor 0.25 format differs from docs | Day 1 smoke test decides; adjust templates once, everywhere |
| LLM patches don't apply | search/replace edits + exact-match errors + repair loop |
| Too few candidates survive | `mine --count 25`; loosen only G6 (to `report`), never G1/G2 |
| Windows CRLF breaks bash | `.gitattributes` `*.sh text eol=lf` + packager LF check |
| Docker slow | Build the base image once per commit, reuse for every candidate |
| A test is flaky | G4 rejects it; p2p uses 3/3-green tests only |
| An agent tampers with tests | `test.sh` restores `tests/` from base_commit and runs `git clean` |

---

## 16. [VERIFY] list — settle on Day 1, record the answers in TECHNICAL.md

1. Harbor 0.25 accepts custom keys under `[metadata]` (for `base_commit`).
2. Harbor mounts tests at `/tests` and writes `/logs/verifier/` (the docs tutorial says so; confirm on 0.25).
3. The layout of the `harbor run -o` output folder, and where `reward.txt` ends up.
4. Harbor 0.25's minimum Python version.
5. Click's `requires-python` and test dependencies at the chosen tag.
6. Click's license (BSD-3-Clause expected; read `LICENSE`).
7. Gemini's OpenAI-compatible base URL and the current free model names.
8. Which OpenRouter `:free` coder model is live.
9. The submission portal and deadline time.

---

## 17. GitHub workflow

- **Branches → PRs into `main`, in order:** `feat/templates`, `feat/baseline-profile`, `feat/llm-client`, `feat/stages`, `feat/gauntlet`, `feat/select-report`, `docs/submission`
- **Each PR description:** what changed, how it was tested, the output of `make test`
- **CI (`.github/workflows/ci.yml`):**
  - job 1: `pip install -e . && pytest tests/` (pipeline unit tests)
  - job 2 (Docker on ubuntu-latest): `pip install "harbor==0.25.*"`, then the official nop/oracle on `dataset/` [VERIFY that Harbor runs in GitHub Actions]
- **Pipeline unit tests cover:**
  - reward formula: p2p fail → 0.0, partial share, missing results → exit 1
  - results plugin outcomes
  - edit applier: 0, 1 or 2 matches
  - each mutation operator
  - variation metrics
  - replay cache miss raises an error
- **Release tag:** `dataset-v1-click-<sha12>` on the commit containing the final dataset and evidence

---

## 18. TECHNICAL.md outline (required deliverable)

1. Problem and approach
2. **Design decisions:**
   - spec → independent implementation and tests
   - search/replace edits
   - embedded patch
   - anti-tamper test.sh
   - single-commit image history
   - exact reward formula
   - two runners
3. **Assumptions:** base tag choice, Python image, thresholds and why
4. **Reused components:** Harbor, click, pytest, Docker, openai SDK, pydantic, jinja2, OBS
5. **Models & tools declaration:** every model (name, provider, role) **plus Claude as a coding assistant**
6. **Task variation strategy:** the catalogue axes plus the G9 metrics with actual values
7. **Validation method and results:** a table of the 5 tasks × G0–G9
8. **Failure cases:** a summary of the rejected gallery
9. **Manual fixes:** a link to MANUAL_FIXES.md
10. Limitations and next steps (e.g., zod/jsoncpp adapters)
11. How to reproduce (`make demo`)

---

## 19. Final submission checklist

- [ ] The repo is public, `main` is green, and tag `dataset-v1-click-<sha12>` is pushed
- [ ] `dataset/` has 5 tasks, each with the 5 required parts, plus `fail_to_pass.json` and `pass_to_pass.json`
- [ ] Every `task.toml` has the 40-character `base_commit`
- [ ] Official nop = 0.0 and oracle = 1.0 logs exist for all 5 in `evidence/`
- [ ] Mutation, novelty, variation, flakiness and second-implementer evidence exists
- [ ] The rejected gallery exists, and MANUAL_FIXES.md exists (even if it says "none")
- [ ] TECHNICAL.md declares every model and tool
- [ ] The README covers one-command setup + `make demo` + `make live`
- [ ] The judge simulation (fresh clone + pipeline container + replay) passed
- [ ] The video link works in an incognito window
- [ ] The deck PDF is complete (11 slides)
- [ ] Submitted before the deadline, with the confirmation saved

---

# PART 3 — Build-ready implementation details

Everything below removes the remaining decisions a builder would otherwise have to make.

---

## 20. Naming, run folder layout, resume

### 20.1 Naming
- Candidate IDs: `cand-001` … `cand-NNN` (assigned in miner order).
- Final task folder names: `click-<category-id-lowercase>-<slug>`, e.g. `click-c1-duration-type`. Slug = lowercase, a–z/0–9/hyphen, ≤ 40 chars, from the card title.
- Docker image tag for the base environment: `taskforge/click:<first 12 chars of base_commit>`.
- Release tag: `dataset-v1-click-<sha12>`.

### 20.2 Run folder layout

```
runs/<run-id>/
├── run.json                     # flags, config hash, model names, start/end time, exit code
├── pipeline.log                 # JSON lines (see §29)
├── baseline.json                # S0 output (counts, p2p list, durations)
├── repo_map.json                # S1 output
├── upstream/                    # S2 shallow clone of click main
├── upstream_index.json          # S2 output (public names, CHANGES entries)
├── cards.json                   # S3 output (all FeatureCards)
└── candidates/
    └── cand-001/
        ├── state.json           # stage status + input hashes (resume)
        ├── card.json
        ├── spec.json            # S4 structured spec
        ├── instruction.md       # rendered from spec.json
        ├── worktree/            # git worktree of click at base_commit (deleted after packaging)
        ├── attempts/
        │   ├── 01/  editset.json  tests.py  patch.diff  oracle_logs/  verdict.json
        │   └── 02/  ...
        ├── final/  patch.diff  test_<slug>.py  f2p.json
        ├── package/             # the Harbor task folder (S8)
        └── gauntlet/  G0.json … G8.json  mutants/  second_impl/  harbor_nop/  harbor_oracle/
```

After selection, `package/` of each chosen candidate is copied to `dataset/<task-name>/`, and its `gauntlet/` to `evidence/<task-name>/`. Every non-selected or failed candidate gets `rejected/<cand-id>/REASON.md` plus its `card.json`, `instruction.md` and the logs of the failing check.

### 20.3 Resume (critical with free-tier limits)
- Every stage writes its output **and** an input hash (sha256 of its inputs + prompt file + model name + relevant flags) into `state.json`.
- On re-run with the same `--run-dir`, a stage is skipped when its output exists and its input hash matches. A changed prompt or flag re-runs only the affected stage and those after it.
- `--force-stage <S#|G#>` re-runs one stage for the targeted candidates.
- When the provider keeps returning 429 after all backoff and fallback attempts, the pipeline saves state and exits with code **75** and the message `Rate limited. Resume with the same command.`
- Writes are atomic: write to `<file>.tmp`, then rename.

### 20.4 Host worktrees
- Each candidate gets `git -C $CLICK_REPO_PATH worktree add --detach runs/<id>/candidates/<cand>/worktree <base_commit>`.
- Edits are applied there; `git -C <worktree> diff --no-color > patch.diff` produces the patch (plus `git add -N` for new files first, so they appear in the diff).
- Cleanup: `git -C $CLICK_REPO_PATH worktree remove --force <path>` after packaging, and `git worktree prune` at the end of a run.

---

## 21. Data schemas (`src/taskforge/models.py`)

```python
from typing import Literal
from pydantic import BaseModel, Field

Category = Literal["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]

class FeatureCard(BaseModel):
    id: str
    title: str = Field(max_length=80)
    category: Category
    behaviour_type: Literal["parse_validate", "rule_enforcement", "output_rendering",
                            "interaction", "control_flow", "resolution_order",
                            "developer_tooling", "user_interaction"]
    kind: Literal["feature", "behavior_change"]
    user_story: str
    target_files: list[str] = Field(min_length=1, max_length=4)
    new_public_names: list[str]
    difficulty: Literal["L1", "L2", "L3"]
    difficulty_explanation: str
    why_realistic: str

class CardList(BaseModel):
    cards: list[FeatureCard]

class Requirement(BaseModel):
    id: str = Field(pattern=r"^R[1-9]$")
    text: str

class Example(BaseModel):
    description: str
    code: str                      # python or shell snippet
    expected_output: str
    exit_code: int | None = None

class Spec(BaseModel):
    title: str
    background: str
    requirements: list[Requirement] = Field(min_length=3, max_length=8)
    public_api: list[str] = Field(min_length=1)   # exact signatures
    examples: list[Example] = Field(min_length=2)
    constraints: list[str]

class Edit(BaseModel):
    path: str
    search: str
    replace: str

class NewFile(BaseModel):
    path: str
    content: str

class EditSet(BaseModel):
    edits: list[Edit] = []
    new_files: list[NewFile] = []

class TestFile(BaseModel):
    content: str                   # full pytest module source

class AdjudicatorVerdict(BaseModel):
    verdict: Literal["impl_wrong", "test_wrong", "spec_ambiguous"]
    cited_requirement: str | None  # e.g. "R3"
    reasoning: str
    fix_instructions: str

class SecondImplVerdict(BaseModel):
    verdict: Literal["second_impl_violates_spec", "spec_ambiguous"]
    cited_requirement: str | None
    reasoning: str

class NoveltyVerdict(BaseModel):
    verdict: Literal["novel", "exists", "partial"]
    evidence: list[str]            # upstream file:line or CHANGES entries
    reasoning: str

class SurvivorVerdict(BaseModel):
    equivalent: bool
    reasoning: str

class CheckResult(BaseModel):
    id: str                        # "G0".."G9"
    passed: bool
    details: dict
    evidence_path: str

class TaskScorecard(BaseModel):
    task_name: str
    candidate_id: str
    category: Category
    behaviour_type: str
    base_commit: str
    checks: list[CheckResult]
    mutation_score: float | None
    f2p_count: int
    p2p_count: int
    repair_attempts: int
    llm_calls: int
```

`instruction.md` is always **rendered from `Spec`** by `instruction.md.j2`, so its structure is guaranteed and G7 can lint it field by field.

---

## 22. Inner-loop Docker commands (`gauntlet/docker_runner.py`)

All use `--rm --network none`. `$IMG` = `taskforge/click:<sha12>`. `$PKG` = the candidate's `package/` folder. `$OUT` = a fresh empty log folder per run.

**Baseline run (S0, repeated `--flake-runs` times):**
```bash
docker run --rm --network none \
  -v "$TF_TEMPLATES":/tf:ro -v "$OUT":/out \
  -e TF_RESULTS=/out/results.json -e PYTHONPATH=/tf \
  "$IMG" bash -c "cd /app && python -m pytest tests/ -p tf_results_plugin -q > /out/pytest.log 2>&1; true"
```

**Oracle run (reward must be 1.0):**
```bash
docker run --rm --network none \
  -v "$PKG/solution":/solution:ro -v "$PKG/tests":/tests:ro -v "$OUT":/logs/verifier \
  "$IMG" bash -c "bash /solution/solve.sh && bash /tests/test.sh"
```

**Nop run (reward must be 0.0):**
```bash
docker run --rm --network none \
  -v "$PKG/tests":/tests:ro -v "$OUT":/logs/verifier \
  "$IMG" bash -c "bash /tests/test.sh"
```

**Collect feature test node IDs (writes `fail_to_pass.json`):**
```bash
docker run --rm --network none \
  -v "$PKG/solution":/solution:ro -v "$PKG/tests":/tests:ro \
  "$IMG" bash -c "bash /solution/solve.sh >/dev/null && cp /tests/feature/test_*.py tests/ \
    && python -m pytest tests/test_<slug>.py --collect-only -q"
```
Lines containing `::` are the node IDs (relative to `/app`, e.g. `tests/test_<slug>.py::test_r1_parses_minutes`), the same format the results plugin records.

**Mutant run (one per mutant):**
```bash
docker run --rm --network none \
  -v "$PKG/solution":/solution:ro -v "$PKG/tests":/tests:ro \
  -v "$MUTANT_DIR":/mutant:ro -v "$OUT":/logs/verifier \
  "$IMG" bash -c "bash /solution/solve.sh && cp /mutant/<rel-path> /app/<rel-path> && bash /tests/test.sh"
```
The mutant file is made on the host from the patched worktree file (§23.3). A mutant is **killed** when the reward is below 1.0 or the run times out (`--mutant-timeout`, default 300 s). The report shows both the overall kill rate and the feature-tests-only kill rate. `--kill-basis [any|f2p]` (default `any`) chooses which one G3 compares to the threshold.

**Second-implementer run:** same as oracle, but `/solution` points to a temporary folder containing the second implementer's `solve.sh`.

**Timeouts:** every `docker run` is wrapped with `--run-timeout` (default 900 s). A timeout writes `{"timeout": true}` to the check's JSON.

---

## 23. Model context rules, mutation details, secret safety

### 23.1 What each model call sees

| Call | Gets | Never gets |
|---|---|---|
| Miner | compact repo map, catalogue, upstream public names, CHANGES.rst headings, list of cards already produced | full source |
| Spec writer | the card, repo map, full source of `target_files` | tests, any patch |
| Implementer | `instruction.md`, repo map, full source of `target_files`; on repair: the exact error or adjudicator fix instructions | the hidden tests' source (only failing test names + assertion messages via adjudicator) |
| Test author | `instruction.md`, public-API signatures from the repo map, first 60 lines of one existing click test file as a style example | the patch, any implementation source |
| Adjudicator | `instruction.md`, the failing test's source, the traceback, the patch | — |
| Second implementer | `instruction.md`, repo map, full source of `target_files` at baseline; one retry only for edit-apply errors | tests, the reference patch, any test feedback |
| Second-impl adjudicator | `instruction.md`, failing test source + traceback, the second implementation's patch | the reference patch |
| Novelty judge | the card, `instruction.md`, upstream source of files matching `target_files`, upstream grep hits for each new public name and 3 keywords from the title, CHANGES.rst entries newer than `base_tag` | — |
| Survivor judge | original and mutated function source, `instruction.md` | — |

All contexts are cut to `--max-context-chars` (default 120000) by dropping the largest non-target file first, never by cutting the instruction.

### 23.2 Generation settings
- `temperature = 0.2` for all generation calls, `0.0` for judges/adjudicators (`--temperature-gen`, `--temperature-judge`).
- `seed` is passed when the provider supports it; determinism for judges is guaranteed by replay mode, not by the provider.
- JSON output: request JSON mode when the provider supports it; always validate with pydantic; on failure retry up to 2 times with the validation error appended.

### 23.3 Making a mutant
1. Read the patched file from the candidate worktree and parse it with `ast`.
2. Collect nodes whose `lineno` is in the set of added lines from `patch.diff` (`+` lines, mapped to new-file line numbers).
3. Apply one operator (§7.3) to one node → `ast.unparse` the whole module → write to `mutants/m-<NN>/<rel-path>`.
4. Skip a mutant if the unparsed code fails `compile()` or is textually identical to the unmutated unparse.
5. Sample `--mutants` of them with `random.Random(seed)`.

### 23.4 Secret safety
- The cache key is sha256 of `(model, base_url host, messages, params)`. API keys and headers are never part of a record.
- Before writing any cache record, log line or evidence file, the writer checks that none of the values of `*_API_KEY` env vars appear in the text; if one does, it aborts with an error.
- `.env` is git-ignored; `doctor` warns if `.env` is tracked by git.

---

## 24. Prompt texts (`prompts/*.md`)

Every prompt ends with: `Return ONLY a JSON object matching this schema: {schema}` where `{schema}` is the pydantic JSON schema inserted at runtime. Placeholders in `{braces}` are filled by the stage code.

### 24.1 `prompts/miner.md`
```
You design realistic feature-development tickets for the Python library "click" (command-line interface toolkit), pinned at commit {base_commit}.

Repository map:
{repo_map}

Feature categories (use these IDs):
{catalog}

These public names already exist upstream (do not propose them or equivalents):
{upstream_names}

Recent upstream changelog headings:
{changes_headings}

Cards already produced (do not repeat or reword them):
{existing_cards}

Propose {count} feature cards. Rules:
- Each card is a new feature or a deliberate change of existing behaviour. Never a bug fix.
- A user of click (CLI author or end user) must be able to observe the new behaviour.
- Must be implementable by editing only files under src/click/.
- Must be testable offline with pytest and click.testing.CliRunner: no network, no credentials, no real terminal, no timing.
- No security exploits or vulnerability-related behaviour.
- At most 3 cards per category. Spread across as many categories as possible.
- Cards must differ in behaviour, rules or interactions, not just names.
- target_files: the 1-4 existing files under src/click/ that would change.
- new_public_names: every new public function, class, parameter or option name introduced.
- difficulty: L1 = one function, L2 = a few functions or files, L3 = cross-cutting.
```

### 24.2 `prompts/spec.md`
```
Write the requirement document for this click feature. A coding agent will receive ONLY this document and a checkout of click at /app, and must implement the feature from it.

Feature card:
{card}

Repository map:
{repo_map}

Current source of the files to change:
{target_sources}

Rules:
- 3 to 8 requirements, IDs R1..Rn. Each is one sentence that a test can check objectively.
- State exact names, signatures, parameter names, defaults, error message text and exit codes.
- Do not use vague words: appropriate, gracefully, etc., as needed, and so on, reasonable, properly.
- public_api: exact Python signatures of every new or changed public element.
- At least 2 examples with exact code and exact expected output.
- Constraints must include: "All existing behaviour not mentioned here must keep working." and "The repository is at /app."
- Never mention tests, hidden files, reference solutions, graders or this pipeline.
```

### 24.3 `prompts/implement.md`
```
Implement this feature in the click repository.

Requirement document:
{instruction}

Repository map:
{repo_map}

Current source of the relevant files:
{target_sources}

{repair_section}

Rules:
- Produce edits as search/replace pairs. Each "search" must be copied exactly from the current source and must appear exactly once in that file. Include enough surrounding lines to make it unique.
- Only edit or create files under src/click/.
- Follow the existing code style, type hints and docstring style.
- Export new public names the same way existing ones are exported (for example in src/click/__init__.py if that is where similar names live).
- Do not change behaviour that the requirement document does not mention.
```
`{repair_section}` is empty on the first attempt; on repair it is `Your previous attempt failed:\n{error}\nFix it.`

### 24.4 `prompts/testgen.md`
```
Write pytest tests for this click feature. You have NOT seen the implementation; test only what the requirement document states.

Requirement document:
{instruction}

Public API signatures of click:
{public_api}

Style example from the existing click test suite:
{style_example}

Rules:
- One module. Every test is named test_r<k>_<short_description>, where R<k> is the requirement it checks. Every requirement has at least one test.
- Import any NEW names inside the test function body, not at module top level. Top-level imports of existing click names are fine.
- Use click.testing.CliRunner for command-line behaviour. Assert exact output text and exit codes stated in the document.
- Use only tmp_path for files. No network, no subprocess, no sleep, no randomness, no environment-dependent assertions.
- Between 4 and 40 tests. Test behaviour, not internal implementation details.
```

### 24.5 `prompts/adjudicate.md`
```
A reference implementation and a test were written independently from the same requirement document. The test fails. Decide who is wrong.

Requirement document:
{instruction}

Failing test:
{test_source}

Failure output:
{traceback}

Implementation patch:
{patch}

Answer:
- impl_wrong: the implementation contradicts a specific requirement. Cite it.
- test_wrong: the test asserts something the document does not state, or states differently. Cite the requirement it misreads.
- spec_ambiguous: the document allows both readings.
Give fix_instructions that tell the responsible author exactly what to change.
```

### 24.6 `prompts/second_impl_adjudicate.md`
```
An independent developer implemented a feature from the requirement document below. One of the official tests fails on their implementation. Decide whether their implementation clearly violates a specific requirement, or whether the document is ambiguous on this point.

Requirement document:
{instruction}

Failing test:
{test_source}

Failure output:
{traceback}

Their patch:
{patch}

Answer second_impl_violates_spec ONLY if you can cite the exact requirement and explain how the patch contradicts its wording. Otherwise answer spec_ambiguous.
```

### 24.7 `prompts/novelty.md`
```
Decide whether this feature already exists in the latest upstream version of click.

Feature card:
{card}

Requirement document:
{instruction}

Upstream source of related files:
{upstream_sources}

Upstream search hits for the new names and keywords:
{grep_hits}

Upstream changelog entries newer than {base_tag}:
{changes}

Answer:
- exists: upstream already provides this behaviour (under any name).
- partial: upstream provides a substantial part of it.
- novel: upstream does not provide it.
List the upstream evidence (file:line or changelog entry) for your answer.
```

### 24.8 `prompts/survivor.md`
```
A mutation was applied to a function, and the test suite did not detect it. Decide whether the mutated function behaves identically to the original for every input allowed by the requirement document (an "equivalent mutant").

Requirement document:
{instruction}

Original function:
{original}

Mutated function:
{mutated}

Answer equivalent=true only if no input allowed by the document can produce a different observable result.
```

### 24.9 Second implementer
Uses `prompts/implement.md` unchanged (with no repair feedback except edit-apply errors), sent to `--model-second`.

---

## 25. Project files (copy as-is)

### 25.1 `pyproject.toml`
```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "taskforge"
version = "0.1.0"
description = "Automated Harbor feature-task factory for pallets/click"
requires-python = ">=3.12"
dependencies = [
  "click>=8.1",
  "pydantic>=2.6",
  "jinja2>=3.1",
  "pyyaml>=6.0",
  "openai>=1.40",
  "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[project.scripts]
taskforge = "taskforge.cli:main"

[tool.hatch.build.targets.wheel]
packages = ["src/taskforge"]
```
After Day 0 install, freeze exact versions: `pip freeze --exclude-editable > requirements.lock` and commit it. `Dockerfile.pipeline` installs from the lock file.

### 25.2 `Makefile`
(Recipe lines must start with a real TAB character.)
```make
RUN_DIR ?= runs/latest

.PHONY: doctor test demo live report

doctor:
	taskforge doctor

test:
	pytest tests -q

demo:
	taskforge --llm-mode replay --run-dir runs/demo run-all

live:
	taskforge --llm-mode live --run-dir runs/live run-all

report:
	taskforge --run-dir $(RUN_DIR) report
```

### 25.3 `.env.example`
```bash
# Generator (Gemini free tier) — [VERIFY] base URL on Day 1
GEN_BASE_URL=
GEN_API_KEY=
GEN_MODEL=

# Second implementer (OpenRouter free model, different family)
SECOND_BASE_URL=https://openrouter.ai/api/v1
SECOND_API_KEY=
SECOND_MODEL=

# Optional local fallback (Ollama)
FALLBACK_BASE_URL=http://localhost:11434/v1
FALLBACK_MODEL=

# Absolute path to your local click clone (no ~)
CLICK_REPO_PATH=/home/<you>/work/click
```

### 25.4 `.gitattributes`
```
* text=auto eol=lf
*.sh text eol=lf
*.diff -text
*.patch -text
```

### 25.5 `.gitignore`
```
.env
runs/
jobs/
__pycache__/
*.pyc
.pytest_cache/
.venv/
*.egg-info/
```
`dataset/`, `evidence/`, `rejected/` and `cache/llm/` **are committed**.

### 25.6 `Dockerfile.pipeline`
```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates make \
    && rm -rf /var/lib/apt/lists/*
# Docker CLI (+ plugins) only; the daemon is the host's, via the mounted socket.  [VERIFY tag/paths]
COPY --from=docker:27-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:27-cli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins
COPY requirements.lock /opt/taskforge/requirements.lock
RUN pip install --no-cache-dir -r /opt/taskforge/requirements.lock "harbor==0.25.*"
COPY . /opt/taskforge
RUN pip install --no-cache-dir --no-deps /opt/taskforge
ENTRYPOINT []
```

### 25.7 `.github/workflows/ci.yml`
```yaml
name: ci
on: [push, pull_request]
jobs:
  unit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -e ".[dev]"
      - run: pytest tests -q
  harbor:
    needs: unit
    runs-on: ubuntu-latest
    if: ${{ hashFiles('dataset/MANIFEST.json') != '' }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -e . "harbor==0.25.*"
      - run: taskforge harbor-check --dataset dataset/
```

### 25.8 `catalog/click_categories.yaml`
```yaml
categories:
  C1: { name: "New parameter type",        behaviour_type: parse_validate,     hint: "a new click.ParamType subclass that parses and validates a value format" }
  C2: { name: "Inter-option rules",        behaviour_type: rule_enforcement,   hint: "declarative rules between parameters (requires / excludes / at-least-one)" }
  C3: { name: "Help & output formatting",  behaviour_type: output_rendering,   hint: "new information or layout in generated --help output" }
  C4: { name: "Shell completion",          behaviour_type: interaction,        hint: "completion items or behaviour for parameters" }
  C5: { name: "Invocation & context flow", behaviour_type: control_flow,       hint: "how commands are resolved or invoked, context hooks" }
  C6: { name: "Defaults & value sources",  behaviour_type: resolution_order,   hint: "where default values come from and how the source is reported" }
  C7: { name: "Testing utilities",         behaviour_type: developer_tooling,  hint: "extensions to click.testing.CliRunner or Result" }
  C8: { name: "Prompts & interaction",     behaviour_type: user_interaction,   hint: "prompt/confirm behaviour testable with CliRunner input" }
rules:
  max_cards_per_category: 3
  allowed_paths: ["src/click/"]
```

### 25.9 `MANUAL_FIXES.md` (template)
```
# Manual fixes
Every human edit to any generated output is listed here. Target: none.

| Date | Task / candidate | File | What was changed | Why | Could the pipeline do it? |
|---|---|---|---|---|---|
| — | — | — | None | — | — |
```

### 25.10 `README.md` (template)
```
# TaskForge — automated Harbor feature-task factory for pallets/click

Turns click at a pinned release commit into validated Harbor 0.25.x feature-development tasks,
with a 10-check Gauntlet (nop/oracle, mutation, flakiness, novelty, fairness, scope, variation).

## Requirements
Linux or WSL2, Docker running, git, Python 3.12, harbor 0.25.x on PATH.

## Quick start (replay — no API keys needed)
    pip install -e .
    make demo

## Fresh generation
    cp .env.example .env   # add keys
    make doctor
    make live

## Run in the standardized container
    docker build -f Dockerfile.pipeline -t taskforge .
    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" taskforge make demo

## Outputs
- dataset/   — the 5 Harbor task packages (base_commit in each task.toml)
- evidence/  — logs, scorecards, report.html
- rejected/  — rejected candidates and why

## Verify a task yourself
    harbor run -p dataset/<task> -a nop    -k 1 -o out/nop    --no-delete -y   # expect 0.0
    harbor run -p dataset/<task> -a oracle -k 1 -o out/oracle --no-delete -y   # expect 1.0

See ARCHITECTURE.md and TECHNICAL.md for design, models used and validation results.
```

---

## 26. Additional manual steps

| # | Step | Exactly what to do | What you should see |
|---|---|---|---|
| M2b | Docker/WSL memory | In Windows, create or edit `C:\Users\<you>\.wslconfig` with:<br>`[wsl2]`<br>`memory=8GB`<br>`processors=4`<br>(use about half your RAM). Then in PowerShell: `wsl --shutdown`, reopen Ubuntu | `free -h` in Ubuntu shows roughly the memory you set |
| M8b | Ollama fallback (optional) | In Ubuntu: `curl -fsSL https://ollama.com/install.sh \| sh` [VERIFY] → `ollama pull <coder model that fits your RAM>` → `curl http://localhost:11434/v1/models` | JSON listing the model |
| M9b | Lock dependencies | After M9: `pip freeze --exclude-editable > requirements.lock && git add requirements.lock` | File created |

---

## 27. Run budget (estimates — measure on Day 1 and replace with real numbers)

| Item | Estimate | Basis |
|---|---|---|
| LLM calls per candidate | 8–12 | spec 1, impl 1, tests 1, repairs ~2–4, novelty 1, second impl 1, adjudications 0–2, survivor judges 0–3 |
| LLM calls for 15 candidates | ~150–200 (+ miner 1–2) | above × 15 |
| Docker runs per candidate | ~22 | collect 1, oracle/nop 2, flakiness 6, mutants 12, second impl 1 |
| Time per Docker run | unknown until measured | depends on click's suite duration on your machine |
| Harbor official runs | 2 per candidate that passes the inner loop | nop + oracle |

Planning rule: if the free daily quota can't cover ~200 calls, run mining + building on Day 2 and the judge-heavy checks (G5, G6, survivors) on Day 3, using resume (§20.3).

---

## 28. `doctor` checks (exact)

| Check | How | OK when |
|---|---|---|
| Docker daemon | `docker info` | exit 0 |
| Docker can run | `docker run --rm hello-world` | exit 0 |
| git | `git --version` | exit 0 |
| Harbor | `harbor --version` | starts with `0.25` |
| Python | `sys.version_info` | ≥ 3.12 |
| Click clone | `CLICK_REPO_PATH` exists and `git rev-parse --verify <base_commit>^{commit}` | exit 0 |
| Config | `configs/click.yaml` loads; `base_commit` is 40 hex | valid |
| Gen key | one 1-token request to `GEN_MODEL` | HTTP 200 |
| Second key | one 1-token request to `SECOND_MODEL` | HTTP 200 |
| Fallback (optional) | `GET FALLBACK_BASE_URL/models` | HTTP 200 or `skipped` |
| `.env` safety | `git ls-files .env` | empty |
| Disk | free space in the project folder | ≥ 10 GB |

Each line prints `OK`, `WARN` or `FAIL` with a one-line fix hint. Exit code 0 only if there is no `FAIL`.

---

## 29. Logging, errors, exit codes

- `runs/<id>/pipeline.log`: one JSON object per line: `ts, level, stage, candidate, event, details`. LLM calls log `model, cache_hit, latency_ms, prompt_chars, response_chars, attempt`; never message content (that lives in the cache).
- Console: one line per stage per candidate (`cand-003 S5 implement ... OK (attempt 2)`), and a summary table at the end.
- Every exception in a candidate is caught, logged, and turns the candidate into `rejected/<id>` with `REASON.md`. A single candidate never crashes the run.
- Exit codes: `0` success · `1` unexpected error · `2` bad usage/config · `3` baseline failed (G0) · `4` fewer than `--k` candidates survived · `75` rate-limited, resume with the same command.

---

## 30. Day 1 Harbor smoke test (exact procedure)

Goal: prove the §5 templates work with real Harbor 0.25 before building the rest.

1. [AI] Write one tiny real feature by hand as a fixture (kept in `tests/fixtures/smoke/`, never shipped): a 1-requirement spec, a small patch to `src/click/`, and 2 feature tests.
2. [AI] Render it with the packager into `runs/smoke/package/`.
3. [MANUAL] Run:
   ```bash
   harbor run -p runs/smoke/package -a nop    -k 1 -o runs/smoke/nop    --no-delete -y
   harbor run -p runs/smoke/package -a oracle -k 1 -o runs/smoke/oracle --no-delete -y
   ```
   Expected: nop reward 0.0, oracle reward 1.0.
4. [MANUAL] Send the console output and the result of `find runs/smoke/nop runs/smoke/oracle -name 'reward*' -o -name '*.json' | head -50`.
5. [AI] Settle every §16 [VERIFY] item from that output and update templates, `harbor_checks.py` and TECHNICAL.md accordingly.

Nothing else is built until this passes.

---

## 31. Pipeline unit tests (`tests/`, exact list)

| File | Cases |
|---|---|
| `test_compute_reward.py` | all pass → 1.0 · one p2p fail → 0.0 · 3/4 f2p → 0.75 · missing results file → exit 1, no reward file · per-requirement breakdown counts |
| `test_results_plugin.py` | passed / failed / setup error / skipped recorded correctly (uses `pytester`) |
| `test_edits.py` | 0 matches → error · 1 match → applied · 2 matches → error · path outside `src/click/` → error · new file created |
| `test_mutation.py` | each operator changes exactly one node · non-compiling mutant skipped · only added lines mutated |
| `test_variation.py` | Jaccard, TF-IDF cosine and overlap on known inputs · selector respects constraints |
| `test_cache.py` | live writes record · replay hit returns it · replay miss raises · no API key in record |
| `test_spec_lint.py` | missing R coverage fails · banned word fails · test name without r-id fails |
| `test_package.py` | solve.sh patch equals patch.diff · `.sh` files LF + executable · task.toml has 40-char base_commit |
| `test_resume.py` | unchanged inputs skip the stage · changed prompt re-runs it |

---

## 32. What is still open (needs you, not more writing)

1. Submission deadline time and portal (M15).
2. Click release tag + 40-char commit (M7).
3. Free model names for generator and second implementer (M8).
4. The §16 [VERIFY] items — settled by the §30 smoke test on Day 1.

When these four are answered, this document has no remaining open decisions.
