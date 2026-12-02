"""Requirement analysis endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.requirement_analysis_agent import RequirementAnalysisAgent
from app.database.session import get_db
from app.schemas.requirements import (
    RequirementAnalysisHealthResponse,
    RequirementAnalysisResponse,
    StoryInput,
)
from app.services.story_service import StoryService

router = APIRouter(tags=["requirements"])


def _agent() -> RequirementAnalysisAgent:
    return RequirementAnalysisAgent()


@router.get(
    "/health",
    response_model=RequirementAnalysisHealthResponse,
    summary="Requirement analysis health",
    description=(
        "Reports whether requirement analysis is available and whether the "
        "deterministic mock provider is active."
    ),
)
async def requirement_analysis_health() -> RequirementAnalysisHealthResponse:
    return await _agent().health()


@router.post(
    "/analyze",
    response_model=RequirementAnalysisResponse,
    summary="Analyze a user story",
    description=(
        "Converts a user story into structured requirements, ambiguities, "
        "and clarification questions. The story and the analysis are stored; the "
        "response's analysis_version identifies the stored version. Re-analyzing "
        "identical text with an identical result reuses the latest version. The "
        "mock provider does not call an external model."
    ),
)
async def analyze_requirements(
    story: StoryInput, db: Session = Depends(get_db)
) -> RequirementAnalysisResponse:
    analysis = await _agent().analyze(story)
    return StoryService().record_analysis(db, story, analysis)
