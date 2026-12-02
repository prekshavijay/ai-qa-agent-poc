"""Jira import: text parsing, client requests, error mapping, and the import API."""

from __future__ import annotations

import asyncio
import base64
import uuid
from typing import Callable, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.exceptions import AppException
from app.integrations.jira.client import JiraClient
from app.integrations.jira.text import criteria_from_field, split_description
from app.main import app

client = TestClient(app)


def _adf(*nodes: dict) -> dict:
    return {"type": "doc", "version": 1, "content": list(nodes)}


def _p(text: str) -> dict:
    return {"type": "paragraph", "content": [{"type": "text", "text": text}]}


def _h(text: str) -> dict:
    return {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": text}]}


def _ul(*items: str) -> dict:
    return {"type": "bulletList", "content": [{"type": "listItem", "content": [_p(i)]} for i in items]}


# ── text parsing ──────────────────────────────────────────────────────────


def test_adf_heading_and_list_become_criteria() -> None:
    doc = _adf(
        _p("As a shopper, I want to save my card."),
        _h("Acceptance Criteria"),
        _ul("The card is saved after payment.", "A saved card can be removed."),
        _h("Notes"),
        _p("Design is in Figma."),
    )
    description, criteria = split_description(doc)
    assert criteria == ["The card is saved after payment.", "A saved card can be removed."]
    assert "save my card" in description and "Figma" in description
    assert "Acceptance" not in description


def test_bold_paragraph_label_and_nested_lists() -> None:
    nested = {"type": "listItem", "content": [_p("Parent rule."), _ul("Child rule.")]}
    doc = _adf(_p("Story text."), _p("Acceptance Criteria:"), {"type": "orderedList", "content": [nested]})
    _, criteria = split_description(doc)
    assert criteria == ["Parent rule.", "Child rule."]


def test_data_center_wiki_markup() -> None:
    text = "As a user I log in.\n\nh3. Acceptance Criteria\n* Valid login opens the dashboard.\n# Wrong password shows an error."
    description, criteria = split_description(text)
    assert description == "As a user I log in."
    assert criteria == ["Valid login opens the dashboard.", "Wrong password shows an error."]


def test_custom_field_criteria() -> None:
    assert criteria_from_field(_adf(_ul("A", "B"))) == ["A", "B"]
    assert criteria_from_field("first\nsecond") == ["first", "second"]


# ── client against a fake Jira ────────────────────────────────────────────


def _issue(key: str, summary: str, *criteria: str) -> dict:
    return {
        "key": key,
        "fields": {
            "summary": summary,
            "description": _adf(_p(f"Story for {key}."), _h("Acceptance criteria"), _ul(*criteria)),
            "status": {"name": "To Do"},
            "issuetype": {"name": "Story"},
            "project": {"key": key.split("-")[0]},
        },
    }


class FakeJira:
    def __init__(self, issues: Dict[str, dict], status: int = 200, body: dict | None = None) -> None:
        self.issues = issues
        self.status = status
        self.body = body
        self.requests: List[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json=self.body or {})
        path = request.url.path
        if path.endswith("/search/jql") or path.endswith("/search"):
            return httpx.Response(200, json={"issues": list(self.issues.values())})
        key = path.rsplit("/", 1)[-1]
        if key in self.issues:
            return httpx.Response(200, json=self.issues[key])
        return httpx.Response(404, json={"errorMessages": ["Issue does not exist"]})

    def factory(self) -> Callable[[], JiraClient]:
        return lambda: JiraClient(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setattr(settings, "jira_base_url", "https://example.atlassian.net/")
    monkeypatch.setattr(settings, "jira_email", "qa@example.com")
    monkeypatch.setattr(settings, "jira_api_token", "token-123")
    monkeypatch.setattr(settings, "jira_acceptance_criteria_field", "")


def test_cloud_search_uses_v3_jql_endpoint_and_basic_auth(cloud) -> None:
    fake = FakeJira({"QA-1": _issue("QA-1", "Save card", "Card is saved.")})

    async def run():
        async with fake.factory()() as jira:
            return await jira.search("project = QA", 10)

    stories = asyncio.run(run())
    request = fake.requests[0]
    assert request.url.path == "/rest/api/3/search/jql"
    assert request.url.params["jql"] == "project = QA"
    expected = base64.b64encode(b"qa@example.com:token-123").decode()
    assert request.headers["authorization"] == f"Basic {expected}"
    assert stories[0].acceptance_criteria == ["Card is saved."]
    assert stories[0].url == "https://example.atlassian.net/browse/QA-1"
    assert stories[0].criteria_source == "description"


def test_data_center_uses_v2_and_bearer(cloud, monkeypatch) -> None:
    monkeypatch.setattr(settings, "jira_email", "")
    fake = FakeJira({})

    async def run():
        async with fake.factory()() as jira:
            await jira.search("x", 5)

    asyncio.run(run())
    assert fake.requests[0].url.path == "/rest/api/2/search"
    assert fake.requests[0].headers["authorization"] == "Bearer token-123"


def test_custom_field_wins_over_description(cloud, monkeypatch) -> None:
    monkeypatch.setattr(settings, "jira_acceptance_criteria_field", "customfield_10035")
    issue = _issue("QA-2", "Login", "From description.")
    issue["fields"]["customfield_10035"] = _adf(_ul("From field."))
    fake = FakeJira({"QA-2": issue})

    async def run():
        async with fake.factory()() as jira:
            return await jira.get("QA-2")

    story = asyncio.run(run())
    assert "customfield_10035" in fake.requests[0].url.params["fields"]
    assert story.acceptance_criteria == ["From field."] and story.criteria_source == "field"


@pytest.mark.parametrize(
    "status, code",
    [(401, "jira_auth_failed"), (403, "jira_auth_failed"), (400, "jira_bad_request"), (500, "jira_error")],
)
def test_error_mapping(cloud, status: int, code: str) -> None:
    fake = FakeJira({}, status=status, body={"errorMessages": ["The JQL is invalid"]})

    async def run():
        async with fake.factory()() as jira:
            await jira.search("bad jql", 5)

    with pytest.raises(AppException) as raised:
        asyncio.run(run())
    assert raised.value.code == code


# ── API ───────────────────────────────────────────────────────────────────


def test_status_and_search_when_not_configured(monkeypatch) -> None:
    monkeypatch.setattr(settings, "jira_base_url", "")
    monkeypatch.setattr(settings, "jira_api_token", "")
    assert client.get("/api/jira/status").json()["configured"] is False
    response = client.get("/api/jira/issues")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "jira_not_configured"


def test_import_creates_stories_and_reimport_is_unchanged(cloud, monkeypatch) -> None:
    key = f"QA{uuid.uuid4().hex[:4].upper()}-7"
    fake = FakeJira({key: _issue(key, "Remove a saved card", "A saved card can be removed.")})
    from app.services import jira_import_service

    monkeypatch.setattr(jira_import_service, "JiraClient", fake.factory())

    first = client.post("/api/jira/import", json={"issue_keys": [key.lower(), "NOPE-1"]})
    assert first.status_code == 200, first.text
    results = {r["issue_key"]: r for r in first.json()["results"]}
    assert results[key]["status"] == "imported" and results[key]["analysis_version"] == 1
    assert results["NOPE-1"]["status"] == "failed"

    detail = client.get(f"/api/stories/{key}").json()
    assert detail["source"] == "jira"
    assert detail["external_url"] == f"https://example.atlassian.net/browse/{key}"
    assert detail["acceptance_criteria"] == ["A saved card can be removed."]

    again = client.post("/api/jira/import", json={"issue_keys": [key]}).json()["results"][0]
    assert again["status"] == "unchanged" and again["analysis_version"] == 1

    search = client.get("/api/jira/issues", params={"jql": "project = QA"}).json()
    assert search["issues"][0]["already_imported"] is True


def test_invalid_issue_key_is_rejected(cloud) -> None:
    response = client.post("/api/jira/import", json={"issue_keys": ["not a key"]})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_issue_key"
