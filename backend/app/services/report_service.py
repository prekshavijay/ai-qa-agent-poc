"""QA reports built from stored stories, test cases, mappings, and runs.

Read-only: reports never change data. Computed in Python, which is fine at
POC volume; move aggregation into SQL if story counts grow large.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.models.automation_mapping import AutomationMapping
from app.models.qa_execution import QaExecutionResult, QaExecutionRun
from app.models.stories import StoryAnalysis, StoryRecord
from app.models.test_case_management import TestCaseRecord, TestCaseVersion
from app.schemas.reports import (
    Coverage,
    Gap,
    LatestResult,
    ReportSummary,
    RunReport,
    RunResultRow,
    RunSummary,
    StoryReport,
    StorySummaryRow,
    TraceRequirement,
    TraceTestCase,
)
from app.schemas.requirements import RequirementAnalysisResponse

FINAL = ("passed", "failed", "blocked")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_automated(result: QaExecutionResult) -> bool:
    return (result.evidence or {}).get("source") == "automated_execution"


def _run_summary(run: QaExecutionRun) -> RunSummary:
    executed = run.passed_count + run.failed_count + run.blocked_count
    return RunSummary(
        run_id=run.run_id,
        status=run.status,
        trigger_source=run.trigger_source,
        created_at=run.created_at,
        completed_at=run.completed_at,
        total=run.total_test_cases,
        passed=run.passed_count,
        failed=run.failed_count,
        blocked=run.blocked_count,
        not_run=run.not_run_count,
        pass_rate=round(run.passed_count / executed, 4) if executed else None,
    )


class ReportService:
    # ── story report ────────────────────────────────────────────────────

    def story_report(self, db: Session, story_id: str) -> StoryReport:
        story_id = story_id.strip()
        record = db.scalar(select(StoryRecord).where(StoryRecord.story_id == story_id))
        cases = self._cases(db, story_id)
        runs = self._runs(db, story_id)
        if record is None and not cases and not runs:
            raise AppException(
                "No story, test cases, or runs found for this story ID",
                status_code=404,
                code="report_story_not_found",
                details={"story_id": story_id},
            )

        analysis = self._latest_analysis(db, record)
        latest_version = record.latest_analysis_version if record else 0
        approved_versions = self._approved_versions(cases)
        automated = self._automated_record_ids(db, story_id, approved_versions)
        latest_results = self._latest_results(runs)

        trace_cases: Dict[str, List[TraceTestCase]] = {}
        for case in cases:
            current = next(
                (v for v in case.versions if v.version_number == case.current_version), None
            )
            trace_cases.setdefault(case.requirement_id, []).append(
                TraceTestCase(
                    test_case_id=case.test_case_id,
                    title=current.title if current else case.test_case_id,
                    review_status=case.review_status,
                    current_version=case.current_version,
                    source_analysis_version=case.source_analysis_version,
                    outdated=bool(
                        case.source_analysis_version
                        and latest_version
                        and case.source_analysis_version < latest_version
                    ),
                    automated=case.id in automated,
                    latest_result=latest_results.get(case.id),
                )
            )

        requirements = self._requirements(analysis, trace_cases)
        coverage = self._coverage(requirements, cases, automated)
        open_questions = analysis.clarification_questions if analysis else []
        return StoryReport(
            story_id=story_id,
            stored=record is not None,
            title=record.title if record else None,
            source=record.source if record else None,
            external_url=record.external_url if record else None,
            latest_analysis_version=latest_version,
            analysis_status=analysis.analysis_status.value if analysis else None,
            open_questions=open_questions,
            generated_at=_now(),
            coverage=coverage,
            requirements=requirements,
            gaps=self._gaps(record, analysis, requirements, coverage),
            runs=[_run_summary(r) for r in reversed(runs)],
        )

    # ── run report ──────────────────────────────────────────────────────

    def run_report(self, db: Session, run_id: str) -> RunReport:
        run = db.scalar(
            select(QaExecutionRun)
            .where(QaExecutionRun.run_id == run_id.strip())
            .options(selectinload(QaExecutionRun.results))
        )
        if run is None:
            raise AppException(
                "Run not found", status_code=404, code="run_not_found", details={"run_id": run_id}
            )
        record_ids = {r.test_case_record_id for r in run.results}
        version_ids = {r.approved_version_id for r in run.results}
        records = {
            r.id: r
            for r in db.scalars(select(TestCaseRecord).where(TestCaseRecord.id.in_(record_ids))).all()
        } if record_ids else {}
        versions = {
            v.id: v
            for v in db.scalars(select(TestCaseVersion).where(TestCaseVersion.id.in_(version_ids))).all()
        } if version_ids else {}
        story = db.scalar(select(StoryRecord).where(StoryRecord.story_id == run.story_id))

        rows: List[RunResultRow] = []
        failing: Set[str] = set()
        for result in sorted(run.results, key=lambda r: r.test_case_id):
            record = records.get(result.test_case_record_id)
            version = versions.get(result.approved_version_id)
            requirement_id = record.requirement_id if record else "?"
            if result.status in ("failed", "blocked"):
                failing.add(requirement_id)
            artifacts = (result.evidence or {}).get("artifacts")
            rows.append(
                RunResultRow(
                    test_case_id=result.test_case_id,
                    title=version.title if version else result.test_case_id,
                    requirement_id=requirement_id,
                    approved_version=version.version_number if version else 0,
                    status=result.status,
                    automated=_is_automated(result),
                    actual_result=result.actual_result,
                    error_details=result.error_details,
                    duration_seconds=result.duration_seconds,
                    evidence_files=len(artifacts) if isinstance(artifacts, list) else 0,
                )
            )
        return RunReport(
            story_id=run.story_id,
            story_title=story.title if story else None,
            generated_at=_now(),
            run=_run_summary(run),
            results=rows,
            requirements_failing=sorted(failing),
        )

    # ── summary ─────────────────────────────────────────────────────────

    def summary(self, db: Session) -> ReportSummary:
        story_ids: Set[str] = set(db.scalars(select(StoryRecord.story_id)).all())
        story_ids |= set(db.scalars(select(TestCaseRecord.story_id).distinct()).all())
        rows: List[StorySummaryRow] = []
        totals = Counter()
        for story_id in sorted(story_ids):
            report = self.story_report(db, story_id)
            c = report.coverage
            latest_run = report.runs[0] if report.runs else None
            rows.append(
                StorySummaryRow(
                    story_id=story_id,
                    title=report.title,
                    source=report.source,
                    requirements=c.requirements,
                    requirement_coverage=round(c.with_approved_cases / c.requirements, 4)
                    if c.requirements else 0.0,
                    test_cases=c.test_cases,
                    approved_cases=c.approved_cases,
                    automated_cases=c.automated_cases,
                    latest_run=latest_run,
                    high_gaps=sum(g.severity == "high" for g in report.gaps),
                )
            )
            totals.update(
                requirements=c.requirements,
                covered=c.with_approved_cases,
                test_cases=c.test_cases,
                approved=c.approved_cases,
                automated=c.automated_cases,
                runs=len(report.runs),
            )
            for run in report.runs:
                totals.update(passed=run.passed, failed=run.failed, blocked=run.blocked)
        return ReportSummary(
            generated_at=_now(),
            stories=len(rows),
            requirements=totals["requirements"],
            requirements_covered=totals["covered"],
            test_cases=totals["test_cases"],
            approved_cases=totals["approved"],
            automated_cases=totals["automated"],
            runs=totals["runs"],
            results_passed=totals["passed"],
            results_failed=totals["failed"],
            results_blocked=totals["blocked"],
            rows=rows,
        )

    # ── data helpers ────────────────────────────────────────────────────

    @staticmethod
    def _cases(db: Session, story_id: str) -> List[TestCaseRecord]:
        return list(
            db.scalars(
                select(TestCaseRecord)
                .where(TestCaseRecord.story_id == story_id)
                .options(selectinload(TestCaseRecord.versions))
                .order_by(TestCaseRecord.test_case_id)
            ).all()
        )

    @staticmethod
    def _runs(db: Session, story_id: str) -> List[QaExecutionRun]:
        """Oldest first, so later runs override earlier results."""
        return list(
            db.scalars(
                select(QaExecutionRun)
                .where(QaExecutionRun.story_id == story_id)
                .options(selectinload(QaExecutionRun.results))
                .order_by(QaExecutionRun.created_at, QaExecutionRun.id)
            ).all()
        )

    @staticmethod
    def _latest_analysis(
        db: Session, record: Optional[StoryRecord]
    ) -> Optional[RequirementAnalysisResponse]:
        if record is None or not record.latest_analysis_version:
            return None
        stored = db.scalar(
            select(StoryAnalysis).where(
                StoryAnalysis.story_record_id == record.id,
                StoryAnalysis.version_number == record.latest_analysis_version,
            )
        )
        return RequirementAnalysisResponse.model_validate(stored.result) if stored else None

    @staticmethod
    def _approved_versions(cases: List[TestCaseRecord]) -> Dict[int, int]:
        """test case record id -> id of its newest approved version."""
        out: Dict[int, int] = {}
        for case in cases:
            approved = [v for v in case.versions if v.is_approved_snapshot]
            if approved:
                out[case.id] = max(approved, key=lambda v: v.version_number).id
        return out

    @staticmethod
    def _automated_record_ids(
        db: Session, story_id: str, approved_versions: Dict[int, int]
    ) -> Set[int]:
        mappings = db.scalars(
            select(AutomationMapping).where(
                AutomationMapping.story_id == story_id,
                AutomationMapping.mapping_status == "mapped",
            )
        ).all()
        return {
            m.test_case_record_id
            for m in mappings
            if approved_versions.get(m.test_case_record_id) == m.approved_version_id
        }

    @staticmethod
    def _latest_results(runs: List[QaExecutionRun]) -> Dict[int, LatestResult]:
        latest: Dict[int, LatestResult] = {}
        for run in runs:
            for result in run.results:
                if result.status in FINAL:
                    latest[result.test_case_record_id] = LatestResult(
                        run_id=run.run_id,
                        status=result.status,
                        executed_at=result.completed_at or run.completed_at or run.created_at,
                        automated=_is_automated(result),
                    )
        return latest

    @staticmethod
    def _requirements(
        analysis: Optional[RequirementAnalysisResponse],
        trace_cases: Dict[str, List[TraceTestCase]],
    ) -> List[TraceRequirement]:
        rows: List[Tuple[str, str, str, Optional[str], Optional[str], bool]] = []
        if analysis:
            for r in analysis.functional_requirements:
                rows.append((r.requirement_id, "functional", r.description, r.priority.value, r.testability_status.value, True))
            for r in analysis.non_functional_requirements:
                rows.append((r.requirement_id, "non_functional", r.description, r.priority.value, r.testability_status.value, True))
        known = {row[0] for row in rows}
        # Cases that point at requirements the latest analysis no longer has.
        for requirement_id in sorted(set(trace_cases) - known):
            rows.append((requirement_id, "unknown", "Not in the latest analysis.", None, None, False))

        out: List[TraceRequirement] = []
        for rid, kind, description, priority, testability, current in rows:
            cases = trace_cases.get(rid, [])
            approved = [c for c in cases if c.review_status == "approved"]
            results = [c.latest_result.status for c in approved if c.latest_result]
            if not cases:
                coverage = "none"
            elif not approved:
                coverage = "drafted"
            elif any(s in ("failed", "blocked") for s in results):
                coverage = "failing"
            elif results:
                coverage = "passed"
            else:
                coverage = "approved"
            out.append(TraceRequirement(
                requirement_id=rid, kind=kind, description=description, priority=priority,
                testability_status=testability, in_latest_analysis=current,
                test_cases=cases, coverage=coverage,
            ))
        return out

    @staticmethod
    def _coverage(
        requirements: List[TraceRequirement], cases: List[TestCaseRecord], automated: Set[int]
    ) -> Coverage:
        current = [r for r in requirements if r.in_latest_analysis]
        all_cases = [c for r in requirements for c in r.test_cases]
        return Coverage(
            requirements=len(current),
            with_test_cases=sum(bool(r.test_cases) for r in current),
            with_approved_cases=sum(r.coverage in ("approved", "passed", "failing") for r in current),
            executed=sum(r.coverage in ("passed", "failing") for r in current),
            passed=sum(r.coverage == "passed" for r in current),
            failing=sum(r.coverage == "failing" for r in current),
            test_cases=len(cases),
            by_review_status=dict(Counter(c.review_status for c in cases)),
            approved_cases=sum(c.review_status == "approved" for c in cases),
            automated_cases=len(automated),
            outdated_cases=sum(c.outdated for c in all_cases),
        )

    @staticmethod
    def _gaps(
        record: Optional[StoryRecord],
        analysis: Optional[RequirementAnalysisResponse],
        requirements: List[TraceRequirement],
        coverage: Coverage,
    ) -> List[Gap]:
        gaps: List[Gap] = []
        for r in requirements:
            if not r.in_latest_analysis:
                gaps.append(Gap(severity="medium", kind="orphaned_cases", ref=r.requirement_id,
                                message=f"{len(r.test_cases)} test case(s) point at {r.requirement_id}, which is not in the latest analysis."))
            elif r.coverage == "none":
                gaps.append(Gap(severity="high", kind="untested_requirement", ref=r.requirement_id,
                                message=f"{r.requirement_id} has no test cases."))
            elif r.coverage == "failing":
                gaps.append(Gap(severity="high", kind="failing_requirement", ref=r.requirement_id,
                                message=f"{r.requirement_id} has a failed or blocked latest result."))
            elif r.coverage == "drafted":
                gaps.append(Gap(severity="medium", kind="unapproved_cases", ref=r.requirement_id,
                                message=f"{r.requirement_id} has test cases but none is approved."))
            elif r.coverage == "approved":
                gaps.append(Gap(severity="low", kind="not_executed", ref=r.requirement_id,
                                message=f"{r.requirement_id} has approved cases that have never been executed."))
        if coverage.outdated_cases:
            gaps.append(Gap(severity="medium", kind="outdated_cases",
                            message=f"{coverage.outdated_cases} test case(s) were generated from an older analysis version and may not match the current story."))
        if analysis and analysis.analysis_status.value != "complete":
            gaps.append(Gap(severity="medium", kind="analysis_incomplete",
                            message=f"The latest analysis is '{analysis.analysis_status.value}' with {len(analysis.clarification_questions)} open question(s)."))
        if record is None:
            gaps.append(Gap(severity="low", kind="story_not_stored",
                            message="The story text was never stored; requirements are inferred from test cases."))
        manual_only = coverage.approved_cases - coverage.automated_cases
        if manual_only > 0:
            gaps.append(Gap(severity="low", kind="manual_only",
                            message=f"{manual_only} approved test case(s) have no confirmed automation."))
        order = {"high": 0, "medium": 1, "low": 2}
        return sorted(gaps, key=lambda g: order[g.severity])
