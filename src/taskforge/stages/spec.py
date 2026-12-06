"""S4: structured Spec → instruction.md (§6.3). instruction.md is always rendered, never free text."""
from __future__ import annotations

from taskforge.context import Run
from taskforge.gauntlet.docker_runner import render
from taskforge.models import FeatureCard, Spec
from taskforge.repo.profiler import compact_map

REQUIRED_CONSTRAINTS = ["All existing behaviour not mentioned here must keep working.",
                        "The repository is at /app."]


def write_spec(run: Run, card: FeatureCard, revision_note: str = "") -> Spec:
    revision = ""
    if revision_note:
        revision = ("A previous version of this document was ambiguous. Resolve this ambiguity by "
                    f"stating the expected behaviour explicitly:\n{revision_note}")
    spec = run.llm.ask("gen", "spec", {
        "card": card.model_dump_json(indent=2),
        "repo_map": compact_map(run.repo_map),
        "target_sources": run.sources_text(card.target_files),
        "revision_section": revision,
    }, Spec, candidate=card.id, stage="S4")
    for c in REQUIRED_CONSTRAINTS:
        if not any(c.lower() in x.lower() for x in spec.constraints):
            spec.constraints.append(c)
    return spec


def render_instruction(spec: Spec) -> str:
    return render("instruction.md.j2", spec=spec)
