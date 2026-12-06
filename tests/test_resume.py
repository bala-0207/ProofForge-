from taskforge.context import CandState, input_hash
from taskforge.llm import client


def test_unchanged_inputs_skip_and_changed_prompt_reruns(tmp_path, monkeypatch):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "spec.md").write_text("v1 {schema}")
    monkeypatch.setattr(client, "PROMPTS_DIR", prompts)
    st = CandState(tmp_path / "cand")
    h1 = input_hash("build", client.prompt_hash("spec"), "model")
    assert not st.fresh("build", h1)
    st.mark("build", h1, "ok", task_name="t")
    assert CandState(tmp_path / "cand").fresh("build", h1)       # survives a restart
    (prompts / "spec.md").write_text("v2 {schema}")
    h2 = input_hash("build", client.prompt_hash("spec"), "model")
    assert h2 != h1 and not CandState(tmp_path / "cand").fresh("build", h2)


def test_force_stage_reruns(tmp_path):
    st = CandState(tmp_path / "c")
    st.mark("G3", "h", "pass")
    assert not CandState(tmp_path / "c", force={"G3"}).fresh("G3", "h")
