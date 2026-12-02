"""Final QA Assessment API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.qa_assessment import (
    AssessmentReportDetail,
    AssessmentReportListResponse,
    GenerateAssessmentRequest,
    QaAssessmentHealthResponse,
)
from app.services.qa_assessment_rules import ASSESSMENT_RULE_VERSION
from app.services.qa_assessment_service import QaAssessmentService

router = APIRouter(tags=["qa-assessment"])


def _service() -> QaAssessmentService:
    return QaAssessmentService()


@router.get(
    "/health",
    response_model=QaAssessmentHealthResponse,
    summary="QA assessment health",
)
async def qa_assessment_health() -> QaAssessmentHealthResponse:
    return QaAssessmentHealthResponse(
        status="ok",
        module="qa_assessment",
        rule_version=ASSESSMENT_RULE_VERSION,
        note=(
            "Final QA assessment consolidates recorded requirement, manual, and "
            "automated evidence into immutable report snapshots. Final status is "
            "deterministic (qa-assessment-rules-v1) and is never invented by an LLM."
        ),
    )


@router.post(
    "/stories/{story_id}/generate",
    response_model=AssessmentReportDetail,
    summary="Generate a new Final QA Assessment snapshot",
    description=(
        "Creates a new immutable assessment report for the story from approved "
        "test cases, automation mappings, and recorded execution evidence."
    ),
)
async def generate_assessment(
    story_id: str,
    request: GenerateAssessmentRequest = GenerateAssessmentRequest(),
    db: Session = Depends(get_db),
) -> AssessmentReportDetail:
    return _service().generate(db, story_id, request)


@router.get(
    "/stories/{story_id}",
    response_model=AssessmentReportListResponse,
    summary="List Final QA Assessment reports for a story",
)
async def list_story_assessments(
    story_id: str,
    db: Session = Depends(get_db),
) -> AssessmentReportListResponse:
    return _service().list_for_story(db, story_id)


@router.get(
    "/reports/{assessment_id}",
    response_model=AssessmentReportDetail,
    summary="Get one Final QA Assessment report",
)
async def get_assessment_report(
    assessment_id: str,
    db: Session = Depends(get_db),
) -> AssessmentReportDetail:
    return _service().get_report(db, assessment_id)
