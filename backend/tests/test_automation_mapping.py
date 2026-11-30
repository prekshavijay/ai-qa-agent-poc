"""Automation mapping discovery and confirmation API tests."""

from __future__ import annotations

import shutil
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.automation_discovery import (
    discover_scripts,
    normalize_script_path,
    resolve_project_root,
)

client = TestClient(app)

BASE_ANALYSIS = {
    "story_id": "STORY-MAP",
    "story_summary": "Reset password flow for mapping tests.",
    "functional_requirements": [
        {
            "requirement_id": "FR-001",
            "description": (
                "Given a registered email, when the user submits the reset form, "
                "then the system sends a reset link to that email."
            ),
            "priority": "high",
            "source_acceptance_criterion": (
                "Given a registered email, when the user submits the reset form, "
                "then the system sends a reset link to that email."
            ),
            "testability_status": "testable",
        },
        {
            "requirement_id": "FR-002",
            "description": "The reset link expires after 30 minutes.",
            "priority": "high",
            "source_acceptance_criterion": "The reset link expires after 30 minutes.",
            "testability_status": "testable",
        },
    ],
    "non_functional_requirements": [],
    "acceptance_criteria": [
        {
            "criterion_id": "AC-001",
            "description": (
                "Given a registered email, when the user submits the reset form, "
                "then the system sends a reset link to that email."
            ),
            "testability_status": "testable",
        },
        {
            "criterion_id": "AC-002",
            "description": "The reset link expires after 30 minutes.",
            "testability_status": "testable",
        },
    ],
    "ambiguities": [],
    "clarification_questions": [],
    "analysis_status": "complete",
    "provider": "mock",
    "provider_note": "Deterministic mock provider. No external language model was called.",
}

PROJECT_ROOT = resolve_project_root()
FIXTURE_DIR = PROJECT_ROOT / "e2e" / "_mapping_fixtures"
FIXTURE_SPEC = FIXTURE_DIR / "explicit-ids.spec.ts"


def _story_id() -> str:
    return f"STORY-MAP-{uuid.uuid4().hex[:10]}"


def _generate(story_id: Optional[str] = None) -> Tuple[str, List[dict]]:
    analysis = deepcopy(BASE_ANALYSIS)
    analysis["story_id"] = story_id or _story_id()
    response = client.post("/api/test-cases/generate", json=analysis)
    assert response.status_code == 200, response.text
    story = client.get(f"/api/test-case-management/stories/{analysis['story_id']}")
    assert story.status_code == 200, story.text
    cases = story.json()["test_cases"]
    assert len(cases) >= 2
    return analysis["story_id"], cases


def _approve(story_id: str, test_case_id: str) -> dict:
    response = client.post(
        f"/api/test-case-management/{test_case_id}/approve?story_id={story_id}",
        json={"comments": "Approved for mapping"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _edit_payload(case: dict, **overrides: object) -> dict:
    payload = {
        "title": case["title"],
        "objective": case["objective"],
        "test_type": case["test_type"],
        "priority": case["priority"],
        "preconditions": case["preconditions"],
        "test_data": case["test_data"],
        "steps": case["steps"],
        "expected_result": case["expected_result"],
        "automation_suitability": case["automation_suitability"],
        "assumptions": case["assumptions"],
        "needs_clarification": case["needs_clarification"],
        "requirement_id": case["requirement_id"],
        "acceptance_criterion_id": case["acceptance_criterion_id"],
    }
    payload.update(overrides)
    return payload


def _install_fixtures() -> None:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    FIXTURE_SPEC.write_text(
        """\
import { test, expect } from '@playwright/test'

// Explicit identifier for mapping discovery: test_case_id: TC-001
test('Reset email is sent for TC-001', async ({ page }) => {
  // tag: TC-001
  await expect(page).toHaveURL(/.*/)
})

// Explicit identifier for mapping discovery: test_case_id: TC-002
test('Reset link expiry covers TC-002', async ({ page }) => {
  // tag: TC-002
  await expect(page).toHaveURL(/.*/)
})
""",
        encoding="utf-8",
    )


def _cleanup_fixtures() -> None:
    if FIXTURE_DIR.exists():
        shutil.rmtree(FIXTURE_DIR, ignore_errors=True)


def setup_module() -> None:
    _install_fixtures()


def teardown_module() -> None:
    _cleanup_fixtures()


def test_mapping_health() -> None:
    response = client.get("/api/automation-mapping/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["module"] == "automation_mapping"
    assert "playwright" in payload["note"].lower()


def test_discover_existing_supported_scripts() -> None:
    scripts = discover_scripts(PROJECT_ROOT)
    paths = {item.script_path for item in scripts}
    assert "e2e/complete-e2e.spec.ts" in paths
    assert any(path.startswith("backend/tests/") for path in paths)
    frameworks = {item.framework.value for item in scripts}
    assert frameworks == {"playwright", "pytest"}
    assert any(
        item.framework.value == "playwright"
        and item.test_identifier.startswith("AI QA Agent POC")
        for item in scripts
    )
    assert any(
        item.framework.value == "pytest" and item.test_identifier.startswith("test_")
        for item in scripts
    )


def test_discover_identifies_explicit_test_case_ids_without_approving() -> None:
    story_id, cases = _generate()
    first = _approve(story_id, cases[0]["test_case_id"])
    second = _approve(story_id, cases[1]["test_case_id"])
    assert first["test_case_id"] == "TC-001"
    assert second["test_case_id"] == "TC-002"

    response = client.post(
        "/api/automation-mapping/discover",
        json={"story_id": story_id},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["story_id"] == story_id
    assert "e2e" in payload["scanned_roots"]
    assert "backend/tests" in payload["scanned_roots"]
    assert any(
        item["script_path"].endswith("explicit-ids.spec.ts")
        for item in payload["discovered_scripts"]
    )

    suggestions = payload["suggestions"]
    assert suggestions
    assert all(item["suggested_status"] == "needs_review" for item in suggestions)
    assert all(
        item["automation_classification"] == "manual_only" for item in suggestions
    )
    suggested_ids = {item["test_case_id"] for item in suggestions}
    assert "TC-001" in suggested_ids
    assert "TC-002" in suggested_ids
    assert all("Explicit reference" in item["match_reason"] for item in suggestions)

    # No mappings are created by discovery.
    story = client.get(f"/api/automation-mapping/stories/{story_id}")
    assert story.status_code == 200
    assert story.json()["automated_count"] == 0
    assert all(
        item["mapping_status"] == "unmapped" for item in story.json()["test_cases"]
    )


def test_confirm_mapping_and_preserve_approved_version() -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    create = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "playwright",
            "script_path": "e2e/_mapping_fixtures/explicit-ids.spec.ts",
            "test_identifier": "Reset email is sent for TC-001",
            "mapping_status": "mapped",
            "automation_type": "UI",
        },
    )
    assert create.status_code == 200, create.text
    mapping = create.json()
    assert mapping["mapping_id"].startswith("MAP-")
    assert mapping["mapping_status"] == "mapped"
    assert mapping["automation_classification"] == "automated"
    assert mapping["approved_version_number"] == approved["current_version"]
    pinned_version_id = mapping["approved_version_id"]

    edited = client.put(
        f"/api/test-case-management/{approved['test_case_id']}?story_id={story_id}",
        json=_edit_payload(approved, title="Edited after mapping"),
    )
    assert edited.status_code == 200
    assert edited.json()["review_status"] == "pending_review"

    story = client.get(f"/api/automation-mapping/stories/{story_id}")
    assert story.json()["approved_count"] == 0

    reapproved = client.post(
        f"/api/test-case-management/{approved['test_case_id']}/approve?story_id={story_id}",
        json={},
    )
    assert reapproved.status_code == 200
    assert reapproved.json()["current_version"] == approved["current_version"] + 1

    detail = client.get(f"/api/automation-mapping/stories/{story_id}")
    current = detail.json()["test_cases"][0]
    assert current["approved_version_number"] == approved["current_version"] + 1
    assert current["automation_classification"] == "manual_only"

    run = client.post(
        "/api/qa-execution/runs",
        json={
            "story_id": story_id,
            "test_case_ids": [approved["test_case_id"]],
            "trigger_source": "manual",
        },
    )
    assert run.status_code == 200, run.text
    result = run.json()["results"][0]
    assert result["approved_version_id"] != pinned_version_id
    assert result["automation_classification"] == "manual_only"
    assert result["mapping_status"] == "unmapped"
    assert result["status"] == "not_run"


def test_reject_unapproved_and_invalid_paths() -> None:
    story_id, cases = _generate()
    pending = cases[0]
    response = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": pending["test_case_id"],
            "framework": "playwright",
            "script_path": "e2e/complete-e2e.spec.ts",
            "test_identifier": "AI QA Agent POC — complete Steps 1–3 E2E with video",
            "mapping_status": "mapped",
            "automation_type": "UI",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "test_case_not_approved"

    approved = _approve(story_id, cases[1]["test_case_id"])
    missing = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "pytest",
            "script_path": "backend/tests/does_not_exist.py",
            "test_identifier": "test_missing",
            "mapping_status": "mapped",
            "automation_type": "API",
        },
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "script_not_found"

    traversal = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "pytest",
            "script_path": "../README.md",
            "test_identifier": "readme",
            "mapping_status": "mapped",
            "automation_type": "API",
        },
    )
    assert traversal.status_code == 422
    assert traversal.json()["error"]["code"] == "invalid_script_path"

    outside = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "pytest",
            "script_path": "frontend/package.json",
            "test_identifier": "package",
            "mapping_status": "mapped",
            "automation_type": "API",
        },
    )
    assert outside.status_code == 422
    assert outside.json()["error"]["code"] == "invalid_script_path"


def test_normalize_script_path_blocks_traversal() -> None:
    with pytest.raises(ValueError):
        normalize_script_path(
            "../../etc/passwd", project_root=PROJECT_ROOT, must_exist=False
        )
    with pytest.raises(ValueError):
        normalize_script_path(
            "frontend/package.json", project_root=PROJECT_ROOT, must_exist=False
        )
    with pytest.raises(FileNotFoundError):
        normalize_script_path(
            "e2e/missing-file.spec.ts", project_root=PROJECT_ROOT, must_exist=True
        )


def test_disabled_mappings_are_not_automated() -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    created = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "playwright",
            "script_path": "e2e/_mapping_fixtures/explicit-ids.spec.ts",
            "test_identifier": "Reset email is sent for TC-001",
            "mapping_status": "mapped",
            "automation_type": "UI",
        },
    )
    assert created.status_code == 200, created.text
    mapping_id = created.json()["mapping_id"]

    disabled = client.put(
        f"/api/automation-mapping/{mapping_id}",
        json={"mapping_status": "disabled"},
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["mapping_status"] == "disabled"
    assert disabled.json()["automation_classification"] == "manual_only"

    story = client.get(f"/api/automation-mapping/stories/{story_id}")
    assert story.json()["test_cases"][0]["automation_classification"] == "manual_only"
    assert story.json()["test_cases"][0]["mapping_status"] == "disabled"

    run = client.post(
        "/api/qa-execution/runs",
        json={
            "story_id": story_id,
            "test_case_ids": [approved["test_case_id"]],
            "trigger_source": "manual",
        },
    )
    assert run.status_code == 200, run.text
    result = run.json()["results"][0]
    assert result["automation_classification"] == "manual_only"
    assert result["mapping_status"] == "disabled"
    assert result["status"] == "not_run"


def test_duplicate_active_mappings_rejected_and_delete_works() -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    payload: Dict[str, object] = {
        "story_id": story_id,
        "test_case_id": approved["test_case_id"],
        "framework": "playwright",
        "script_path": "e2e/_mapping_fixtures/explicit-ids.spec.ts",
        "test_identifier": "Reset email is sent for TC-001",
        "mapping_status": "needs_review",
        "automation_type": "UI",
    }
    first = client.post("/api/automation-mapping", json=payload)
    assert first.status_code == 200, first.text
    second = client.post("/api/automation-mapping", json=payload)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "duplicate_mapping"

    deleted = client.delete(f"/api/automation-mapping/{first.json()['mapping_id']}")
    assert deleted.status_code == 204

    again = client.post(
        "/api/automation-mapping",
        json={**payload, "mapping_status": "mapped"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["mapping_status"] == "mapped"

    run = client.post(
        "/api/qa-execution/runs",
        json={
            "story_id": story_id,
            "test_case_ids": [approved["test_case_id"]],
            "trigger_source": "manual",
        },
    )
    assert run.status_code == 200, run.text
    result = run.json()["results"][0]
    assert result["automation_classification"] == "automated"
    assert result["mapping_status"] == "mapped"
    assert result["script_path"] == "e2e/_mapping_fixtures/explicit-ids.spec.ts"
    assert result["status"] == "not_run"


def test_needs_review_is_not_ready_for_automation() -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    created = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "playwright",
            "script_path": "e2e/_mapping_fixtures/explicit-ids.spec.ts",
            "test_identifier": "Reset email is sent for TC-001",
            "mapping_status": "needs_review",
            "automation_type": "UI",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["automation_classification"] == "manual_only"

    run = client.post(
        "/api/qa-execution/runs",
        json={
            "story_id": story_id,
            "test_case_ids": [approved["test_case_id"]],
            "trigger_source": "manual",
        },
    )
    assert run.status_code == 200
    result = run.json()["results"][0]
    assert result["automation_classification"] == "manual_only"
    assert result["mapping_status"] == "needs_review"
