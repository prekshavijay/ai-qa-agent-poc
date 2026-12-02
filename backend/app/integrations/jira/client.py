"""Read-only Jira client: search issues and read one issue.

Jira Cloud (JIRA_EMAIL set): API v3 with Basic auth (email + API token) and
the /search/jql endpoint. Jira Data Center (JIRA_EMAIL empty): API v2 with a
personal access token as Bearer auth.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.integrations.jira.text import criteria_from_field, split_description

logger = get_logger(__name__)

MAX_TITLE = 300
MAX_DESCRIPTION = 20000
MAX_CRITERIA = 50


@dataclass
class JiraStory:
    key: str
    project_key: Optional[str]
    title: str
    description: str
    acceptance_criteria: List[str]
    status: Optional[str]
    issue_type: Optional[str]
    url: str
    criteria_source: str  # field | description | none
    warnings: List[str] = field(default_factory=list)


def is_configured() -> bool:
    return bool(settings.jira_base_url.strip() and settings.jira_api_token.strip())


class JiraClient:
    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        if not is_configured():
            raise AppException(
                "Jira is not configured. Set JIRA_BASE_URL and JIRA_API_TOKEN in backend/.env.",
                status_code=409,
                code="jira_not_configured",
            )
        self.base_url = settings.jira_base_url.strip().rstrip("/")
        self.cloud = bool(settings.jira_email.strip())
        self.api = "/rest/api/3" if self.cloud else "/rest/api/2"
        self.ac_field = settings.jira_acceptance_criteria_field.strip()
        auth: Optional[httpx.Auth] = None
        headers = {"Accept": "application/json"}
        if self.cloud:
            auth = httpx.BasicAuth(settings.jira_email.strip(), settings.jira_api_token.strip())
        else:
            headers["Authorization"] = f"Bearer {settings.jira_api_token.strip()}"
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            auth=auth,
            headers=headers,
            timeout=float(settings.jira_timeout_seconds),
            transport=transport,
        )

    async def __aenter__(self) -> "JiraClient":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self._client.aclose()

    @property
    def _fields(self) -> str:
        names = ["summary", "description", "status", "issuetype", "project"]
        if self.ac_field:
            names.append(self.ac_field)
        return ",".join(names)

    async def search(self, jql: str, limit: int = 25) -> List[JiraStory]:
        params = {"jql": jql, "maxResults": max(1, min(limit, 50)), "fields": self._fields}
        path = f"{self.api}/search/jql" if self.cloud else f"{self.api}/search"
        data = await self._get(path, params)
        return [self._to_story(issue) for issue in data.get("issues") or []]

    async def get(self, key: str) -> JiraStory:
        data = await self._get(f"{self.api}/issue/{key}", {"fields": self._fields})
        return self._to_story(data)

    async def _get(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        try:
            response = await self._client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise AppException("Jira did not respond in time", status_code=504, code="jira_timeout") from exc
        except httpx.HTTPError as exc:
            raise AppException(
                f"Jira could not be reached: {exc}", status_code=502, code="jira_unreachable"
            ) from exc

        if response.status_code in (401, 403):
            raise AppException(
                "Jira rejected the credentials. Check JIRA_EMAIL and JIRA_API_TOKEN.",
                status_code=502,
                code="jira_auth_failed",
                details={"jira_status": response.status_code},
            )
        if response.status_code == 404:
            raise AppException("Jira issue not found", status_code=404, code="jira_issue_not_found")
        if response.status_code == 400:
            raise AppException(
                "Jira rejected the query",
                status_code=422,
                code="jira_bad_request",
                details={"jira_errors": self._errors(response)},
            )
        if response.status_code >= 400:
            raise AppException(
                f"Jira returned HTTP {response.status_code}",
                status_code=502,
                code="jira_error",
                details={"jira_errors": self._errors(response)},
            )
        return response.json()

    @staticmethod
    def _errors(response: httpx.Response) -> List[str]:
        try:
            body = response.json()
        except ValueError:
            return [response.text[:300]]
        messages = list(body.get("errorMessages") or [])
        messages += [f"{k}: {v}" for k, v in (body.get("errors") or {}).items()]
        return messages[:10]

    def _to_story(self, issue: Dict[str, Any]) -> JiraStory:
        key = str(issue.get("key", "")).strip()
        fields = issue.get("fields") or {}
        description, criteria = split_description(fields.get("description"))
        source = "description" if criteria else "none"
        if self.ac_field and fields.get(self.ac_field):
            field_criteria = criteria_from_field(fields.get(self.ac_field))
            if field_criteria:
                criteria, source = field_criteria, "field"

        warnings: List[str] = []
        title = str(fields.get("summary") or key).strip()
        if len(title) > MAX_TITLE:
            title = title[: MAX_TITLE - 1] + "…"
            warnings.append("Title was shortened to 300 characters.")
        if len(description) > MAX_DESCRIPTION:
            description = description[:MAX_DESCRIPTION]
            warnings.append("Description was shortened to 20,000 characters.")
        if len(criteria) > MAX_CRITERIA:
            warnings.append(f"Only the first {MAX_CRITERIA} of {len(criteria)} acceptance criteria were kept.")
            criteria = criteria[:MAX_CRITERIA]
        if not criteria:
            warnings.append("No acceptance criteria found in the issue.")

        return JiraStory(
            key=key,
            project_key=((fields.get("project") or {}).get("key")),
            title=title,
            description=description,
            acceptance_criteria=criteria,
            status=((fields.get("status") or {}).get("name")),
            issue_type=((fields.get("issuetype") or {}).get("name")),
            url=f"{self.base_url}/browse/{key}",
            criteria_source=source,
            warnings=warnings,
        )
