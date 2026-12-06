import json

from conftest import TEMPLATES


def test_outcomes_recorded(pytester, monkeypatch):
    pytester.makepyfile(tf_results_plugin=(TEMPLATES / "tf_results_plugin.py").read_text())
    pytester.makepyfile(test_sample="""
        import pytest

        @pytest.fixture
        def broken():
            raise RuntimeError("setup boom")

        def test_ok():
            assert True

        def test_bad():
            assert False

        def test_setup_error(broken):
            pass

        @pytest.mark.skip(reason="no")
        def test_skipped():
            pass
    """)
    out = pytester.path / "results.json"
    monkeypatch.setenv("TF_RESULTS", str(out))
    monkeypatch.syspath_prepend(str(pytester.path))
    pytester.runpytest("-p", "tf_results_plugin", "test_sample.py")
    res = json.loads(out.read_text())
    assert res["test_sample.py::test_ok"] == "passed"
    assert res["test_sample.py::test_bad"] == "failed"
    assert res["test_sample.py::test_setup_error"] == "failed"
    assert res["test_sample.py::test_skipped"] == "skipped"
