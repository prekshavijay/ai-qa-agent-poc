"""Stored user stories and their analysis history.

Stories are created and updated by POST /api/requirements/analyze; these
endpoints read them back and delete them.
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.refinement import (
    ApplyRefinementRequest,
    ApplyRefinementResponse,
    RefinementListResponse,
    RefinementResponse,
)
from app.schemas.stories import (
    StoredAnalysisResponse,
    StoryDetailResponse,
    StoryListResponse,
)
from app.services.story_refinement_service import StoryRefinementService
from app.services.story_service import StoryService

router = APIRouter(tags=["stories"])


def _service() -> StoryService:
    return StoryService()


@router.get("", response_model=StoryListResponse, summary="List stored stories")
def list_stories(db: Session = Depends(get_db)) -> StoryListResponse:
    return _service().list_stories(db)


@router.get(
    "/{story_id}",
    response_model=StoryDetailResponse,
    summary="Get a story with its latest analysis and version history",
)
def get_story(story_id: str, db: Session = Depends(get_db)) -> StoryDetailResponse:
    return _service().get_story(db, story_id)


@router.get(
    "/{story_id}/analyses/{version_number}",
    response_model=StoredAnalysisResponse,
    summary="Get one stored analysis version",
)
def get_analysis(
    story_id: str, version_number: int, db: Session = Depends(get_db)
) -> StoredAnalysisResponse:
    return _service().get_analysis(db, story_id, version_number)


@router.delete(
    "/{story_id}",
    status_code=204,
    summary="Delete a story and its analyses",
    description="Refused with 409 story_has_test_cases if test cases were saved for it.",
)
def delete_story(story_id: str, db: Session = Depends(get_db)) -> Response:
    _service().delete_story(db, story_id)
    return Response(status_code=204)


# ── refinement (EGM: independent reviewers -> resolver -> you decide) ─────


def _refinements() -> StoryRefinementService:
    return StoryRefinementService()


@router.post(
    "/{story_id}/refinements",
    response_model=RefinementResponse,
    summary="Refine a stored story",
    description=(
        "Four independent reviewers (ambiguity, testability, completeness, scope) read "
        "only the story text; a resolver proposes a clearer story. Nothing changes "
        "until the proposal is applied."
    ),
)
async def create_refinement(story_id: str, db: Session = Depends(get_db)) -> RefinementResponse:
    return await _refinements().create(db, story_id)


@router.get(
    "/{story_id}/refinements",
    response_model=RefinementListResponse,
    summary="List refinements of a story",
)
def list_refinements(story_id: str, db: Session = Depends(get_db)) -> RefinementListResponse:
    return _refinements().list(db, story_id)


@router.post(
    "/{story_id}/refinements/{refinement_id}/apply",
    response_model=ApplyRefinementResponse,
    summary="Apply the chosen story text as a new analysis version",
)
async def apply_refinement(
    story_id: str,
    refinement_id: str,
    request: ApplyRefinementRequest,
    db: Session = Depends(get_db),
) -> ApplyRefinementResponse:
    return await _refinements().apply(db, story_id, refinement_id, request)


@router.post(
    "/{story_id}/refinements/{refinement_id}/discard",
    response_model=RefinementResponse,
    summary="Discard a refinement proposal",
)
def discard_refinement(
    story_id: str, refinement_id: str, db: Session = Depends(get_db)
) -> RefinementResponse:
    return _refinements().discard(db, story_id, refinement_id)
