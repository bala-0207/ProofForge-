"""taskforge CLI (§8). Exit codes: 0 ok · 1 error · 2 usage/config · 3 baseline · 4 too few · 75 rate limited."""
from __future__ import annotations

import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import click

from taskforge import __version__
from taskforge.config import ROOT, ConfigError, load_config
from taskforge.context import Run
from taskforge.llm.cache import Cache, CacheMiss
from taskforge.llm.client import LLM, RateLimited
from taskforge.repo.baseline import BaselineFailed
from taskforge.select import NotEnough
from taskforge.util import Logger, read_json, sha256, write_json

CHECK_IDS = ["G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"]


class Opts:
    def __init__(self, **kw):
        self.__dict__.update(kw)
        self._run: Run | None = None

    def run(self) -> Run:
        if self._run:
            return self._run
        cfg = load_config(self.config)
        for role, override in (("gen", self.model_gen), ("second", self.model_second),
                               ("fallback", self.model_fallback)):
            r = getattr(cfg.models, role)
            if override and r is not None:
                r.model_override = override
        # Absolute once: WSL can lose the cwd of a /mnt/c process while Windows edits the tree.
        run_dir = Path(self.run_dir).absolute()
        run_dir.mkdir(parents=True, exist_ok=True)
        log = Logger(run_dir / "pipeline.log", self.log_level)
        llm = LLM(cfg, self.llm_mode, Cache(Path(self.cache_dir).absolute()), self.rpm, self.seed, log)
        self._run = Run(cfg=cfg, run_dir=run_dir, log=log, llm=llm, seed=self.seed, jobs=self.jobs,
                        force=set(self.force_stage))
        meta = read_json(run_dir / "run.json", {})
        meta.update({"taskforge": __version__, "argv": sys.argv[1:], "start": time.strftime("%Y-%m-%dT%H:%M:%S"),
                     "config_hash": sha256(Path(self.config).read_text(encoding="utf-8")),
                     "llm_mode": self.llm_mode, "models": {"gen": llm.model_name("gen"),
                                                           "second": llm.model_name("second")},
                     "seed": self.seed})
        meta.setdefault("first_start", meta["start"])
        write_json(run_dir / "run.json", meta)
        return self._run


@click.group()
@click.version_option(__version__)
@click.option("--config", default=str(ROOT / "configs" / "click.yaml"), show_default=True)
@click.option("--run-dir", default="runs/latest", show_default=True)
@click.option("--cache-dir", default=str(ROOT / "cache" / "llm"), show_default=True,
              help="Replay cache. Use a run-local dir for throwaway shakedown runs.")
@click.option("--llm-mode", type=click.Choice(["live", "record", "replay"]), default="live", show_default=True)
@click.option("--model-gen", default=None, help="Overrides GEN_MODEL.")
@click.option("--model-second", default=None, help="Overrides SECOND_MODEL.")
@click.option("--model-fallback", default=None, help="Overrides FALLBACK_MODEL.")
@click.option("--rpm", default=8, show_default=True, help="Max LLM requests per minute.")
@click.option("--jobs", default=1, show_default=True, help="Parallel candidates.")
@click.option("--seed", default=42, show_default=True)
@click.option("--log-level", type=click.Choice(["INFO", "DEBUG"]), default="INFO")
@click.option("--force-stage", multiple=True, help="Re-run this stage (build, G0..G8) even if fresh.")
@click.pass_context
def cli(ctx, **kw):
    """TaskForge: turn pallets/click at a pinned commit into validated Harbor feature tasks."""
    ctx.obj = Opts(**kw)


def _each(run: Run, ids: list[str], fn) -> list:
    if run.jobs <= 1:
        return [fn(c) for c in ids]
    with ThreadPoolExecutor(run.jobs) as ex:
        return list(ex.map(fn, ids))


def _ids(run: Run, candidate: str | None, all_: bool) -> list[str]:
    if bool(candidate) == bool(all_):
        raise click.UsageError("give exactly one of --candidate ID or --all")
    return run.candidate_ids() if all_ else [candidate]


@cli.command()
@click.pass_obj
def doctor(o: Opts):
    """Check docker, git, harbor 0.25, python, click clone, keys, disk."""
    from taskforge.doctor import run_doctor
    sys.exit(run_doctor(Path(o.config)))


@cli.command()
@click.option("--repo-path", default=None, help="Local click clone (default $CLICK_REPO_PATH).")
@click.option("--commit", default=None, help="40-char base commit (default from config).")
@click.option("--flake-runs", default=None, type=int)
@click.pass_obj
def baseline(o: Opts, repo_path, commit, flake_runs):
    """S0: build the image and prove the suite is green N times."""
    import os
    from taskforge.repo.baseline import run_baseline
    if repo_path:
        os.environ["CLICK_REPO_PATH"] = repo_path
    run = o.run()
    if commit:
        if commit != run.cfg.repo.base_commit:
            raise ConfigError("--commit differs from configs/click.yaml base_commit; update the config instead")
    data = run_baseline(run.cfg, run.run_dir, flake_runs or run.cfg.gauntlet.flake_runs, run.log)
    click.echo(f"baseline OK: {data['p2p_count']} pass_to_pass tests, image {data['image']}")


@cli.command()
@click.pass_obj
def profile(o: Opts):
    """S1: AST repo map of src/click at the base commit."""
    from taskforge.repo.profiler import profile as do_profile
    run = o.run()
    rm = do_profile(run.cfg.click_repo_path, run.cfg.repo.base_commit, run.cfg.repo.src_dir, run.cfg.repo.tests_dir)
    write_json(run.run_dir / "repo_map.json", rm)
    click.echo(f"profile OK: {len(rm['modules'])} modules, {len(rm['tests'])} test files")


@cli.command()
@click.option("--upstream-ref", default="main", show_default=True)
@click.pass_obj
def upstream(o: Opts, upstream_ref):
    """S2: shallow clone of click main for novelty checks."""
    from taskforge.repo.upstream import fetch_upstream
    run = o.run()
    idx = fetch_upstream(run.cfg, run.run_dir, upstream_ref)
    click.echo(f"upstream OK: {upstream_ref}@{idx['head'][:12]}, {len(idx['public_names'])} public names")


@cli.command()
@click.option("--count", default=None, type=int)
@click.option("--categories", default="all", show_default=True, help="e.g. C1,C3,C7")
@click.pass_obj
def mine(o: Opts, count, categories):
    """S3: propose FeatureCards."""
    from taskforge.stages.miner import mine as do_mine
    run = o.run()
    cards = do_mine(run, count or run.cfg.generation.candidates, categories)
    for c in cards:
        click.echo(f"{c.id}  {c.category}  {c.kind:<15} {c.title}")


@cli.command()
@click.option("--candidate", default=None)
@click.option("--all", "all_", is_flag=True)
@click.option("--max-repair", default=None, type=int)
@click.option("--max-spec-revisions", default=None, type=int)
@click.pass_obj
def build(o: Opts, candidate, all_, max_repair, max_spec_revisions):
    """S4–S8: spec, implementation, black-box tests, repair loop, package."""
    from taskforge.stages.build import build_candidate
    run = o.run()
    if max_repair is not None:
        run.cfg.generation.max_repair = max_repair
    if max_spec_revisions is not None:
        run.cfg.generation.max_spec_revisions = max_spec_revisions
    res = _each(run, _ids(run, candidate, all_), lambda c: (c, build_candidate(run, c)))
    for cid, r in res:
        click.echo(f"{cid}  build {r['status'].upper():<4} {r.get('task_name') or r.get('reason', '')}")


@cli.command()
@click.option("--candidate", default=None)
@click.option("--all", "all_", is_flag=True)
@click.option("--mutants", default=None, type=int)
@click.option("--kill-threshold", default=None, type=float)
@click.option("--kill-basis", type=click.Choice(["any", "f2p"]), default=None)
@click.option("--flake-runs", default=None, type=int)
@click.option("--second-impl-policy", type=click.Choice(["strict", "adjudicate", "report"]), default=None)
@click.option("--skip", multiple=True, type=click.Choice(CHECK_IDS))
@click.pass_obj
def gauntlet(o: Opts, candidate, all_, mutants, kill_threshold, kill_basis, flake_runs, second_impl_policy, skip):
    """S9: G0–G8 on built candidates."""
    from taskforge.gauntlet.run import gauntlet_candidate
    run = o.run()
    g = run.cfg.gauntlet
    for name, val in (("mutants", mutants), ("kill_threshold", kill_threshold), ("kill_basis", kill_basis),
                      ("flake_runs", flake_runs), ("second_impl_policy", second_impl_policy)):
        if val is not None:
            setattr(g, name, val)
    res = _each(run, _ids(run, candidate, all_), lambda c: gauntlet_candidate(run, c, set(skip)))
    for r in res:
        click.echo(f"{r['candidate']}  gauntlet {r['status'].upper()}"
                   + (f" (failed {r['failed_check']})" if r.get("failed_check") else ""))


@cli.command("select")
@click.option("--k", default=None, type=int)
@click.option("--max-file-jaccard", default=None, type=float)
@click.option("--max-text-cosine", default=None, type=float)
@click.option("--max-test-overlap", default=None, type=float)
@click.option("--out-dir", default=str(ROOT), show_default=True, help="Where dataset/ evidence/ rejected/ go.")
@click.pass_obj
def select_cmd(o: Opts, k, max_file_jaccard, max_text_cosine, max_test_overlap, out_dir):
    """S10: G9 variation and greedy selection into dataset/."""
    from taskforge.select import select
    run = o.run()
    v = run.cfg.variation
    for name, val in (("max_file_jaccard", max_file_jaccard), ("max_text_cosine", max_text_cosine),
                      ("max_test_overlap", max_test_overlap)):
        if val is not None:
            setattr(v, name, val)
    r = select(run, k or run.cfg.generation.final_k, Path(out_dir))
    click.echo(f"selected {len(r['selected'])}: " + ", ".join(r["selected"]))


@cli.command("harbor-check")
@click.option("--dataset", "dataset_dir", default=str(ROOT / "dataset"), show_default=True)
@click.pass_obj
def harbor_check(o: Opts, dataset_dir):
    """S11: official harbor nop/oracle on every dataset task."""
    from taskforge.gauntlet.harbor_checks import check_nop, check_oracle
    ds = Path(dataset_dir)
    ev_root = ds.parent / "evidence"
    rows, bad = [], []
    for task in sorted(p for p in ds.iterdir() if (p / "task.toml").exists()):
        nop, ora = check_nop(task, ev_root / task.name), check_oracle(task, ev_root / task.name)
        rows.append({"task": task.name, "nop": nop.details["reward"], "oracle": ora.details["reward"],
                     "passed": nop.passed and ora.passed})
        click.echo(f"{task.name:<50} nop={nop.details['reward']} oracle={ora.details['reward']} "
                   f"{'OK' if rows[-1]['passed'] else 'FAIL'}")
        if not rows[-1]["passed"]:
            bad.append(task.name)
    write_json(ev_root / "harbor_check.json", {"tasks": rows, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if bad:
        raise click.ClickException(f"official check failed for: {', '.join(bad)}")


@cli.command()
@click.option("--out-dir", default=str(ROOT), show_default=True)
@click.pass_obj
def report(o: Opts, out_dir):
    """S12: evidence/summary.json, summary.md, report.html."""
    from taskforge.report.build import build_report
    run = o.run()
    paths = build_report(run, Path(out_dir))
    click.echo("report: " + ", ".join(str(p) for p in paths))


@cli.command()
@click.option("--port", default=8765, show_default=True)
@click.option("--out-dir", default=str(ROOT), show_default=True, help="Where this run's dataset/ evidence/ go.")
@click.pass_obj
def board(o: Opts, port, out_dir):
    """Live agent board: watch a run's agents in the browser (read-only). Add ?speed=30 to replay."""
    from taskforge.board import serve
    run_dir = Path(o.run_dir).absolute()
    click.echo(f"agent board for {run_dir}\n  live:   http://localhost:{port}/\n"
               f"  replay: http://localhost:{port}/?speed=30\n(Ctrl+C to stop)")
    serve(run_dir, Path(out_dir).absolute(), port)


@cli.command("run-all")
@click.option("--count", default=None, type=int)
@click.option("--k", default=None, type=int)
@click.option("--skip", multiple=True, type=click.Choice(CHECK_IDS))
@click.option("--with-harbor-check/--no-harbor-check", default=True)
@click.option("--out-dir", default=str(ROOT), show_default=True, help="Where dataset/ evidence/ rejected/ go.")
@click.pass_context
def run_all(ctx, count, k, skip, with_harbor_check, out_dir):
    """Every step in order with the same global flags."""
    o: Opts = ctx.obj
    run = o.run()
    if read_json(run.run_dir / "baseline.json", {}).get("passed") and "G0" not in run.force:
        click.echo("baseline: fresh (skipping)")
    else:
        ctx.invoke(baseline)
    for step, fname in ((profile, "repo_map.json"), (upstream, "upstream_index.json")):
        if (run.run_dir / fname).exists():
            click.echo(f"{step.name}: fresh (skipping)")
        else:
            ctx.invoke(step)
    ctx.invoke(mine, count=count)
    ctx.invoke(build, all_=True)
    ctx.invoke(gauntlet, all_=True, skip=skip)
    try:
        ctx.invoke(select_cmd, k=k, out_dir=out_dir)
    finally:
        ctx.invoke(report, out_dir=out_dir)
    if with_harbor_check:
        ctx.invoke(harbor_check, dataset_dir=str(Path(out_dir) / "dataset"))
        ctx.invoke(report, out_dir=out_dir)


def main() -> None:
    import os
    try:
        os.getcwd()
    except FileNotFoundError:  # WSL /mnt/c: Windows-side edits can invalidate a shell's cwd handle
        os.chdir(os.environ.get("PWD", str(ROOT)))
    code = 0
    try:
        cli.main(standalone_mode=False)
    except click.exceptions.Exit as e:
        code = e.exit_code
    except click.Abort:
        click.echo("Aborted.", err=True)
        code = 1
    except click.UsageError as e:
        e.show()
        code = 2
    except click.ClickException as e:
        e.show()
        code = e.exit_code
    except ConfigError as e:
        click.echo(f"config error: {e}", err=True)
        code = 2
    except BaselineFailed as e:
        click.echo(f"baseline failed: {e}", err=True)
        code = 3
    except NotEnough as e:
        click.echo(f"not enough tasks: {e}", err=True)
        code = 4
    except RateLimited as e:
        click.echo(f"Rate limited. Resume with the same command. ({e})", err=True)
        code = 75
    except CacheMiss as e:
        click.echo(f"replay cache miss: {e}", err=True)
        code = 1
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 0
    except Exception:
        traceback.print_exc()
        code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
