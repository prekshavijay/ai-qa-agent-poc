"""Step 5C automated execution tests (subprocess mocked)."""

from __future__ import annotations

import shutil
import threading
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from fastapi.testclient import TestClient

from app.database.session import SessionLocal
from app.main import app
from app.services.automation_discovery import resolve_project_root
from app.services.qa_execution_service import QaExecutionService, _lock_for_run
from app.services.test_execution_runner import (
    SubprocessResult,
    build_playwright_command,
    build_pytest_command,
    redact_secrets,
)

client = TestClient(app)
PROJECT_ROOT = resolve_project_root()
FIXTURE_DIR = PROJECT_ROOT / "e2e" / "_mapping_fixtures"
FIXTURE_SPEC = FIXTURE_DIR / "exec-ids.spec.ts"
PYTEST_FIXTURE = PROJECT_ROOT / "backend" / "tests" / "_qa_exec_fixture_helpers.py"

BASE_ANALYSIS = {
    "story_id": "STORY-EXEC-AUTO",
    "story_summary": "Reset password flow for automated execution tests.",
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


def _story_id() -> str:
    return f"STORY-AUTO-{uuid.uuid4().hex[:10]}"


def _generate(story_id: Optional[str] = None) -> Tuple[str, List[dict]]:
    analysis = deepcopy(BASE_ANALYSIS)
    analysis["story_id"] = story_id or _story_id()
    response = client.post("/api/test-cases/generate", json=analysis)
    assert response.status_code == 200, response.text
    story = client.get(f"/api/test-case-management/stories/{analysis['story_id']}")
    assert story.status_code == 200
    return analysis["story_id"], story.json()["test_cases"]


def _approve(story_id: str, test_case_id: str) -> dict:
    response = client.post(
        f"/api/test-case-management/{test_case_id}/approve?story_id={story_id}",
        json={"comments": "Approved for automated execution"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _create_mapping(
    story_id: str,
    test_case_id: str,
    *,
    framework: str,
    script_path: str,
    test_identifier: str,
    mapping_status: str = "mapped",
    automation_type: str = "UI",
) -> dict:
    response = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": test_case_id,
            "framework": framework,
            "script_path": script_path,
            "test_identifier": test_identifier,
            "mapping_status": mapping_status,
            "automation_type": automation_type,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _create_run(story_id: str, test_case_ids: List[str]) -> dict:
    response = client.post(
        "/api/qa-execution/runs",
        json={
            "story_id": story_id,
            "test_case_ids": test_case_ids,
            "trigger_source": "manual",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _fake_runner_factory(
    *,
    exit_code: int = 0,
    stdout: str = "ok",
    stderr: str = "",
    timed_out: bool = False,
    delay: float = 0.0,
    captured: Optional[List[List[str]]] = None,
):
    def _runner(
        command: Sequence[str],
        cwd: Path,
        env: Dict[str, str],
        timeout_seconds: float,
    ) -> SubprocessResult:
        if captured is not None:
            captured.append(list(command))
        if delay:
            time.sleep(delay)
        started = datetime.now(timezone.utc)
        completed = datetime.now(timezone.utc)
        return SubprocessResult(
            command=list(command),
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            timed_out=timed_out,
            started_at=started,
            completed_at=completed,
            duration_seconds=max(timeout_seconds if timed_out else 0.01, 0.01),
        )

    return _runner


def setup_module() -> None:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    FIXTURE_SPEC.write_text(
        """\
import { test, expect } from '@playwright/test'

// test_case_id: TC-001
test('Automated reset email for TC-001', async ({ page }) => {
  await expect(page).toHaveURL(/.*/)
})
""",
        encoding="utf-8",
    )
    # Not named test_*.py so pytest collection ignores it; still a valid mapped path
    # would need to be under backend/tests. Use an existing real test file instead.
    PYTEST_FIXTURE.write_text(
        '"""Helper marker file for path validation demos."""\n',
        encoding="utf-8",
    )


def teardown_module() -> None:
    if FIXTURE_DIR.exists():
        shutil.rmtree(FIXTURE_DIR, ignore_errors=True)
    if PYTEST_FIXTURE.exists():
        PYTEST_FIXTURE.unlink()


def test_build_commands_are_argument_lists_and_reject_unsafe_paths() -> None:
    pw = build_playwright_command(
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
        project_root=PROJECT_ROOT,
    )
    assert pw[0].endswith("npx") or pw[0] == "npx" or "npx" in pw[0]
    assert "playwright" in pw
    assert "e2e/_mapping_fixtures/exec-ids.spec.ts" in pw
    assert "-g" in pw
    assert all(isinstance(part, str) for part in pw)

    py = build_pytest_command(
        script_path="backend/tests/test_health.py",
        test_identifier="test_health_endpoint",
        project_root=PROJECT_ROOT,
    )
    assert py[1:4] == ["-m", "pytest", "tests/test_health.py::test_health_endpoint"]

    try:
        build_playwright_command(
            script_path="../README.md",
            test_identifier="x",
            project_root=PROJECT_ROOT,
        )
        assert False, "expected ValueError"
    except ValueError:
        pass

    try:
        build_pytest_command(
            script_path="backend/tests/test_health.py",
            test_identifier="tests/test_health.py::test_health_endpoint; rm -rf /",
            project_root=PROJECT_ROOT,
        )
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_redact_secrets_from_logs() -> None:
    text = "API_KEY=super-secret\nAuthorization: Bearer abc.def.ghi\nplain"
    cleaned = redact_secrets(text)
    assert "super-secret" not in cleaned
    assert "abc.def.ghi" not in cleaned
    assert "[REDACTED]" in cleaned
    assert "plain" in cleaned


def test_execute_confirmed_playwright_mapping(monkeypatch) -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    mapping = _create_mapping(
        story_id,
        approved["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
        mapping_status="mapped",
        automation_type="UI",
    )
    run = _create_run(story_id, [approved["test_case_id"]])
    captured: List[List[str]] = []

    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(
            exit_code=0, stdout="1 passed", captured=captured
        ),
    )
    monkeypatch.setattr(
        "app.api.routes.qa_execution._service", lambda: service
    )

    response = client.post(f"/api/qa-execution/runs/{run['run_id']}/execute")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["executed_count"] == 1
    assert payload["skipped_manual_count"] == 0
    assert payload["passed_count"] == 1
    assert payload["run"]["status"] == "completed"
    result = payload["run"]["results"][0]
    assert result["status"] == "passed"
    assert result["approved_version_id"] == mapping["approved_version_id"]
    assert result["automation_classification"] == "automated"
    assert result["evidence"]["framework"] == "playwright"
    assert result["evidence"]["exit_code"] == 0
    assert "stdout.log" in result["evidence"]["artifacts"]
    assert captured and "playwright" in captured[0]

    artifacts = client.get(
        f"/api/qa-execution/runs/{run['run_id']}/results/"
        f"{approved['test_case_id']}/artifacts"
    )
    assert artifacts.status_code == 200
    assert "stdout.log" in artifacts.json()["artifacts"]

    stdout = client.get(
        f"/api/qa-execution/runs/{run['run_id']}/results/"
        f"{approved['test_case_id']}/artifacts/stdout.log"
    )
    assert stdout.status_code == 200
    assert "1 passed" in stdout.text


def test_execute_confirmed_pytest_mapping(monkeypatch) -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    mapping = _create_mapping(
        story_id,
        approved["test_case_id"],
        framework="pytest",
        script_path="backend/tests/test_health.py",
        test_identifier="test_health_endpoint",
        mapping_status="mapped",
        automation_type="API",
    )
    run = _create_run(story_id, [approved["test_case_id"]])
    captured: List[List[str]] = []
    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(
            exit_code=0, stdout="1 passed", captured=captured
        ),
    )
    monkeypatch.setattr("app.api.routes.qa_execution._service", lambda: service)

    response = client.post(f"/api/qa-execution/runs/{run['run_id']}/execute")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["executed_count"] == 1
    assert payload["run"]["results"][0]["status"] == "passed"
    assert payload["run"]["results"][0]["approved_version_id"] == mapping[
        "approved_version_id"
    ]
    assert any("pytest" in part for part in captured[0])
    assert any("tests/test_health.py::test_health_endpoint" in part for part in captured[0])


def test_skip_manual_and_reject_needs_review_and_disabled(monkeypatch) -> None:
    story_id, cases = _generate()
    first = _approve(story_id, cases[0]["test_case_id"])
    second = _approve(story_id, cases[1]["test_case_id"])
    third = _approve(story_id, cases[2]["test_case_id"])

    _create_mapping(
        story_id,
        first["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
        mapping_status="needs_review",
    )
    disabled = _create_mapping(
        story_id,
        second["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
        mapping_status="mapped",
    )
    client.put(
        f"/api/automation-mapping/{disabled['mapping_id']}",
        json={"mapping_status": "disabled"},
    )
    # third stays unmapped / manual_only

    run = _create_run(
        story_id, [first["test_case_id"], second["test_case_id"], third["test_case_id"]]
    )
    captured: List[List[str]] = []
    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(captured=captured),
    )
    monkeypatch.setattr("app.api.routes.qa_execution._service", lambda: service)

    response = client.post(f"/api/qa-execution/runs/{run['run_id']}/execute")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["executed_count"] == 0
    assert payload["skipped_manual_count"] == 3
    assert captured == []
    assert payload["run"]["not_run_count"] == 3
    assert payload["run"]["status"] in {"queued", "running"}
    assert all(item["status"] == "not_run" for item in payload["run"]["results"])


def test_missing_script_and_timeout_are_blocked(monkeypatch) -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    mapping = _create_mapping(
        story_id,
        approved["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
    )
    # Point mapping at a path that will disappear after create validation by
    # updating through DB-like overwrite via another create is hard; instead
    # delete the fixture temporarily after mapping, then restore.
    run = _create_run(story_id, [approved["test_case_id"]])
    FIXTURE_SPEC.unlink()
    try:
        service = QaExecutionService(
            project_root=PROJECT_ROOT,
            subprocess_runner=_fake_runner_factory(),
        )
        monkeypatch.setattr("app.api.routes.qa_execution._service", lambda: service)
        missing = client.post(f"/api/qa-execution/runs/{run['run_id']}/execute")
        assert missing.status_code == 200, missing.text
        result = missing.json()["run"]["results"][0]
        assert result["status"] == "blocked"
        assert "missing" in (result["error_details"] or "").lower()
        assert result["approved_version_id"] == mapping["approved_version_id"]
    finally:
        setup_module()

    story_id_2, cases_2 = _generate()
    approved_2 = _approve(story_id_2, cases_2[0]["test_case_id"])
    _create_mapping(
        story_id_2,
        approved_2["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
    )
    run_2 = _create_run(story_id_2, [approved_2["test_case_id"]])
    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(timed_out=True, stderr="hang"),
        timeout_seconds=1,
    )
    monkeypatch.setattr("app.api.routes.qa_execution._service", lambda: service)
    timed = client.post(f"/api/qa-execution/runs/{run_2['run_id']}/execute")
    assert timed.status_code == 200, timed.text
    result = timed.json()["run"]["results"][0]
    assert result["status"] == "blocked"
    assert "timed out" in (result["error_details"] or "").lower()
    assert result["evidence"]["timed_out"] is True


def test_failed_exit_updates_counts(monkeypatch) -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    manual = _approve(story_id, cases[1]["test_case_id"])
    _create_mapping(
        story_id,
        approved["test_case_id"],
        framework="pytest",
        script_path="backend/tests/test_health.py",
        test_identifier="test_health_endpoint",
        automation_type="API",
    )
    run = _create_run(story_id, [approved["test_case_id"], manual["test_case_id"]])
    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(
            exit_code=1, stdout="", stderr="assertion failed"
        ),
    )
    monkeypatch.setattr("app.api.routes.qa_execution._service", lambda: service)
    response = client.post(f"/api/qa-execution/runs/{run['run_id']}/execute")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["executed_count"] == 1
    assert payload["failed_count"] == 1
    assert payload["skipped_manual_count"] == 1
    assert payload["run"]["failed_count"] == 1
    assert payload["run"]["not_run_count"] == 1
    assert payload["run"]["status"] == "running"
    assert payload["run"]["completed_at"] is None


def test_prevent_concurrent_execution(monkeypatch) -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    _create_mapping(
        story_id,
        approved["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
    )
    run = _create_run(story_id, [approved["test_case_id"]])
    run_id = run["run_id"]

    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(delay=0.4, exit_code=0),
    )

    results: List[int] = []

    def _call() -> None:
        local = QaExecutionService(
            project_root=PROJECT_ROOT,
            subprocess_runner=_fake_runner_factory(delay=0.4, exit_code=0),
        )
        db = SessionLocal()
        try:
            try:
                local.execute_run(db, run_id)
                results.append(200)
            except Exception as exc:  # noqa: BLE001
                code = getattr(exc, "status_code", 500)
                results.append(int(code))
        finally:
            db.close()

    # Ensure lock helper is warm.
    _lock_for_run(run_id)
    t1 = threading.Thread(target=_call)
    t2 = threading.Thread(target=_call)
    t1.start()
    time.sleep(0.05)
    t2.start()
    t1.join()
    t2.join()
    assert sorted(results) == [200, 409]
    # Silence unused service binding for lint clarity
    assert service is not None


def test_artifact_endpoint_rejects_traversal(monkeypatch) -> None:
    story_id, cases = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    _create_mapping(
        story_id,
        approved["test_case_id"],
        framework="playwright",
        script_path="e2e/_mapping_fixtures/exec-ids.spec.ts",
        test_identifier="Automated reset email for TC-001",
    )
    run = _create_run(story_id, [approved["test_case_id"]])
    service = QaExecutionService(
        project_root=PROJECT_ROOT,
        subprocess_runner=_fake_runner_factory(exit_code=0),
    )
    monkeypatch.setattr("app.api.routes.qa_execution._service", lambda: service)
    client.post(f"/api/qa-execution/runs/{run['run_id']}/execute")

    bad = client.get(
        f"/api/qa-execution/runs/{run['run_id']}/results/"
        f"{approved['test_case_id']}/artifacts/../stdout.log"
    )
    assert bad.status_code in {404, 422}

    escaped = client.get(
        f"/api/qa-execution/runs/{run['run_id']}/results/"
        f"{approved['test_case_id']}/artifacts/%2e%2e%2fstdout.log"
    )
    assert escaped.status_code in {404, 422}
