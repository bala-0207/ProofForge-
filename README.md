# TaskForge: automated Harbor feature-task factory for pallets/click

TaskForge takes click at a pinned release commit and turns it into validated Harbor 0.25.x feature-development tasks. Each candidate task has to pass a 10-check Gauntlet before it can ship: Harbor nop and oracle, mutation, flakiness, upstream novelty, a second implementer, spec lint, scope and variation.

- Base: click **8.5.1** at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Team: COGNIFORCE
- Design: [ARCHITECTURE.md](ARCHITECTURE.md) · Write-up: [TECHNICAL.md](TECHNICAL.md)

## Requirements
- Linux or WSL2
- Docker running
- git
- Python 3.12
- `harbor` 0.25.x on PATH

## Quick start (replay: no API keys needed)
    pip install -e ".[dev]"
    make demo

`make demo` re-generates every candidate from the committed LLM cache in `cache/llm/`. A cache miss is a hard error, never a silent live call. It then re-runs every Docker check and every Harbor check for real.

## Check that everything works (no API credits)
    make test     # unit tests, ~5 s, no Docker
    make e2e      # whole pipeline, real git + Docker + Harbor, scripted model, ~10–20 min

`make e2e` runs `run-all` on one scripted feature. It checks every stage: mine → build → G0–G8 → select/G9 → report → official `harbor run` nop=0 / oracle=1. Then it runs the pipeline again in replay mode with no model at all, to prove the cache reproduces the task. Output goes to `runs/e2e/`, never to `dataset/`. It ends with `E2E OK: ...`.

## Fresh generation
    cp .env.example .env        # add keys, set CLICK_REPO_PATH
    make doctor
    make live

**Free-tier shakedown (OpenRouter).** `:free` models allow 50 requests a day, so a shakedown run should use one or two candidates and a throwaway cache:

    taskforge --run-dir runs/shake --cache-dir runs/shake/cache mine --count 2
    taskforge --run-dir runs/shake --cache-dir runs/shake/cache build --all

When the provider is out of quota, the command exits with code 75. Run the same command again later to resume: finished stages are skipped.

## Watch the agents work: the live agent board
TaskForge is a team of AI agents plus automated inspectors. The board shows each one working in real time, in your browser:

    make board                      # then open http://localhost:8765/

| Part of the screen | What it shows |
|---|---|
| Top bar | LIVE / REPLAY / RUN COMPLETE, the run clock, and which model writes and which one checks |
| Counters | candidates, built (oracle 1.0), passed all checks, shipped, AI answers, answers from cache, Docker test runs |
| Agent cards | 11 agents. **Blue, pulsing**: working now, with what it is doing, for which candidate and for how long. **Green**: last job done. **Red**: it flagged a failure. |
| "What's happening" feed | every answer, test run, repair, check result and model switch, newest first |
| Candidate grid | one row per candidate. Spec → Code → Tests → Oracle → the checks in the order they run → Shipped. **↻** means the task is being repaired. |

The board only reads the run's log; it never starts or changes a run. Start a run in a second terminal (`make live` or `make quick`), and the board picks it up within a second. To watch a different run: `make board RUN_DIR=runs/quick`.

**Replay a finished run fast** (for demos): open `http://localhost:8765/?speed=30`. The whole run plays back 30× faster, so a 1-hour run takes about 2 minutes.

| Agent | Job | Its prompt |
|---|---|---|
| Repo Analyst | proves click's 2,434 tests pass at the pinned commit | none: runs Docker |
| Feature Scout | proposes features click does not have | `prompts/miner.md` |
| Spec Writer | writes `instruction.md` with numbered requirements | `prompts/spec.md` |
| Implementer | writes the reference solution as search/replace edits | `prompts/implement.md` |
| Test Author | writes hidden tests from the spec only, never the code | `prompts/testgen.md` |
| Test Runner | runs all tests in Docker; failures go back for repair | none |
| Adjudicator | decides whether the code or the test is wrong | `prompts/adjudicate.md` |
| Gauntlet Inspector | Harbor nop/oracle, mutants, flakiness, spec lint, scope | none |
| Novelty Judge | checks click's latest code does not already have it | `prompts/novelty.md` |
| Second Implementer | a different AI family solves the task from the spec alone | `prompts/implement.md`, `prompts/second_impl_adjudicate.md` |
| Curator | keeps the 5 most different tasks that passed everything | none |

## A 20-minute demo run
    make quick                      # 4 candidates, keeps the best 2, about 20 minutes
    make board RUN_DIR=runs/quick   # in a second terminal

Its outputs go to `runs/quick/out/`, so the real `dataset/` is never touched.

## Prompts: how to change what the agents do
Each AI agent's instructions are one Markdown file in `prompts/`. Words in `{braces}` are filled in by the pipeline (the source code, the spec, the JSON schema) and must stay. Every prompt ends by asking for JSON matching `{schema}`, and the reply is validated.

To change an agent's behaviour, edit its file and rerun the same command. Each stage remembers a hash of its prompt, so only the stages whose prompt changed run again; everything else is reused. Run `make test` afterwards.

## Choosing models
Set these in `.env` (copy `.env.example`):

| Role | Variables | Default here |
|---|---|---|
| Writer (every agent above) | `GEN_BASE_URL`, `GEN_API_KEY`, `GEN_MODEL` | Google AI Studio `gemini-3.5-flash` (free tier) |
| Second implementer, a different model family | `SECOND_*` | OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` |
| Backup writer, used only when the writer is rate-limited | `FALLBACK_*` | OpenRouter Nemotron |

For one run only: `taskforge --model-gen <model> --model-second <model> --model-fallback <model> run-all`. Check the setup with `taskforge doctor`; it sends one tiny request to each model.

## Run in the standardized container
    docker build -f Dockerfile.pipeline -t taskforge .
    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" taskforge make demo

## Outputs
- `dataset/`: the 5 Harbor task packages (`base_commit` is in each `task.toml`) plus `MANIFEST.json`
- `evidence/`: per-task logs and check results, `report.html`, `summary.json`, `summary.md`
- `rejected/`: rejected candidates and why

## Verify a task yourself
    harbor run -p dataset/<task> -a nop    -k 1 -o out/nop    --no-delete -y   # expect 0.0
    harbor run -p dataset/<task> -a oracle -k 1 -o out/oracle --no-delete -y   # expect 1.0

## Pipeline commands
    taskforge doctor | baseline | profile | upstream | mine | build | gauntlet | select | harbor-check | report | run-all

Exit codes:

| Code | Meaning |
|---|---|
| 0 | ok |
| 1 | error |
| 2 | usage or config error |
| 3 | baseline not green |
| 4 | fewer than k tasks survived |
| 75 | rate limited (rerun to resume) |
