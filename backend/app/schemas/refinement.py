"""Schemas for EGM-style story refinement.

Independent reviewers ("goldfish") each read only the story text through one
lens. A resolver ("elephant") reads the story plus every finding and proposes
a clearer story. The person decides what to apply; applying re-runs the
analysis and stores a new story version.
"""

from datetime import datetime
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.requirements import RequirementAnalysisResponse


class ReviewerKind(str, Enum):
    AMBIGUITY = "ambiguity"
    TESTABILITY = "testability"
    COMPLETENESS = "completeness"
    SCOPE = "scope"


class FindingSeverity(str, Enum):
    MAJOR = "major"
    MINOR = "minor"


class RefinementStatus(str, Enum):
    PROPOSED = "proposed"
    APPLIED = "applied"
    DISCARDED = "discarded"


# ── LLM output schemas (structured outputs) ────────────────────────────────


class ReviewerFindingOutput(BaseModel):
    severity: FindingSeverity
    quote: str = Field(description="Exact text copied from the story that has the problem.")
    issue: str = Field(description="What is wrong, in one sentence.")
    suggestion: str = Field(description="How to fix it without inventing facts.")


class ReviewerOutput(BaseModel):
    findings: List[ReviewerFindingOutput]


class ResolverCriterionOutput(BaseModel):
    text: str = Field(description="One acceptance criterion, in Given/When/Then form.")
    finding_ids: List[str] = Field(description="IDs of the findings this criterion addresses.")


class ResolverQuestionOutput(BaseModel):
    question: str
    finding_ids: List[str]


class ResolverOutput(BaseModel):
    title: str
    description: str
    acceptance_criteria: List[ResolverCriterionOutput]
    open_questions: List[ResolverQuestionOutput]


# ── API schemas ────────────────────────────────────────────────────────────


class RefinementFinding(BaseModel):
    finding_id: str
    reviewer: ReviewerKind
    severity: FindingSeverity
    quote: str
    issue: str
    suggestion: str


class ReviewerRun(BaseModel):
    reviewer: ReviewerKind
    status: Literal["completed", "not_run"]
    finding_count: int = 0
    dropped_ungrounded: int = Field(
        default=0, description="Findings dropped because their quote is not in the story."
    )
    error: Optional[str] = None


class ProposedCriterion(BaseModel):
    criterion_id: str
    text: str
    finding_ids: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(
        default_factory=list,
        description="Values in this criterion that the original story does not state.",
    )


class OpenQuestion(BaseModel):
    question: str
    finding_ids: List[str] = Field(default_factory=list)


class RefinementProposal(BaseModel):
    title: str
    description: str
    acceptance_criteria: List[ProposedCriterion]
    open_questions: List[OpenQuestion]


class StoryText(BaseModel):
    title: str
    description: str
    acceptance_criteria: List[str]


class RefinementResponse(BaseModel):
    refinement_id: str
    story_id: str
    base_analysis_version: int
    status: RefinementStatus
    provider: str
    provider_note: str
    original: StoryText
    reviewers: List[ReviewerRun]
    findings: List[RefinementFinding]
    proposal: RefinementProposal
    applied_analysis_version: Optional[int] = None
    created_at: datetime


class RefinementListResponse(BaseModel):
    refinements: List[RefinementResponse]


class ApplyRefinementRequest(BaseModel):
    """The story text the person chose, from the proposal and their own edits."""

    title: str = Field(..., min_length=1, max_length=300)
    description: str = Field(default="", max_length=20000)
    acceptance_criteria: List[str] = Field(default_factory=list, max_length=50)


class ApplyRefinementResponse(BaseModel):
    refinement: RefinementResponse
    analysis: RequirementAnalysisResponse
