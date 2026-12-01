"""Stored user stories and their analysis history.

Stories are created and updated by POST /api/requirements/analyze; these
endpoints read them back and delete them.
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.stories import (
    StoredAnalysisResponse,
    StoryDetailResponse,
    StoryListResponse,
)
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
