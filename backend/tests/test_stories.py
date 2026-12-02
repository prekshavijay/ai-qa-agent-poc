"""Stored stories, versioned analyses, and test cases linked to a version."""

from __future__ import annotations

import uuid
from typing import Dict, Optional

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _story(story_id: str, **overrides) -> Dict:
    story = {
        "story_id": story_id,
        "project_id": "PROJ-STORIES",
        "title": "Reset a forgotten password",
        "description": "As a registered user, I want to reset my password by email.",
        "acceptance_criteria": [
            "Given a registered email, when the user submits the reset form, "
            "then the system sends a reset link to that email.",
            "The reset link expires after 30 minutes.",
        ],
    }
    story.update(overrides)
    return story


def _new_id() -> str:
    return f"STORY-{uuid.uuid4().hex[:8]}"


def _analyze(story: Dict) -> Dict:
    response = client.post("/api/requirements/analyze", json=story)
    assert response.status_code == 200, response.text
    return response.json()


def _generate(analysis: Dict) -> Dict:
    response = client.post("/api/test-cases/generate", json=analysis)
    assert response.status_code == 200, response.text
    return response.json()


def _cases(story_id: str) -> list:
    response = client.get(f"/api/test-case-management/stories/{story_id}")
    assert response.status_code == 200, response.text
    return response.json()["test_cases"]


def test_analyze_stores_story_as_version_1() -> None:
    story_id = _new_id()
    analysis = _analyze(_story(story_id))
    assert analysis["analysis_version"] == 1

    detail = client.get(f"/api/stories/{story_id}").json()
    assert detail["title"] == "Reset a forgotten password"
    assert detail["latest_analysis_version"] == 1
    assert detail["latest_analysis"]["story_id"] == story_id
    assert [v["version_number"] for v in detail["versions"]] == [1]
    assert detail["versions"][0]["requirement_count"] == len(
        analysis["functional_requirements"]
    ) + len(analysis["non_functional_requirements"])

    listed = client.get("/api/stories").json()["stories"]
    assert story_id in {item["story_id"] for item in listed}


def test_identical_reanalysis_reuses_latest_version() -> None:
    story_id = _new_id()
    assert _analyze(_story(story_id))["analysis_version"] == 1
    assert _analyze(_story(story_id))["analysis_version"] == 1
    detail = client.get(f"/api/stories/{story_id}").json()
    assert len(detail["versions"]) == 1


def test_changed_story_creates_new_version_and_keeps_old_text() -> None:
    story_id = _new_id()
    _analyze(_story(story_id))
    second = _analyze(
        _story(story_id, acceptance_criteria=["The reset link expires after 10 minutes."])
    )
    assert second["analysis_version"] == 2

    detail = client.get(f"/api/stories/{story_id}").json()
    assert [v["version_number"] for v in detail["versions"]] == [2, 1]
    assert detail["acceptance_criteria"] == ["The reset link expires after 10 minutes."]

    first = client.get(f"/api/stories/{story_id}/analyses/1").json()
    assert first["version_number"] == 1
    assert "30 minutes" in first["acceptance_criteria"][1]
    assert first["analysis"]["analysis_version"] == 1


def test_generated_cases_link_to_analysis_version() -> None:
    story_id = _new_id()
    analysis = _analyze(_story(story_id))
    generation = _generate(analysis)
    assert generation["persistence"]["status"] == "saved", generation["persistence"]

    cases = _cases(story_id)
    assert cases
    assert {case["source_analysis_version"] for case in cases} == {1}


def test_saving_against_older_version_links_to_that_version() -> None:
    story_id = _new_id()
    first = _analyze(_story(story_id))
    _analyze(_story(story_id, title="Reset a forgotten password (v2)"))

    generation = _generate(first)
    assert generation["persistence"]["status"] == "saved", generation["persistence"]
    assert {case["source_analysis_version"] for case in _cases(story_id)} == {1}


def test_client_cannot_link_requirement_missing_from_stored_analysis() -> None:
    story_id = _new_id()
    analysis = _analyze(_story(story_id))
    generation = _generate(analysis)

    # Forge a case pointing at a requirement the server never produced, and
    # claim it is valid. The stored analysis wins.
    forged = dict(generation)
    forged["test_cases"] = [dict(generation["test_cases"][0], requirement_id="FR-999",
                                 test_case_id="TC-FORGED")]
    response = client.post(
        "/api/test-case-management/save",
        json={
            "generation": forged,
            "analysis": analysis,
            "valid_requirement_ids": ["FR-999"],
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "invalid_requirement_mapping"


def test_unknown_analysis_version_is_rejected() -> None:
    story_id = _new_id()
    analysis = _analyze(_story(story_id))
    generation = _generate(analysis)
    response = client.post(
        "/api/test-case-management/save",
        json={"generation": generation, "analysis": dict(analysis, analysis_version=7)},
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "unknown_analysis_version"


def test_delete_story_without_test_cases() -> None:
    story_id = _new_id()
    _analyze(_story(story_id, acceptance_criteria=[]))
    assert client.delete(f"/api/stories/{story_id}").status_code == 204
    assert client.get(f"/api/stories/{story_id}").status_code == 404


def test_delete_story_with_test_cases_is_refused() -> None:
    story_id = _new_id()
    _generate(_analyze(_story(story_id)))
    response = client.delete(f"/api/stories/{story_id}")
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "story_has_test_cases"


def test_unknown_story_and_version_return_404() -> None:
    assert client.get("/api/stories/NOPE-404").status_code == 404
    story_id = _new_id()
    _analyze(_story(story_id))
    response = client.get(f"/api/stories/{story_id}/analyses/9")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "analysis_version_not_found"
