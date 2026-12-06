# ProofForge

**ProofForge turns a real open-source repository into verified coding tasks for testing AI models.**
It reads [pallets/click](https://github.com/pallets/click), invents new features, and packages each one as a Harbor 0.25 task. A task ships only after it passes 10 automated checks.

The Python package and command are named `taskforge` (the project's code name).

| | |
|---|---|
| Team | COGNIFORCE |
| Team leader | G. Balamurughan |
| Hackathon | Innodata Hackathon, Track 1 |
| Source repo | click **8.5.1**, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Demo video | [`cogniforce-1.mp4`](cogniforce-1.mp4) |
| Idea deck | [`deck/ProofForge_Idea_Submission.pdf`](deck/ProofForge_Idea_Submission.pdf) |
| Technical write-up | [TECHNICAL.md](TECHNICAL.md) |
| Full design | [ARCHITECTURE.md](ARCHITECTURE.md) |

## Current status

- The pipeline, all 10 checks, the live agent board and the test suite are built.
- `make e2e` runs the whole pipeline end to end on one scripted feature and passes every check (Harbor nop = 0.0, oracle = 1.0).
- The run that generates the final 5-task dataset is not finished yet. `dataset/` is empty for now. `evidence/` and `rejected/` hold an earlier run in which every build failed with an API error (HTTP 400).

## How it works

1. **Baseline.** Prove click's own 2,434 tests all pass at the pinned commit.
2. **Ideas.** An AI feature scout proposes features click does not have.
3. **Spec.** An AI spec writer turns each idea into a numbered, testable spec (`instruction.md`).
4. **Code and tests, kept apart.** One AI writes the reference solution. Another writes the hidden tests from the spec alone, without seeing the code.
5. **Repair.** Tests run in Docker. If they fail, an adjudicator decides whether the code or the test is wrong, and that part is repaired.
6. **Gauntlet.** The candidate must pass all 10 checks below.
7. **Select.** The 5 most varied survivors become the dataset.

| Check | What it proves |
|---|---|
| G0 Baseline | click's existing tests pass before and after the change |
| G1 Harbor nop | an empty answer scores 0.0 |
| G2 Harbor oracle | the reference answer scores 1.0 |
| G3 Mutation | the hidden tests catch broken versions of the solution |
| G4 Flakiness | the tests give the same result on repeated runs |
| G5 Novelty | the newest click does not already have the feature |
| G6 Second implementer | an AI from a different model family can also solve it from the spec |
| G7 Spec lint | the spec is clear and complete |
| G8 Scope and safety | the solution only touches what the task needs |
| G9 Variation | the final tasks differ from each other |

## Requirements

- Linux, or WSL2 on Windows
- Docker, running
- git
- Python 3.12 or newer
- `harbor` 0.25.x on your PATH (`pip install "harbor==0.25.*"`)

## Setup (one command)

```bash
pip install -e ".[dev]"
```

## Run it

| Command | What it does | Needs API keys? |
|---|---|---|
| `make test` | unit tests, about 5 seconds, no Docker | No |
| `make e2e` | the full pipeline with a scripted model: git, Docker and Harbor all real, 10 to 20 minutes | No |
| `make demo` | replays a run from the saved AI answers in `cache/llm/` | No |
| `make live` | a fresh run with real AI models | Yes |
| `make quick` | a smaller live run: 4 candidates, keeps the best 2, about 20 minutes | Yes |
| `make board` | opens the live agent board at <http://localhost:8765/> | No |

`make demo` needs the saved answers from a finished run. A missing answer stops the run with an error; it never calls an AI model silently.

### Fresh run with your own keys

```bash
cp .env.example .env      # paste your keys into .env; never commit it
make doctor               # checks Docker, Harbor and each model
make live
```

The default models are free tier: Google AI Studio `gemini-3.5-flash` writes everything. OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` is the second implementer and the backup writer. If a provider runs out of quota, the run stops with exit code 75. Run the same command again later and it resumes where it stopped.

### Watch the agents

Start a run in one terminal and `make board` in another. The board shows all 11 agents working, a feed of every event, and one row per candidate task. It only reads the run's log and never changes the run. Add `?speed=30` to the address to replay a finished run 30 times faster.

### Run inside the standard container

```bash
docker build -f Dockerfile.pipeline -t taskforge .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" taskforge make demo
```

## Check a task yourself

```bash
harbor run -p dataset/<task> -a nop    -k 1 -o out/nop    --no-delete -y   # expect 0.0
harbor run -p dataset/<task> -a oracle -k 1 -o out/oracle --no-delete -y   # expect 1.0
```

## What's in this repository

| Path | Contents |
|---|---|
| `src/taskforge/` | the pipeline, the checks and the live board |
| `prompts/` | one Markdown prompt per AI agent |
| `configs/` | the source repo, pinned commit and thresholds |
| `catalog/` | the feature categories the scout draws from |
| `cache/llm/` | saved AI answers, used for replay |
| `dataset/` | the final Harbor tasks, plus `MANIFEST.json` |
| `evidence/` | check results, `report.html`, `summary.md` |
| `rejected/` | every rejected candidate and the reason |
| `tests/` | unit tests and the end-to-end test |
| `deck/` | the idea-submission deck (PDF and PPTX) |
| [MANUAL_FIXES.md](MANUAL_FIXES.md) | every human edit to generated output (target: none) |

## Models and tools used

- **AI models:** Gemini 3.5 Flash (Google AI Studio, free tier) and NVIDIA Nemotron 3 Ultra (OpenRouter, free tier)
- **Tools:** Python, Docker, Harbor 0.25, pytest, git
- **Coding assistant:** Claude (Anthropic), used through Claude Code to write the pipeline source; never used inside the pipeline

Each model's role, and every tool, is listed in [TECHNICAL.md](TECHNICAL.md#5-models-and-tools-declaration).
