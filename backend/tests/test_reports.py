"""QA reports: traceability, coverage, gaps, run results, summary, Markdown."""

from __future__ import annotations

import uuid
from typing import List

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

STORY = {
    "title": "Reset a forgotten password",
    "description": "As a registered user, I want to reset my password by email.",
    "acceptance_criteria": [
        "Given a registered email, when the user submits the reset form, then the system sends a reset link to that email.",
        "The reset link expires after 30 minutes.",
    ],
}


def _story_with_cases() -> tuple[str, dict, List[dict]]:
    story_id = f"RPT-{uuid.uuid4().hex[:8]}"
    analysis = client.post("/api/requirements/analyze", json=dict(STORY, story_id=story_id)).json()
    generation = client.post("/api/test-cases/generate", json=analysis).json()
    assert generation["persistence"]["status"] == "saved", generation["persistence"]
    cases = client.get(f"/api/test-case-management/stories/{story_id}").json()["test_cases"]
    return story_id, analysis, cases


def _approve(story_id: str, case: dict) -> None:
    response = client.post(
        f"/api/test-case-management/{case['test_case_id']}/approve?story_id={story_id}",
        json={"comments": "ok"},
    )
    assert response.status_code == 200, response.text


def _approvable(cases: List[dict]) -> List[dict]:
    return [c for c in cases if not c.get("needs_clarification")]


def test_story_report_traces_requirements_to_cases_and_results() -> None:
    story_id, analysis, cases = _story_with_cases()
    approvable = _approvable(cases)
    assert len(approvable) >= 2
    first, second = approvable[0], approvable[1]
    _approve(story_id, first)
    _approve(story_id, second)

    run = client.post(
        "/api/qa-execution/runs",
        json={"story_id": story_id, "test_case_ids": [first["test_case_id"], second["test_case_id"]],
              "trigger_source": "manual"},
    ).json()
    for case, status in ((first, "passed"), (second, "failed")):
        recorded = client.post(
            f"/api/qa-execution/runs/{run['run_id']}/results",
            json={"test_case_id": case["test_case_id"], "status": status,
                  "actual_result": "observed", "evidence": {"source": "manual"}},
        )
        assert recorded.status_code == 200, recorded.text

    report = client.get(f"/api/reports/stories/{story_id}").json()
    assert report["stored"] is True and report["latest_analysis_version"] == 1

    requirement_ids = {r["requirement_id"] for r in analysis["functional_requirements"]} | {
        r["requirement_id"] for r in analysis["non_functional_requirements"]
    }
    assert {r["requirement_id"] for r in report["requirements"]} == requirement_ids
    assert report["coverage"]["requirements"] == len(requirement_ids)
    assert report["coverage"]["test_cases"] == len(cases)
    assert report["coverage"]["approved_cases"] == 2

    by_case = {tc["test_case_id"]: (r, tc) for r in report["requirements"] for tc in r["test_cases"]}
    assert by_case[first["test_case_id"]][1]["latest_result"]["status"] == "passed"
    assert by_case[second["test_case_id"]][1]["latest_result"]["status"] == "failed"
    assert by_case[second["test_case_id"]][0]["coverage"] == "failing"

    kinds = {g["kind"] for g in report["gaps"]}
    assert "failing_requirement" in kinds
    assert report["gaps"][0]["severity"] == "high"  # sorted most severe first

    assert report["runs"][0]["run_id"] == run["run_id"]
    assert report["runs"][0]["pass_rate"] == 0.5

    run_report = client.get(f"/api/reports/runs/{run['run_id']}").json()
    assert {r["status"] for r in run_report["results"]} == {"passed", "failed"}
    assert run_report["requirements_failing"] == [second["requirement_id"]]
    assert all(r["automated"] is False for r in run_report["results"])


def test_new_analysis_version_marks_cases_outdated() -> None:
    story_id, _, cases = _story_with_cases()
    client.post(
        "/api/requirements/analyze",
        json=dict(STORY, story_id=story_id, title="Reset a forgotten password (v2)"),
    )
    report = client.get(f"/api/reports/stories/{story_id}").json()
    assert report["latest_analysis_version"] == 2
    assert report["coverage"]["outdated_cases"] == len(cases)
    assert any(g["kind"] == "outdated_cases" for g in report["gaps"])


def test_untested_requirement_is_a_high_gap() -> None:
    story_id = f"RPT-{uuid.uuid4().hex[:8]}"
    client.post("/api/requirements/analyze", json=dict(STORY, story_id=story_id))
    report = client.get(f"/api/reports/stories/{story_id}").json()
    assert report["coverage"]["with_test_cases"] == 0
    assert all(r["coverage"] == "none" for r in report["requirements"])
    assert sum(g["kind"] == "untested_requirement" for g in report["gaps"]) == report["coverage"]["requirements"]


def test_markdown_exports() -> None:
    story_id, _, cases = _story_with_cases()
    case = _approvable(cases)[0]
    _approve(story_id, case)
    run = client.post(
        "/api/qa-execution/runs",
        json={"story_id": story_id, "test_case_ids": [case["test_case_id"]], "trigger_source": "manual"},
    ).json()

    story_md = client.get(f"/api/reports/stories/{story_id}/markdown")
    assert story_md.status_code == 200
    assert story_md.headers["content-type"].startswith("text/markdown")
    assert f'filename="qa-report-{story_id}.md"' in story_md.headers["content-disposition"]
    text = story_md.text
    assert text.startswith("# QA report: Reset a forgotten password")
    assert "## Traceability" in text and case["test_case_id"] in text

    run_md = client.get(f"/api/reports/runs/{run['run_id']}/markdown").text
    assert run_md.startswith(f"# Run report: {run['run_id']}")
    assert "· not run" in run_md


def test_summary_includes_story() -> None:
    story_id, _, _ = _story_with_cases()
    summary = client.get("/api/reports/summary").json()
    row = next(r for r in summary["rows"] if r["story_id"] == story_id)
    assert row["requirements"] >= 1 and row["test_cases"] >= 1
    assert summary["stories"] >= 1


def test_unknown_story_and_run_return_404() -> None:
    assert client.get("/api/reports/stories/NOPE-RPT").status_code == 404
    assert client.get("/api/reports/runs/NOPE-RUN").status_code == 404
