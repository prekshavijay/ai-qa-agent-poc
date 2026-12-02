"""Import existing user stories from Jira instead of typing them."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.jira import (
    JiraImportRequest,
    JiraImportResponse,
    JiraSearchResponse,
    JiraStatusResponse,
)
from app.services.jira_import_service import JiraImportService

router = APIRouter(tags=["jira"])


@router.get("/status", response_model=JiraStatusResponse, summary="Is Jira configured?")
def jira_status() -> JiraStatusResponse:
    return JiraImportService().status()


@router.get(
    "/issues",
    response_model=JiraSearchResponse,
    summary="Search Jira issues to import",
    description="Read-only. Uses JIRA_DEFAULT_JQL when no JQL is given.",
)
async def search_issues(
    jql: Optional[str] = Query(default=None, max_length=2000),
    limit: int = Query(default=25, ge=1, le=50),
    db: Session = Depends(get_db),
) -> JiraSearchResponse:
    return await JiraImportService().search(db, jql, limit)


@router.post(
    "/import",
    response_model=JiraImportResponse,
    summary="Import Jira issues as stored, analyzed stories",
    description=(
        "Each issue becomes a story keyed by its Jira key and is analyzed. Importing an "
        "issue again stores a new version only if its text changed. Jira is never modified."
    ),
)
async def import_issues(
    request: JiraImportRequest, db: Session = Depends(get_db)
) -> JiraImportResponse:
    return await JiraImportService().import_issues(db, request.issue_keys)
