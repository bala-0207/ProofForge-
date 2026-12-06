# TaskForge: technical explanation

> Sections 6–8 are filled from `evidence/summary.md` after the final (Gemini) run. Until then they say so. No number in this file is an estimate.

## 1. Problem and approach
Hand-written coding benchmarks don't scale, and their validity is rarely proven. TaskForge automates both parts:
- **Making tasks.** It mines feature ideas from a pinned click release, writes a spec, then has the implementation and the tests written independently from that spec.
- **Proving them valid.** It runs every candidate through a Gauntlet of ten checks. Only candidates that survive every check ship.

## 2. Design decisions
- **Independent implementation and tests.** The test author sees only `instruction.md` and public signatures, never the patch. When the oracle scores 1.0, two independent artifacts written from the same spec agree, which is evidence the spec is clear.
- **Search/replace edits.** Every search string must match exactly once. Apply errors are fed back to the model verbatim. Only `src/click/**` may change.
- **Embedded patch.** `solve.sh` carries the patch in a heredoc, so it does not depend on where Harbor mounts `solution/`. The packager asserts it is byte-identical to `patch.diff`.
- **Anti-tamper `test.sh`.** It restores click's `tests/` from `base_commit`, runs `git clean`, then copies in the hidden feature tests.
- **Single-commit image history.** The task image fetches only `base_commit`, so the agent cannot read future upstream commits.
- **Exact reward formula.**
  - Any regression failure gives a reward of 0.
  - Otherwise the reward is the share of feature tests that pass.
  - If the results file is missing, no reward is written, which Harbor records as null (an environment crash).
- **Two runners.**
  - The inner loop is `docker run --network none`, running the same `test.sh` for repair, mutation and flakiness checks.
  - The official runner uses the exact `harbor run` commands from the guidelines.
- **Repairs build on the previous attempt.** The OpenRouter shakedown showed the failure mode.
  - Each repair was rewritten from base, so it kept dropping earlier fixes (the `__init__` export, `convert_type`).
  - Now the implementer sees the worktree with its last patch applied and sends only further edits.
  - The test author is shown its previous module.
- **Mechanical errors do not spend a repair attempt.** An edit that fails to apply, or a test module that breaks the static rules, gets one immediate retry carrying the error.
- **Mixed verdicts.** With `impl_wrong`, the adjudicator also names failing tests that assert behaviour the spec does not state (`test_fix_instructions`). Both sides are repaired in the same attempt. This keeps over-specified tests out of the hidden suite.
- **Stable prompts.** Object addresses and pytest durations in test output are masked before a prompt is hashed. Otherwise every adjudicator prompt is unique per run, and `--llm-mode replay` would miss the cache.
- **Live agent board.** `taskforge board` serves a read-only page that follows `pipeline.log`. It shows 11 agent cards, a live feed and the candidate × check grid. `?speed=30` replays a finished run. It uses only the standard library and never controls a run.
- **G6 survives an exhausted quota.** With the report-only policy, a rate-limited second implementer is recorded as "not run" instead of stopping the whole run.
- **Hidden test file name.** The feature test file is named `test_tf_<slug>.py`. The prefix means it can never overwrite one of click's own test modules.
- **Mutation kill basis is `f2p`.** A mutant counts as killed only when a *feature* test catches it, so old click tests cannot inflate the score. Each mutant therefore runs only the feature tests, about 2 s instead of about 13 s for the full suite. The baseline already proves the 2434 regression tests are stable. This deliberately changes ARCHITECTURE.md's original `any` default.

## 3. Assumptions and settled [VERIFY] items

| Item | Answer | Source |
|---|---|---|
| Base | click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (newest stable tag on 2026-12-04) | `git ls-remote --tags` |
| Click `requires-python` | `>=3.10`; task image `python:3.12-slim` | click `pyproject.toml` at 8.5.1 |
| Test dependency | `pytest==9.0.2` (dependency group `tests`, pinned via `uv.lock`) | click `uv.lock` at 8.5.1 |
| Click pytest config | `filterwarnings = error`, `addopts = -m 'not stress'` | click `pyproject.toml` |
| Changelog | `CHANGES.md` (not `.rst`) | click repo at 8.5.1 |
| License | BSD-3-Clause | click `pyproject.toml`, `LICENSE.txt` |
| Harbor | 0.25.0 | `harbor --version` |
| Harbor `[metadata]` | free-form dict, so `base_commit` and other extra keys are accepted | `harbor/models/task/config.py` |
| `version = "1.0"` | accepted as a legacy alias of `schema_version` | same |
| Tests location, reward file | tests are uploaded to `/tests`. `test.sh` runs through its shebang. The reward goes to `/logs/verifier/reward.txt`. With no reward file, `verifier_result` is null. | `harbor/verifier/verifier.py` |
| Oracle | uploads `solution/` to `/solution` and runs `/solution/solve.sh`; cwd is the image WORKDIR (`/app`) | `harbor/agents/oracle.py` |
| `-o` output layout | `<out>/<job>/<task>__<id>/verifier/reward.txt`; `result.json` → `verifier_result.rewards.reward` | `harbor/models/trial/paths.py` |
| Verifier network | `[verifier] network_mode = "no-network"` | `harbor/models/task/config.py` |
| Thresholds | ARCHITECTURE.md defaults: kill rate ≥ 0.8; file Jaccard ≤ 0.5; TF-IDF cosine ≤ 0.45; test-identifier overlap ≤ 0.3 | `configs/click.yaml` |

## 4. Reused components
These are used as-is: Harbor 0.25, click (the target, and also our CLI), pytest, Docker, the `openai` Python SDK (OpenAI-compatible endpoints), pydantic, jinja2, PyYAML, python-dotenv, uv (venv and Python management), and OBS (video).

## 5. Models and tools declaration

| Role | Model | Provider | Run |
|---|---|---|---|
| Generator (miner, spec, implementer, test author, adjudicator, novelty judge) | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter free tier | shakedown runs only (not committed) |
| Second implementer (different family) | `google/gemma-4-31b-it:free` | OpenRouter free tier | shakedown runs only |
| Generator, final submitted run | `gemini-3.5-flash` | Google AI Studio free tier, OpenAI-compatible endpoint (`seed` is not sent: that endpoint rejects it) | final |
| Second implementer, final run | `nvidia/nemotron-3-ultra-550b-a55b:free` (not the Google family) | OpenRouter free tier | final |
| Backup generator, used only on rate limits | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter free tier | final |
| Coding assistant | Claude (Anthropic), used through Claude Code to write the pipeline source | Anthropic | development only, never inside the pipeline |

## 6. Task variation strategy
- **Catalogue axes.** There are eight categories (C1–C8), each tied to one behaviour type. The miner may produce at most 3 cards per category.
- **G9 at selection.** All selected tasks must be in different categories, cover at least 4 behaviour types, and pass the pairwise file-Jaccard, TF-IDF and test-identifier limits.
- **Actual values:** *filled from `evidence/variation.json` after the final run.*

## 7. Validation method and results
*Filled from `evidence/summary.md` after the final run: a table of the 5 tasks × G0–G9.*

## 8. Failure cases
*Summary of `rejected/` after the final run.*

## 9. Manual fixes
See [MANUAL_FIXES.md](MANUAL_FIXES.md).

## 10. Limitations and next steps
- G6 (second implementer) runs with policy `report` because of the schedule: the result is recorded but does not gate the task. `--second-impl-policy adjudicate` is implemented and can gate it.
- The survivor judge (`--judge-survivors`) was cut. Survivors are listed in the report instead.
- The mutation sample size is small (12 mutants per task).
- Adapters for other repositories (for example zod or jsoncpp) are not written: the design is repository-agnostic, but the catalogue and profiler are click-specific.

## 11. How to reproduce
`make demo`, or inside the standardized container, as described in the README.
