"""Import Jira issues as stored, analyzed stories."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.requirement_analysis_agent import RequirementAnalysisAgent
from app.core.config import settings
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.integrations.jira.client import JiraClient, JiraStory, is_configured
from app.models.stories import StoryRecord
from app.schemas.jira import (
    JiraImportResponse,
    JiraImportResult,
    JiraIssuePreview,
    JiraSearchResponse,
    JiraStatusResponse,
)
from app.schemas.requirements import StoryInput
from app.services.story_service import StoryService

logger = get_logger(__name__)

_KEY = re.compile(r"^[A-Z][A-Z0-9_]+-\d+$")


class JiraImportService:
    def __init__(
        self,
        client_factory=None,
        analysis_agent: Optional[RequirementAnalysisAgent] = None,
    ) -> None:
        self._client_factory = client_factory or JiraClient
        self._analysis_agent = analysis_agent or RequirementAnalysisAgent()
        self._stories = StoryService()

    def status(self) -> JiraStatusResponse:
        configured = is_configured()
        cloud = bool(settings.jira_email.strip())
        return JiraStatusResponse(
            configured=configured,
            base_url=settings.jira_base_url.strip().rstrip("/") or None,
            deployment=("cloud" if cloud else "data_center") if configured else None,
            acceptance_criteria_field=settings.jira_acceptance_criteria_field.strip() or None,
            default_jql=settings.jira_default_jql,
            note=(
                "Search Jira and import issues as stories."
                if configured
                else "Set JIRA_BASE_URL and JIRA_API_TOKEN (and JIRA_EMAIL for Jira Cloud) in backend/.env, then restart the backend."
            ),
        )

    async def search(self, db: Session, jql: Optional[str], limit: int) -> JiraSearchResponse:
        query = (jql or "").strip() or settings.jira_default_jql
        async with self._client_factory() as jira:
            stories = await jira.search(query, limit)
        stored = self._stored_versions(db, [s.key for s in stories])
        return JiraSearchResponse(
            jql=query,
            issues=[self._preview(s, stored.get(s.key, 0)) for s in stories],
        )

    async def import_issues(self, db: Session, keys: List[str]) -> JiraImportResponse:
        cleaned: List[str] = []
        for key in keys:
            key = key.strip().upper()
            if not _KEY.match(key):
                raise AppException(
                    f"'{key}' is not a Jira issue key",
                    status_code=422,
                    code="invalid_issue_key",
                    details={"issue_key": key},
                )
            if key not in cleaned:
                cleaned.append(key)

        results: List[JiraImportResult] = []
        async with self._client_factory() as jira:
            for key in cleaned:
                results.append(await self._import_one(db, jira, key))
        return JiraImportResponse(results=results)

    async def _import_one(self, db: Session, jira: JiraClient, key: str) -> JiraImportResult:
        try:
            story = await jira.get(key)
        except AppException as exc:
            if exc.code in ("jira_auth_failed", "jira_unreachable", "jira_timeout"):
                raise  # the whole import cannot work; report it once
            return JiraImportResult(issue_key=key, status="failed", error=exc.message)

        before = self._stored_versions(db, [key]).get(key, 0)
        story_input = StoryInput(
            story_id=story.key,
            project_id=story.project_key,
            title=story.title,
            description=story.description,
            acceptance_criteria=story.acceptance_criteria,
        )
        analysis = await self._analysis_agent.analyze(story_input)
        analysis = self._stories.record_analysis(
            db, story_input, analysis, source="jira", external_url=story.url
        )
        logger.info("Imported Jira issue %s as version %s", key, analysis.analysis_version)
        return JiraImportResult(
            issue_key=key,
            status="unchanged" if analysis.analysis_version == before else "imported",
            analysis_version=analysis.analysis_version,
            title=story.title,
            warnings=story.warnings,
        )

    @staticmethod
    def _stored_versions(db: Session, keys: List[str]) -> Dict[str, int]:
        if not keys:
            return {}
        rows = db.execute(
            select(StoryRecord.story_id, StoryRecord.latest_analysis_version).where(
                StoryRecord.story_id.in_(keys)
            )
        ).all()
        return {story_id: version for story_id, version in rows}

    @staticmethod
    def _preview(story: JiraStory, stored_version: int) -> JiraIssuePreview:
        return JiraIssuePreview(
            key=story.key,
            project_key=story.project_key,
            title=story.title,
            description=story.description,
            acceptance_criteria=story.acceptance_criteria,
            criteria_source=story.criteria_source,
            status=story.status,
            issue_type=story.issue_type,
            url=story.url,
            warnings=story.warnings,
            already_imported=stored_version > 0,
            stored_version=stored_version,
        )
