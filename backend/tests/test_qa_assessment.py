"""API tests for Final QA Assessment report generation and history."""

from __future__ import annotations

import uuid
from copy import deepcopy
from typing import Dict, List, Optional, Tuple

from fastapi.testclient import TestClient

from app.main import app
from app.services.qa_assessment_rules import ASSESSMENT_RULE_VERSION

client = TestClient(app)

BASE_ANALYSIS = {
    "story_id": "STORY-ASSESS",
    "story_summary": "Reset password flow for assessment tests.",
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
    "provider_note": "Deterministic mock provider — no external model called.",
}


def _story_id() -> str:
    return f"STORY-ASR-{uuid.uuid4().hex[:8].upper()}"


def _generate(story_id: Optional[str] = None) -> Tuple[str, List[dict], dict]:
    analysis = deepcopy(BASE_ANALYSIS)
    analysis["story_id"] = story_id or _story_id()
    generated = client.post("/api/test-cases/generate", json=analysis)
    assert generated.status_code == 200, generated.text
    story = client.get(f"/api/test-case-management/stories/{analysis['story_id']}")
    assert story.status_code == 200, story.text
    return analysis["story_id"], story.json()["test_cases"], analysis


def _approve(story_id: str, test_case_id: str) -> dict:
    response = client.post(
        f"/api/test-case-management/{test_case_id}/approve?story_id={story_id}",
        json={"reviewer_id": "qa-assessor"},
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


def _record(
    run_id: str,
    test_case_id: str,
    status: str,
    *,
    evidence: Optional[Dict] = None,
) -> dict:
    response = client.post(
        f"/api/qa-execution/runs/{run_id}/results",
        json={
            "test_case_id": test_case_id,
            "status": status,
            "actual_result": f"Recorded as {status}",
            "evidence": evidence or {"source": "manual"},
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _confirm_mapping(story_id: str, approved: dict) -> dict:
    response = client.post(
        "/api/automation-mapping",
        json={
            "story_id": story_id,
            "test_case_id": approved["test_case_id"],
            "framework": "playwright",
            "script_path": "e2e/complete-e2e.spec.ts",
            "test_identifier": "AI QA Agent POC — complete Steps 1–3 E2E with video",
            "mapping_status": "mapped",
            "automation_type": "UI",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _generate_assessment(story_id: str, analysis: Optional[dict] = None) -> dict:
    body = {}
    if analysis is not None:
        body["analysis"] = analysis
    response = client.post(
        f"/api/qa-assessment/stories/{story_id}/generate",
        json=body,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_assessment_health() -> None:
    response = client.get("/api/qa-assessment/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["module"] == "qa_assessment"
    assert payload["rule_version"] == ASSESSMENT_RULE_VERSION
    assert "deterministic" in payload["note"].lower()


def test_pass_report_with_manual_evidence() -> None:
    story_id, cases, analysis = _generate()
    # Approve one case per acceptance criterion so both ACs can be covered.
    by_ac: Dict[str, dict] = {}
    for case in cases:
        ac = case.get("acceptance_criterion_id")
        if ac and ac not in by_ac:
            by_ac[ac] = _approve(story_id, case["test_case_id"])
        if len(by_ac) >= 2:
            break
    assert len(by_ac) >= 2
    approved = list(by_ac.values())
    run = _create_run(story_id, [item["test_case_id"] for item in approved])
    for item in approved:
        _record(run["run_id"], item["test_case_id"], "passed")

    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] == "pass"
    assert report["rule_version"] == ASSESSMENT_RULE_VERSION
    assert report["summary_counts"]["passed"] == 2
    assert report["summary_counts"]["failed"] == 0
    assert report["summary_counts"]["manual_passed"] == 2
    assert report["summary_counts"]["automated_passed"] == 0
    assert all(
        item["coverage_status"] == "covered"
        for item in report["criterion_assessments"]
    )
    # Approved version references preserved on evidence.
    for ref in report["evidence_references"]:
        assert ref["approved_version_id"] > 0
        assert ref["approved_version_number"] >= 1


def test_fail_report_when_confirmed_test_fails() -> None:
    story_id, cases, analysis = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    run = _create_run(story_id, [approved["test_case_id"]])
    _record(run["run_id"], approved["test_case_id"], "failed")

    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] == "fail"
    assert report["summary_counts"]["failed"] == 1


def test_blocked_report_without_failure() -> None:
    story_id, cases, analysis = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    run = _create_run(story_id, [approved["test_case_id"]])
    _record(run["run_id"], approved["test_case_id"], "blocked")

    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] == "blocked"


def test_incomplete_when_not_run() -> None:
    story_id, cases, analysis = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    _create_run(story_id, [approved["test_case_id"]])

    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] == "incomplete"
    assert report["summary_counts"]["not_run"] >= 1


def test_fail_precedence_over_blocked() -> None:
    story_id, cases, analysis = _generate()
    first = _approve(story_id, cases[0]["test_case_id"])
    second = _approve(story_id, cases[1]["test_case_id"])
    run = _create_run(
        story_id, [first["test_case_id"], second["test_case_id"]]
    )
    _record(run["run_id"], first["test_case_id"], "failed")
    _record(run["run_id"], second["test_case_id"], "blocked")

    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] == "fail"


def test_no_approved_cases_cannot_pass() -> None:
    story_id, _cases, analysis = _generate()
    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] != "pass"
    assert report["final_status"] == "incomplete"
    assert report["summary_counts"]["total_approved_test_cases"] == 0


def test_manual_and_automated_kept_separate() -> None:
    story_id, cases, analysis = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    mapping = _confirm_mapping(story_id, approved)
    assert mapping["mapping_status"] == "mapped"

    run = _create_run(story_id, [approved["test_case_id"]])
    # Manual pass alone must not make a mapped case pass.
    _record(
        run["run_id"],
        approved["test_case_id"],
        "passed",
        evidence={"source": "manual"},
    )
    report = _generate_assessment(story_id, analysis)
    assert report["final_status"] == "incomplete"
    assert report["summary_counts"]["manual_passed"] >= 1
    assert report["summary_counts"]["automated_passed"] == 0
    assert report["summary_counts"]["automated_test_count"] >= 1

    # Automated failure with prior manual pass must FAIL, not PASS.
    _record(
        run["run_id"],
        approved["test_case_id"],
        "failed",
        evidence={
            "source": "automated_execution",
            "framework": "playwright",
            "exit_code": 1,
            "script_path": mapping["script_path"],
            "test_identifier": mapping["test_identifier"],
        },
    )
    failed_report = _generate_assessment(story_id, analysis)
    assert failed_report["final_status"] == "fail"
    assert failed_report["summary_counts"]["automated_failed"] >= 1


def test_immutable_report_history() -> None:
    story_id, cases, analysis = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    run = _create_run(story_id, [approved["test_case_id"]])

    first = _generate_assessment(story_id, analysis)
    assert first["final_status"] == "incomplete"

    _record(run["run_id"], approved["test_case_id"], "failed")
    second = _generate_assessment(story_id, analysis)
    assert second["final_status"] == "fail"
    assert second["assessment_id"] != first["assessment_id"]

    listed = client.get(f"/api/qa-assessment/stories/{story_id}")
    assert listed.status_code == 200
    payload = listed.json()
    assert payload["total"] >= 2
    ids = [item["assessment_id"] for item in payload["reports"]]
    assert first["assessment_id"] in ids
    assert second["assessment_id"] in ids

    # Earlier snapshot remains unchanged.
    fetched = client.get(f"/api/qa-assessment/reports/{first['assessment_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["final_status"] == "incomplete"
    assert fetched.json()["assessment_id"] == first["assessment_id"]


def test_preserves_approved_version_on_evidence() -> None:
    story_id, cases, analysis = _generate()
    approved = _approve(story_id, cases[0]["test_case_id"])
    run = _create_run(story_id, [approved["test_case_id"]])
    stored = _record(run["run_id"], approved["test_case_id"], "passed")
    result_row = next(
        item
        for item in stored["results"]
        if item["test_case_id"] == approved["test_case_id"]
    )

    report = _generate_assessment(story_id, analysis)
    refs = [
        item
        for item in report["evidence_references"]
        if item["test_case_id"] == approved["test_case_id"]
    ]
    assert refs
    assert refs[0]["approved_version_id"] == result_row["approved_version_id"]
    assert refs[0]["approved_version_number"] == result_row["approved_version_number"]
