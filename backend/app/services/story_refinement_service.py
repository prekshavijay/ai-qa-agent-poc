"""Stores refinement runs, checks proposals against the original story, and applies them."""

from __future__ import annotations

import re
import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.requirement_analysis_agent import RequirementAnalysisAgent
from app.agents.story_refinement_agent import RefinementOutcome, StoryRefinementAgent
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.models.stories import StoryRecord, StoryRefinement
from app.schemas.refinement import (
    ApplyRefinementRequest,
    ApplyRefinementResponse,
    RefinementListResponse,
    RefinementProposal,
    RefinementResponse,
    RefinementStatus,
    StoryText,
)
from app.schemas.requirements import StoryInput
from app.services.story_service import StoryService

logger = get_logger(__name__)

_NUMBER = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_QUOTED = re.compile(r"[\"“']([^\"”']{2,80})[\"”']")
_PLACEHOLDER = re.compile(r"\[[^\[\]]{1,80}\]")


def find_assumptions(text: str, original: StoryText) -> List[str]:
    """Values in a proposed criterion that the original story does not contain.

    Numbers and quoted values must appear in the original text; [placeholders]
    are reported so the person fills them in before applying.
    """
    corpus = " ".join([original.title, original.description, *original.acceptance_criteria]).lower()
    original_numbers = set(_NUMBER.findall(corpus))
    notes: List[str] = []
    for placeholder in _PLACEHOLDER.findall(text):
        notes.append(f"Fill in {placeholder}")
    without_placeholders = _PLACEHOLDER.sub(" ", text)
    for number in _NUMBER.findall(without_placeholders):
        if number not in original_numbers:
            notes.append(f"'{number}' is not in the original story")
    for quoted in _QUOTED.findall(without_placeholders):
        if quoted.lower() not in corpus:
            notes.append(f"\"{quoted}\" is not in the original story")
    seen: set = set()
    return [n for n in notes if not (n in seen or seen.add(n))]


class StoryRefinementService:
    def __init__(
        self,
        agent: StoryRefinementAgent | None = None,
        analysis_agent: RequirementAnalysisAgent | None = None,
    ) -> None:
        self._agent = agent or StoryRefinementAgent()
        self._analysis_agent = analysis_agent or RequirementAnalysisAgent()
        self._stories = StoryService()

    async def create(self, db: Session, story_id: str) -> RefinementResponse:
        record = self._stories._require_story(db, story_id)  # noqa: SLF001
        if record.latest_analysis_version == 0:
            raise AppException(
                "Analyze the story before refining it",
                status_code=409,
                code="story_not_analyzed",
                details={"story_id": record.story_id},
            )
        original = StoryText(
            title=record.title,
            description=record.description,
            acceptance_criteria=list(record.acceptance_criteria),
        )
        outcome = await self._agent.refine(original)
        proposal = self._check_proposal(outcome, original)

        refinement = StoryRefinement(
            refinement_id=f"REF-{uuid.uuid4().hex[:10]}",
            story_record_id=record.id,
            base_analysis_version=record.latest_analysis_version,
            status=RefinementStatus.PROPOSED.value,
            provider=outcome.provider,
            provider_note=outcome.provider_note,
            original=original.model_dump(),
            reviewers=[r.model_dump(mode="json") for r in outcome.reviewers],
            findings=[f.model_dump(mode="json") for f in outcome.findings],
            proposal=proposal.model_dump(mode="json"),
        )
        db.add(refinement)
        db.commit()
        logger.info(
            "Refinement %s story_id=%s findings=%d criteria=%d provider=%s",
            refinement.refinement_id,
            record.story_id,
            len(outcome.findings),
            len(proposal.acceptance_criteria),
            outcome.provider,
        )
        return self._to_response(refinement, record)

    def list(self, db: Session, story_id: str) -> RefinementListResponse:
        record = self._stories._require_story(db, story_id)  # noqa: SLF001
        rows = db.scalars(
            select(StoryRefinement)
            .where(StoryRefinement.story_record_id == record.id)
            .order_by(StoryRefinement.id.desc())
        ).all()
        return RefinementListResponse(refinements=[self._to_response(r, record) for r in rows])

    async def apply(
        self, db: Session, story_id: str, refinement_id: str, request: ApplyRefinementRequest
    ) -> ApplyRefinementResponse:
        record, refinement = self._require_open(db, story_id, refinement_id)
        story = StoryInput(
            title=request.title,
            description=request.description,
            acceptance_criteria=request.acceptance_criteria,
            story_id=record.story_id,
            project_id=record.project_id,
        )
        analysis = await self._analysis_agent.analyze(story)
        analysis = self._stories.record_analysis(db, story, analysis)

        refinement.status = RefinementStatus.APPLIED.value
        refinement.applied_analysis_version = analysis.analysis_version
        db.commit()
        return ApplyRefinementResponse(
            refinement=self._to_response(refinement, record), analysis=analysis
        )

    def discard(self, db: Session, story_id: str, refinement_id: str) -> RefinementResponse:
        record, refinement = self._require_open(db, story_id, refinement_id)
        refinement.status = RefinementStatus.DISCARDED.value
        db.commit()
        return self._to_response(refinement, record)

    # ── helpers ─────────────────────────────────────────────────────────

    @staticmethod
    def _check_proposal(outcome: RefinementOutcome, original: StoryText) -> RefinementProposal:
        criteria = []
        for index, item in enumerate(outcome.proposal.acceptance_criteria, start=1):
            criteria.append(item.model_copy(update={
                "criterion_id": f"P{index}",
                "assumptions": find_assumptions(item.text, original),
            }))
        return outcome.proposal.model_copy(update={"acceptance_criteria": criteria})

    def _require_open(self, db: Session, story_id: str, refinement_id: str):
        record = self._stories._require_story(db, story_id)  # noqa: SLF001
        refinement = db.scalar(
            select(StoryRefinement).where(
                StoryRefinement.story_record_id == record.id,
                StoryRefinement.refinement_id == refinement_id,
            )
        )
        if refinement is None:
            raise AppException(
                "Refinement not found",
                status_code=404,
                code="refinement_not_found",
                details={"story_id": record.story_id, "refinement_id": refinement_id},
            )
        if refinement.status != RefinementStatus.PROPOSED.value:
            raise AppException(
                f"Refinement is already {refinement.status}",
                status_code=409,
                code="refinement_closed",
                details={"refinement_id": refinement_id, "status": refinement.status},
            )
        return record, refinement

    @staticmethod
    def _to_response(row: StoryRefinement, record: StoryRecord) -> RefinementResponse:
        return RefinementResponse(
            refinement_id=row.refinement_id,
            story_id=record.story_id,
            base_analysis_version=row.base_analysis_version,
            status=RefinementStatus(row.status),
            provider=row.provider,
            provider_note=row.provider_note,
            original=StoryText.model_validate(row.original),
            reviewers=row.reviewers,
            findings=row.findings,
            proposal=RefinementProposal.model_validate(row.proposal),
            applied_analysis_version=row.applied_analysis_version,
            created_at=row.created_at,
        )
