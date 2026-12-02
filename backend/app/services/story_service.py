"""Stores user stories and keeps every requirement analysis as a numbered version."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import List, Optional, Set

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.models.stories import StoryAnalysis, StoryRecord, StoryRequirement
from app.models.test_case_management import TestCaseRecord
from app.schemas.requirements import RequirementAnalysisResponse, StoryInput
from app.schemas.stories import (
    StoredAnalysisResponse,
    StoryAnalysisVersionSummary,
    StoryDetailResponse,
    StoryListResponse,
    StorySummaryResponse,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class StoredRequirementIds:
    """Requirement and acceptance-criterion IDs of one stored analysis version."""

    version_number: int
    requirement_ids: Set[str]
    criterion_ids: Set[str]


class StoryService:
    """Persistence for stories and their analysis history."""

    # ── writes ──────────────────────────────────────────────────────────

    def record_analysis(
        self,
        db: Session,
        story: StoryInput,
        analysis: RequirementAnalysisResponse,
        *,
        source: Optional[str] = None,
        external_url: Optional[str] = None,
    ) -> RequirementAnalysisResponse:
        """Save the story and its analysis; return the analysis with its version.

        Re-analyzing identical story text with an identical result reuses the
        latest version instead of creating a new one.
        """
        record = self._find_story(db, analysis.story_id)
        if record is None:
            record = StoryRecord(story_id=analysis.story_id, latest_analysis_version=0)
            db.add(record)

        record.project_id = story.project_id
        record.title = story.title
        record.description = story.description
        record.acceptance_criteria = list(story.acceptance_criteria)
        if source:
            record.source = source
            record.external_url = external_url

        fingerprint = self._fingerprint(story, analysis)
        latest = self._latest_analysis(db, record) if record.id is not None else None
        if latest is not None and latest.fingerprint == fingerprint:
            db.commit()
            return analysis.model_copy(update={"analysis_version": latest.version_number})

        version_number = record.latest_analysis_version + 1
        result = analysis.model_copy(update={"analysis_version": version_number})
        stored = StoryAnalysis(
            version_number=version_number,
            title=story.title,
            description=story.description,
            acceptance_criteria=list(story.acceptance_criteria),
            analysis_status=analysis.analysis_status.value,
            provider=analysis.provider,
            result=result.model_dump(mode="json"),
            fingerprint=fingerprint,
            requirements=self._requirement_rows(analysis),
        )
        record.analyses.append(stored)
        record.latest_analysis_version = version_number
        db.commit()
        logger.info(
            "Stored analysis story_id=%s version=%d requirements=%d",
            record.story_id,
            version_number,
            len(stored.requirements),
        )
        return result

    def delete_story(self, db: Session, story_id: str) -> None:
        record = self._require_story(db, story_id)
        test_cases = self._test_case_count(db, record.story_id)
        if test_cases:
            raise AppException(
                "Story has saved test cases and cannot be deleted",
                status_code=409,
                code="story_has_test_cases",
                details={"story_id": record.story_id, "test_case_count": test_cases},
            )
        db.delete(record)
        db.commit()

    # ── reads ───────────────────────────────────────────────────────────

    def list_stories(self, db: Session) -> StoryListResponse:
        records = db.scalars(
            select(StoryRecord).order_by(StoryRecord.updated_at.desc(), StoryRecord.id.desc())
        ).all()
        counts = dict(
            db.execute(
                select(TestCaseRecord.story_id, func.count()).group_by(TestCaseRecord.story_id)
            ).all()
        )
        summaries: List[StorySummaryResponse] = []
        for record in records:
            latest = self._latest_analysis(db, record)
            summaries.append(
                StorySummaryResponse(
                    story_id=record.story_id,
                    source=record.source,
                    external_url=record.external_url,
                    project_id=record.project_id,
                    title=record.title,
                    latest_analysis_version=record.latest_analysis_version,
                    latest_analysis_status=latest.analysis_status if latest else None,
                    requirement_count=len(latest.requirements) if latest else 0,
                    test_case_count=counts.get(record.story_id, 0),
                    updated_at=record.updated_at,
                )
            )
        return StoryListResponse(stories=summaries)

    def get_story(self, db: Session, story_id: str) -> StoryDetailResponse:
        record = self._require_story(db, story_id, load_history=True)
        latest = record.analyses[-1] if record.analyses else None
        return StoryDetailResponse(
            story_id=record.story_id,
            source=record.source,
            external_url=record.external_url,
            project_id=record.project_id,
            title=record.title,
            description=record.description,
            acceptance_criteria=list(record.acceptance_criteria),
            latest_analysis_version=record.latest_analysis_version,
            test_case_count=self._test_case_count(db, record.story_id),
            created_at=record.created_at,
            updated_at=record.updated_at,
            versions=[
                StoryAnalysisVersionSummary(
                    version_number=item.version_number,
                    analysis_status=item.analysis_status,
                    provider=item.provider,
                    requirement_count=len(item.requirements),
                    created_at=item.created_at,
                )
                for item in reversed(record.analyses)
            ],
            latest_analysis=(
                RequirementAnalysisResponse.model_validate(latest.result) if latest else None
            ),
        )

    def get_analysis(
        self, db: Session, story_id: str, version_number: int
    ) -> StoredAnalysisResponse:
        record = self._require_story(db, story_id)
        stored = self._find_analysis(db, record, version_number)
        if stored is None:
            raise AppException(
                "Analysis version not found",
                status_code=404,
                code="analysis_version_not_found",
                details={"story_id": record.story_id, "version_number": version_number},
            )
        return StoredAnalysisResponse(
            story_id=record.story_id,
            version_number=stored.version_number,
            created_at=stored.created_at,
            title=stored.title,
            description=stored.description,
            acceptance_criteria=list(stored.acceptance_criteria),
            analysis=RequirementAnalysisResponse.model_validate(stored.result),
        )

    def stored_requirement_ids(
        self, db: Session, story_id: str, version_number: Optional[int]
    ) -> Optional[StoredRequirementIds]:
        """IDs from a stored analysis, or None when the story was never stored.

        `version_number=None` means the latest version. An unknown version of a
        stored story is an error, so test cases never link to a missing version.
        """
        record = self._find_story(db, story_id)
        if record is None or record.latest_analysis_version == 0:
            return None
        number = version_number or record.latest_analysis_version
        stored = self._find_analysis(db, record, number)
        if stored is None:
            raise AppException(
                "Analysis version not found for this story",
                status_code=422,
                code="unknown_analysis_version",
                details={"story_id": story_id, "analysis_version": number},
            )
        result = RequirementAnalysisResponse.model_validate(stored.result)
        return StoredRequirementIds(
            version_number=stored.version_number,
            requirement_ids={item.requirement_id for item in stored.requirements},
            criterion_ids={item.criterion_id for item in result.acceptance_criteria},
        )

    # ── helpers ─────────────────────────────────────────────────────────

    def _find_story(self, db: Session, story_id: str) -> Optional[StoryRecord]:
        return db.scalar(select(StoryRecord).where(StoryRecord.story_id == story_id.strip()))

    def _require_story(
        self, db: Session, story_id: str, *, load_history: bool = False
    ) -> StoryRecord:
        stmt = select(StoryRecord).where(StoryRecord.story_id == story_id.strip())
        if load_history:
            stmt = stmt.options(
                selectinload(StoryRecord.analyses).selectinload(StoryAnalysis.requirements)
            )
        record = db.scalar(stmt)
        if record is None:
            raise AppException(
                "Story not found",
                status_code=404,
                code="story_not_found",
                details={"story_id": story_id},
            )
        return record

    def _find_analysis(
        self, db: Session, record: StoryRecord, version_number: int
    ) -> Optional[StoryAnalysis]:
        return db.scalar(
            select(StoryAnalysis).where(
                StoryAnalysis.story_record_id == record.id,
                StoryAnalysis.version_number == version_number,
            )
        )

    def _latest_analysis(self, db: Session, record: StoryRecord) -> Optional[StoryAnalysis]:
        if not record.latest_analysis_version:
            return None
        return self._find_analysis(db, record, record.latest_analysis_version)

    def _test_case_count(self, db: Session, story_id: str) -> int:
        return db.scalar(
            select(func.count()).select_from(TestCaseRecord).where(
                TestCaseRecord.story_id == story_id
            )
        ) or 0

    @staticmethod
    def _requirement_rows(analysis: RequirementAnalysisResponse) -> List[StoryRequirement]:
        rows = [
            StoryRequirement(
                requirement_id=item.requirement_id,
                kind="functional",
                description=item.description,
                priority=item.priority.value,
                testability_status=item.testability_status.value,
                source_acceptance_criterion=item.source_acceptance_criterion,
            )
            for item in analysis.functional_requirements
        ]
        rows += [
            StoryRequirement(
                requirement_id=item.requirement_id,
                kind="non_functional",
                description=item.description,
                priority=item.priority.value,
                testability_status=item.testability_status.value,
                source_acceptance_criterion=item.source_acceptance_criterion,
                category=item.category,
            )
            for item in analysis.non_functional_requirements
        ]
        return rows

    @staticmethod
    def _fingerprint(story: StoryInput, analysis: RequirementAnalysisResponse) -> str:
        payload = {
            "input": story.model_dump(mode="json"),
            "result": analysis.model_dump(mode="json", exclude={"analysis_version"}),
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
