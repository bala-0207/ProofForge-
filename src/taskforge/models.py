"""Pydantic schemas for every model output and pipeline artifact (§21)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Category = Literal["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]
BehaviourType = Literal["parse_validate", "rule_enforcement", "output_rendering",
                        "interaction", "control_flow", "resolution_order",
                        "developer_tooling", "user_interaction"]


class FeatureCard(BaseModel):
    id: str = ""  # assigned by the miner (cand-NNN); the model may leave it empty
    title: str = Field(max_length=80)
    category: Category
    behaviour_type: BehaviourType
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
    code: str
    expected_output: str
    exit_code: int | None = None


class Spec(BaseModel):
    title: str
    background: str
    requirements: list[Requirement] = Field(min_length=3, max_length=8)
    public_api: list[str] = Field(min_length=1)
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

    @model_validator(mode="after")
    def _not_empty(self) -> "EditSet":
        # Without this, any stray {} in a reply validates as "no change".
        if not self.edits and not self.new_files:
            raise ValueError("edits and new_files are both empty: give at least one edit")
        return self


class TestFile(BaseModel):
    __test__ = False  # not a pytest class
    content: str = Field(min_length=20)


class AdjudicatorVerdict(BaseModel):
    verdict: Literal["impl_wrong", "test_wrong", "spec_ambiguous"]
    cited_requirement: str | None = None
    reasoning: str
    fix_instructions: str
    test_fix_instructions: str = ""  # with impl_wrong: failing tests that also assert unstated behaviour


class SecondImplVerdict(BaseModel):
    verdict: Literal["second_impl_violates_spec", "spec_ambiguous"]
    cited_requirement: str | None = None
    reasoning: str


class NoveltyVerdict(BaseModel):
    verdict: Literal["novel", "exists", "partial"]
    evidence: list[str]
    reasoning: str


class SurvivorVerdict(BaseModel):
    equivalent: bool
    reasoning: str


class CheckResult(BaseModel):
    id: str
    passed: bool
    details: dict
    evidence_path: str = ""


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
