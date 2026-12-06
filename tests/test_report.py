import json

from taskforge.context import Run
from taskforge.report.build import build_report
from taskforge.util import NULL_LOGGER


def test_empty_run_renders_empty_state(cfg, tmp_path):
    run = Run(cfg=cfg, run_dir=tmp_path / "run", log=NULL_LOGGER)
    (tmp_path / "run").mkdir()
    paths = build_report(run, tmp_path / "out")
    html = (tmp_path / "out" / "evidence" / "report.html").read_text()
    assert "No task has passed every check yet." in html
    assert json.loads((tmp_path / "out" / "evidence" / "summary.json").read_text())["metrics"]["candidates"] == 0
    assert len(paths) == 3
