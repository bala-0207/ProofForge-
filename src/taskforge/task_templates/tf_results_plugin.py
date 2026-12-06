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
