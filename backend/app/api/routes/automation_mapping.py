"""Automation mapping discovery and confirmation endpoints.

Discovery never creates approved mappings and never executes scripts.
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.automation_mapping import (
    AutomationMappingHealthResponse,
    AutomationMappingResponse,
    CreateAutomationMappingRequest,
    DiscoverMappingsRequest,
    DiscoverMappingsResponse,
    StoryAutomationMappingResponse,
    UpdateAutomationMappingRequest,
)
from app.services.automation_mapping_service import AutomationMappingService

router = APIRouter(tags=["automation-mapping"])


def _service() -> AutomationMappingService:
    return AutomationMappingService()


@router.get(
    "/health",
    response_model=AutomationMappingHealthResponse,
    summary="Automation mapping health",
)
async def automation_mapping_health() -> AutomationMappingHealthResponse:
    return AutomationMappingHealthResponse(
        status="ok",
        module="automation_mapping",
        note=_service().health_note(),
    )


@router.post(
    "/discover",
    response_model=DiscoverMappingsResponse,
    summary="Discover automation scripts and suggest mappings",
    description=(
        "Scans e2e/ and backend/tests/ for Playwright and pytest scripts, "
        "suggests matches from explicit test case IDs or tags, and does not "
        "create approved mappings."
    ),
)
async def discover_mappings(
    request: DiscoverMappingsRequest,
    db: Session = Depends(get_db),
) -> DiscoverMappingsResponse:
    return _service().discover(db, request)


@router.get(
    "/stories/{story_id}",
    response_model=StoryAutomationMappingResponse,
    summary="List automation mappings for a story",
)
async def list_story_mappings(
    story_id: str,
    db: Session = Depends(get_db),
) -> StoryAutomationMappingResponse:
    return _service().get_story_mappings(db, story_id)


@router.post(
    "",
    response_model=AutomationMappingResponse,
    summary="Confirm or create an automation mapping",
)
async def create_mapping(
    request: CreateAutomationMappingRequest,
    db: Session = Depends(get_db),
) -> AutomationMappingResponse:
    return _service().create_mapping(db, request)


@router.put(
    "/{mapping_id}",
    response_model=AutomationMappingResponse,
    summary="Update an automation mapping",
)
async def update_mapping(
    mapping_id: str,
    request: UpdateAutomationMappingRequest,
    db: Session = Depends(get_db),
) -> AutomationMappingResponse:
    return _service().update_mapping(db, mapping_id, request)


@router.delete(
    "/{mapping_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete an automation mapping",
)
async def delete_mapping(
    mapping_id: str,
    db: Session = Depends(get_db),
) -> Response:
    _service().delete_mapping(db, mapping_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
