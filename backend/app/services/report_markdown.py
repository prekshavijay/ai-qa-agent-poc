"""Render QA reports as Markdown for download."""

from __future__ import annotations

from typing import List, Optional

from app.schemas.reports import RunReport, RunSummary, StoryReport

_ICON = {"passed": "✅ passed", "failed": "❌ failed", "blocked": "⛔ blocked", "not_run": "· not run"}
_COVERAGE = {
    "none": "❌ no test cases",
    "drafted": "📝 drafted, not approved",
    "approved": "☑️ approved, not executed",
    "passed": "✅ passed",
    "failing": "❌ failing",
}


def _cell(value: object) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


def _pct(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "–"


def _rate(value: Optional[float]) -> str:
    return f"{round(value * 100)}%" if value is not None else "–"


def _runs_table(runs: List[RunSummary]) -> List[str]:
    lines = ["| Run | Status | Total | Passed | Failed | Blocked | Not run | Pass rate | Created |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in runs:
        lines.append(f"| {r.run_id} | {r.status} | {r.total} | {r.passed} | {r.failed} | {r.blocked} | "
                     f"{r.not_run} | {_rate(r.pass_rate)} | {r.created_at:%Y-%m-%d %H:%M} |")
    return lines


def story_markdown(report: StoryReport) -> str:
    c = report.coverage
    title = report.title or report.story_id
    out: List[str] = [f"# QA report: {_cell(title)}", ""]
    meta = [f"**Story:** {report.story_id}"]
    if report.external_url:
        meta.append(f"[Open in Jira]({report.external_url})")
    if report.latest_analysis_version:
        meta.append(f"**Analysis:** v{report.latest_analysis_version} ({report.analysis_status})")
    meta.append(f"**Generated:** {report.generated_at:%Y-%m-%d %H:%M} UTC")
    out += [" · ".join(meta), "", "## Coverage", "",
            "| Measure | Value |", "|---|---|",
            f"| Requirements | {c.requirements} |",
            f"| With test cases | {c.with_test_cases} ({_pct(c.with_test_cases, c.requirements)}) |",
            f"| With approved test cases | {c.with_approved_cases} ({_pct(c.with_approved_cases, c.requirements)}) |",
            f"| Executed | {c.executed} ({_pct(c.executed, c.requirements)}) |",
            f"| Passing | {c.passed} · failing {c.failing} |",
            f"| Test cases | {c.test_cases} (approved {c.approved_cases}, automated {c.automated_cases}) |",
            f"| Outdated test cases | {c.outdated_cases} |", ""]

    out += ["## Gaps", ""]
    if report.gaps:
        out += [f"- **{g.severity}** · {_cell(g.message)}" for g in report.gaps]
    else:
        out.append("No gaps found.")
    out.append("")

    out += ["## Traceability", "",
            "| Requirement | Coverage | Test case | Review | Automated | Latest result |",
            "|---|---|---|---|---|---|"]
    for r in report.requirements:
        label = f"**{r.requirement_id}** {_cell(r.description)}"
        if not r.test_cases:
            out.append(f"| {label} | {_COVERAGE[r.coverage]} | – | – | – | – |")
        for i, tc in enumerate(r.test_cases):
            result = _ICON[tc.latest_result.status] + f" ({tc.latest_result.run_id})" if tc.latest_result else "–"
            name = f"{tc.test_case_id} {_cell(tc.title)}" + (" ⚠️ outdated" if tc.outdated else "")
            out.append(f"| {label if i == 0 else ''} | {_COVERAGE[r.coverage] if i == 0 else ''} | {name} | "
                       f"{tc.review_status} | {'yes' if tc.automated else 'no'} | {result} |")
    out.append("")

    if report.open_questions:
        out += ["## Open questions", ""] + [f"- {_cell(q)}" for q in report.open_questions] + [""]
    out += ["## Runs", ""]
    out += _runs_table(report.runs) if report.runs else ["No runs yet."]
    out.append("")
    return "\n".join(out)


def run_markdown(report: RunReport) -> str:
    r = report.run
    out: List[str] = [f"# Run report: {r.run_id}", "",
                      f"**Story:** {report.story_id}" + (f" · {_cell(report.story_title)}" if report.story_title else "")
                      + f" · **Generated:** {report.generated_at:%Y-%m-%d %H:%M} UTC", ""]
    out += _runs_table([r]) + [""]
    if report.requirements_failing:
        out += [f"**Requirements with failed or blocked cases:** {', '.join(report.requirements_failing)}", ""]
    out += ["## Results", "",
            "| Test case | Requirement | Approved version | Result | How | Duration | Evidence | Notes |",
            "|---|---|---|---|---|---|---|---|"]
    for row in report.results:
        notes = row.error_details or row.actual_result or ""
        duration = f"{row.duration_seconds:.1f}s" if row.duration_seconds is not None else "–"
        out.append(f"| {row.test_case_id} {_cell(row.title)} | {row.requirement_id} | v{row.approved_version} | "
                   f"{_ICON[row.status]} | {'automated' if row.automated else 'manual'} | {duration} | "
                   f"{row.evidence_files} | {_cell(notes)[:300]} |")
    out.append("")
    return "\n".join(out)
