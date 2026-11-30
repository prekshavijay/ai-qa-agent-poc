"""Business logic for QA execution runs.

Creates runs, records manual results, and executes QA-confirmed mapped
Playwright/pytest scripts locally with safe subprocess argument lists.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.models.automation_mapping import AutomationMapping
from app.models.qa_execution import QaExecutionResult, QaExecutionRun
from app.models.test_case_management import TestCaseRecord, TestCaseVersion
from app.schemas.automation_mapping import (
    AutomationClassification,
    AutomationFramework,
    MappingStatus,
)
from app.schemas.qa_execution import (
    CreateExecutionRunRequest,
    ExecuteRunCaseSummary,
    ExecuteRunResponse,
    ExecutionResultResponse,
    ExecutionResultStatus,
    ExecutionRunDetailResponse,
    ExecutionRunListResponse,
    ExecutionRunResponse,
    RecordExecutionResultRequest,
    RunStatus,
    TriggerSource,
)
from app.schemas.test_case_management import ReviewStatus
from app.services.automation_mapping_service import AutomationMappingService
from app.services.test_execution_runner import (
    CaseExecutionOutcome,
    SubprocessRunner,
    case_artifact_dir,
    execute_mapped_test,
    resolve_evidence_file,
)

logger = get_logger(__name__)

_FINAL_STATUSES = {
    ExecutionResultStatus.PASSED.value,
    ExecutionResultStatus.FAILED.value,
    ExecutionResultStatus.BLOCKED.value,
}

_RUN_LOCKS: dict[str, threading.Lock] = {}
_RUN_LOCKS_GUARD = threading.Lock()


def _lock_for_run(run_id: str) -> threading.Lock:
    with _RUN_LOCKS_GUARD:
        lock = _RUN_LOCKS.get(run_id)
        if lock is None:
            lock = threading.Lock()
            _RUN_LOCKS[run_id] = lock
        return lock


class QaExecutionService:
    """Create execution runs from approved test cases and record results."""

    def __init__(
        self,
        mapping_service: Optional[AutomationMappingService] = None,
        *,
        project_root: Optional[Path] = None,
        subprocess_runner: Optional[SubprocessRunner] = None,
        timeout_seconds: float = 180,
        execute_case: Optional[
            Callable[..., CaseExecutionOutcome]
        ] = None,
    ) -> None:
        self._mapping_service = mapping_service or AutomationMappingService(
            project_root=project_root
        )
        self._project_root = project_root
        self._subprocess_runner = subprocess_runner
        self._timeout_seconds = timeout_seconds
        self._execute_case = execute_case or execute_mapped_test

    def create_run(
        self, db: Session, request: CreateExecutionRunRequest
    ) -> ExecutionRunDetailResponse:
        story_id = request.story_id.strip()
        test_case_ids = list(request.test_case_ids)
        duplicates = _duplicate_ids(test_case_ids)
        if duplicates:
            raise AppException(
                "Duplicate test case IDs cannot be added to the same execution run",
                status_code=422,
                code="duplicate_test_case",
                details={"test_case_ids": duplicates},
            )

        missing: List[str] = []
        not_approved: List[dict[str, str]] = []
        selected: List[Tuple[TestCaseRecord, TestCaseVersion]] = []

        for test_case_id in test_case_ids:
            record = self._get_record(db, story_id, test_case_id)
            if record is None:
                missing.append(test_case_id)
                continue
            if record.review_status != ReviewStatus.APPROVED.value:
                not_approved.append(
                    {
                        "test_case_id": test_case_id,
                        "review_status": record.review_status,
                    }
                )
                continue
            selected.append((record, self._approved_snapshot(record)))

        if missing:
            raise AppException(
                "One or more test case IDs are invalid or are not part of this story",
                status_code=422,
                code="invalid_test_case_ids",
                details={"test_case_ids": missing},
            )
        if not_approved:
            raise AppException(
                "Only approved test cases can be included in an execution run",
                status_code=422,
                code="test_case_not_approved",
                details={"test_cases": not_approved},
            )

        now = datetime.now(timezone.utc)
        run = QaExecutionRun(
            run_id=self._allocate_run_id(db),
            story_id=story_id,
            status=RunStatus.QUEUED.value,
            trigger_source=request.trigger_source.value,
            started_at=now,
            completed_at=None,
            total_test_cases=len(selected),
            passed_count=0,
            failed_count=0,
            blocked_count=0,
            not_run_count=len(selected),
        )
        db.add(run)
        db.flush()

        for record, version in selected:
            db.add(
                QaExecutionResult(
                    execution_run_id=run.id,
                    test_case_id=record.test_case_id,
                    test_case_record_id=record.id,
                    approved_version_id=version.id,
                    status=ExecutionResultStatus.NOT_RUN.value,
                    actual_result=None,
                    error_details=None,
                    evidence={},
                    started_at=None,
                    completed_at=None,
                    duration_seconds=None,
                )
            )
        db.flush()
        db.refresh(run)
        self._refresh_summary(run)
        db.commit()
        logger.info(
            "Created execution run run_id=%s story_id=%s cases=%d",
            run.run_id,
            run.story_id,
            run.total_test_cases,
        )
        return self._to_detail_with_db(db, self._require_run(db, run.run_id))

    def list_runs(
        self, db: Session, *, story_id: Optional[str] = None
    ) -> ExecutionRunListResponse:
        stmt = select(QaExecutionRun).order_by(
            QaExecutionRun.created_at.desc(),
            QaExecutionRun.id.desc(),
        )
        if story_id is not None and story_id.strip():
            stmt = stmt.where(QaExecutionRun.story_id == story_id.strip())
        runs = list(db.scalars(stmt).all())
        return ExecutionRunListResponse(
            total=len(runs),
            runs=[self._to_summary(run) for run in runs],
        )

    def get_run(self, db: Session, run_id: str) -> ExecutionRunDetailResponse:
        return self._to_detail_with_db(db, self._require_run(db, run_id))

    def record_result(
        self,
        db: Session,
        run_id: str,
        payload: RecordExecutionResultRequest,
    ) -> ExecutionRunDetailResponse:
        run = self._require_run(db, run_id)
        result = next(
            (item for item in run.results if item.test_case_id == payload.test_case_id),
            None,
        )
        if result is None:
            raise AppException(
                "This test case is not part of the execution run",
                status_code=404,
                code="test_case_not_in_run",
                details={"run_id": run.run_id, "test_case_id": payload.test_case_id},
            )

        result.status = payload.status.value
        provided = payload.model_fields_set
        if "actual_result" in provided:
            result.actual_result = payload.actual_result
        if "error_details" in provided:
            result.error_details = payload.error_details
        if "evidence" in provided and payload.evidence is not None:
            result.evidence = payload.evidence
        self._apply_timing(result, payload)
        self._refresh_summary(run)
        db.commit()
        logger.info(
            "Recorded execution result run_id=%s test_case_id=%s status=%s run_status=%s",
            run.run_id,
            result.test_case_id,
            result.status,
            run.status,
        )
        return self._to_detail_with_db(db, self._require_run(db, run.run_id))

    def execute_run(self, db: Session, run_id: str) -> ExecuteRunResponse:
        """Execute QA-confirmed mapped tests for a run.

        Only mappings with status `mapped` are executed. Manual-only,
        needs_review, and disabled cases stay not_run. Script paths come from
        stored mappings and are re-validated; the request never supplies a path.
        """
        cleaned = run_id.strip()
        lock = _lock_for_run(cleaned)
        if not lock.acquire(blocking=False):
            raise AppException(
                "This execution run is already running",
                status_code=409,
                code="execution_in_progress",
                details={"run_id": cleaned},
            )
        try:
            return self._execute_run_locked(db, cleaned)
        finally:
            lock.release()

    def list_artifacts(
        self, db: Session, run_id: str, test_case_id: str
    ) -> List[str]:
        run = self._require_run(db, run_id)
        result = next(
            (item for item in run.results if item.test_case_id == test_case_id),
            None,
        )
        if result is None:
            raise AppException(
                "This test case is not part of the execution run",
                status_code=404,
                code="test_case_not_in_run",
                details={"run_id": run.run_id, "test_case_id": test_case_id},
            )
        evidence = dict(result.evidence or {})
        artifacts = evidence.get("artifacts")
        if isinstance(artifacts, list):
            return [str(name) for name in artifacts]
        directory = case_artifact_dir(
            run.run_id, test_case_id, project_root=self._project_root
        )
        if not directory.is_dir():
            return []
        return sorted(path.name for path in directory.iterdir() if path.is_file())

    def open_artifact(
        self, db: Session, run_id: str, test_case_id: str, artifact_name: str
    ) -> Path:
        run = self._require_run(db, run_id)
        result = next(
            (item for item in run.results if item.test_case_id == test_case_id),
            None,
        )
        if result is None:
            raise AppException(
                "This test case is not part of the execution run",
                status_code=404,
                code="test_case_not_in_run",
                details={"run_id": run.run_id, "test_case_id": test_case_id},
            )
        try:
            return resolve_evidence_file(
                run.run_id,
                test_case_id,
                artifact_name,
                project_root=self._project_root,
            )
        except ValueError as exc:
            raise AppException(
                "Invalid artifact name",
                status_code=422,
                code="invalid_artifact_name",
                details={"artifact_name": artifact_name},
            ) from exc
        except FileNotFoundError as exc:
            raise AppException(
                "Artifact not found",
                status_code=404,
                code="not_found",
                details={"artifact_name": artifact_name},
            ) from exc

    def _execute_run_locked(self, db: Session, run_id: str) -> ExecuteRunResponse:
        run = self._require_run(db, run_id)
        if run.status == RunStatus.COMPLETED.value:
            raise AppException(
                "This execution run is already completed",
                status_code=409,
                code="execution_already_completed",
                details={"run_id": run.run_id},
            )

        # Concurrent callers are blocked by the in-memory lock. Status may already
        # be "running" after a previous automated pass left manual cases not_run.
        run.status = RunStatus.RUNNING.value
        if run.started_at is None:
            run.started_at = datetime.now(timezone.utc)
        db.commit()

        case_summaries: List[ExecuteRunCaseSummary] = []
        executed = 0
        skipped_manual = 0
        blocked = 0
        passed = 0
        failed = 0

        try:
            # Reload with relationships after commit.
            run = self._require_run(db, run_id)
            for result in sorted(run.results, key=lambda item: item.test_case_id):
                classification, mapping_status, mapping = (
                    self._mapping_service.classification_for_version(
                        db,
                        story_id=run.story_id,
                        test_case_id=result.test_case_id,
                        approved_version_id=result.approved_version_id,
                    )
                )

                if mapping_status != MappingStatus.MAPPED or mapping is None:
                    skipped_manual += 1
                    case_summaries.append(
                        ExecuteRunCaseSummary(
                            test_case_id=result.test_case_id,
                            status=ExecutionResultStatus(result.status),
                            automation_classification=classification,
                            mapping_status=mapping_status,
                            framework=mapping.framework if mapping else None,
                            script_path=mapping.script_path if mapping else None,
                            test_identifier=(
                                mapping.test_identifier if mapping else None
                            ),
                            reason=(
                                "Manual-only or not ready for automation; left as "
                                f"{result.status}"
                            ),
                        )
                    )
                    continue

                if result.status != ExecutionResultStatus.NOT_RUN.value:
                    case_summaries.append(
                        ExecuteRunCaseSummary(
                            test_case_id=result.test_case_id,
                            status=ExecutionResultStatus(result.status),
                            automation_classification=classification,
                            mapping_status=mapping_status,
                            framework=mapping.framework,
                            script_path=mapping.script_path,
                            test_identifier=mapping.test_identifier,
                            reason="Already has a final result; skipped",
                        )
                    )
                    continue

                outcome = self._run_mapped_case(run.run_id, mapping)
                result.status = outcome.status
                result.actual_result = outcome.actual_result
                result.error_details = outcome.error_details
                result.evidence = dict(outcome.evidence)
                result.started_at = outcome.started_at
                result.completed_at = outcome.completed_at
                result.duration_seconds = outcome.duration_seconds
                executed += 1
                if outcome.status == ExecutionResultStatus.PASSED.value:
                    passed += 1
                elif outcome.status == ExecutionResultStatus.FAILED.value:
                    failed += 1
                else:
                    blocked += 1
                case_summaries.append(
                    ExecuteRunCaseSummary(
                        test_case_id=result.test_case_id,
                        status=ExecutionResultStatus(outcome.status),
                        automation_classification=AutomationClassification.AUTOMATED,
                        mapping_status=MappingStatus.MAPPED,
                        framework=mapping.framework,
                        script_path=mapping.script_path,
                        test_identifier=mapping.test_identifier,
                        reason=outcome.error_details,
                    )
                )
                db.flush()

            self._refresh_summary(run)
            db.commit()
        except AppException:
            db.rollback()
            raise
        except Exception as exc:
            logger.exception("Automated execution failed unexpectedly run_id=%s", run_id)
            db.rollback()
            run = self._require_run(db, run_id)
            run.status = RunStatus.FAILED.value
            run.completed_at = None
            self._refresh_summary(run, preserve_failed=True)
            db.commit()
            raise AppException(
                "Automated execution failed unexpectedly",
                status_code=500,
                code="execution_failed",
                details={"run_id": run_id, "message": str(exc) or exc.__class__.__name__},
            ) from exc

        detail = self._to_detail_with_db(db, self._require_run(db, run_id))
        note = (
            f"Executed {executed} mapped test(s). "
            f"Skipped {skipped_manual} manual-only or not-ready case(s). "
            "Manual-only cases remain not_run, so the run stays incomplete until "
            "those results are recorded."
            if skipped_manual
            else f"Executed {executed} mapped test(s)."
        )
        logger.info(
            "Finished automated execution run_id=%s executed=%d skipped_manual=%d "
            "passed=%d failed=%d blocked=%d status=%s",
            run_id,
            executed,
            skipped_manual,
            passed,
            failed,
            blocked,
            detail.status.value,
        )
        return ExecuteRunResponse(
            run=detail,
            executed_count=executed,
            skipped_manual_count=skipped_manual,
            blocked_count=blocked,
            passed_count=passed,
            failed_count=failed,
            cases=case_summaries,
            note=note,
        )

    def _run_mapped_case(
        self, run_id: str, mapping: AutomationMapping
    ) -> CaseExecutionOutcome:
        try:
            framework = AutomationFramework(mapping.framework)
        except ValueError:
            return CaseExecutionOutcome(
                status=ExecutionResultStatus.BLOCKED.value,
                actual_result="Automated execution was blocked",
                error_details=f"Unsupported framework stored on mapping: {mapping.framework}",
                evidence={
                    "source": "automated_execution",
                    "mapping_id": mapping.mapping_id,
                    "script_path": mapping.script_path,
                    "test_identifier": mapping.test_identifier,
                },
            )
        return self._execute_case(
            framework=framework,
            script_path=mapping.script_path,
            test_identifier=mapping.test_identifier,
            run_id=run_id,
            test_case_id=mapping.test_case_id,
            mapping_id=mapping.mapping_id,
            project_root=self._project_root,
            timeout_seconds=self._timeout_seconds,
            runner=self._subprocess_runner,
        )

    def _allocate_run_id(self, db: Session) -> str:
        for _ in range(5):
            candidate = f"RUN-{uuid.uuid4().hex[:12].upper()}"
            existing = db.scalar(
                select(QaExecutionRun.id).where(QaExecutionRun.run_id == candidate)
            )
            if existing is None:
                return candidate
        raise AppException(
            "Could not allocate a unique run id",
            status_code=500,
            code="run_id_allocation_failed",
        )

    def _get_record(
        self, db: Session, story_id: str, test_case_id: str
    ) -> Optional[TestCaseRecord]:
        stmt = (
            select(TestCaseRecord)
            .where(
                TestCaseRecord.story_id == story_id,
                TestCaseRecord.test_case_id == test_case_id,
            )
            .options(selectinload(TestCaseRecord.versions))
        )
        return db.scalars(stmt).first()

    def _approved_snapshot(self, record: TestCaseRecord) -> TestCaseVersion:
        """Return the current approved snapshot, never a later draft."""
        for version in record.versions:
            if (
                version.version_number == record.current_version
                and version.is_approved_snapshot
            ):
                return version
        raise AppException(
            "Approved test case is missing its approved version snapshot",
            status_code=409,
            code="approved_version_missing",
            details={
                "test_case_id": record.test_case_id,
                "current_version": record.current_version,
            },
        )

    def _require_run(self, db: Session, run_id: str) -> QaExecutionRun:
        cleaned = run_id.strip()
        stmt = (
            select(QaExecutionRun)
            .where(QaExecutionRun.run_id == cleaned)
            .options(
                selectinload(QaExecutionRun.results).selectinload(
                    QaExecutionResult.approved_version
                )
            )
        )
        run = db.scalars(stmt).first()
        if run is None:
            raise AppException(
                "Execution run not found",
                status_code=404,
                code="not_found",
                details={"run_id": cleaned},
            )
        return run

    def _apply_timing(
        self, result: QaExecutionResult, payload: RecordExecutionResultRequest
    ) -> None:
        provided = payload.model_fields_set
        if "started_at" in provided and payload.started_at is not None:
            result.started_at = _as_utc(payload.started_at)
        if "completed_at" in provided and payload.completed_at is not None:
            result.completed_at = _as_utc(payload.completed_at)

        if payload.status != ExecutionResultStatus.NOT_RUN:
            now = datetime.now(timezone.utc)
            if result.started_at is None:
                result.started_at = now
            if result.completed_at is None:
                result.completed_at = now

        started = _as_utc(result.started_at) if result.started_at is not None else None
        completed = (
            _as_utc(result.completed_at) if result.completed_at is not None else None
        )
        if started is not None and completed is not None:
            delta = (completed - started).total_seconds()
            if delta < 0:
                raise AppException(
                    "completed_at must not be earlier than started_at",
                    status_code=422,
                    code="validation_error",
                    details={"test_case_id": result.test_case_id},
                )
            result.duration_seconds = delta
            return
        result.duration_seconds = None

    def _refresh_summary(
        self, run: QaExecutionRun, *, preserve_failed: bool = False
    ) -> None:
        results = list(run.results)
        run.total_test_cases = len(results)
        run.passed_count = _count(results, ExecutionResultStatus.PASSED.value)
        run.failed_count = _count(results, ExecutionResultStatus.FAILED.value)
        run.blocked_count = _count(results, ExecutionResultStatus.BLOCKED.value)
        run.not_run_count = _count(results, ExecutionResultStatus.NOT_RUN.value)
        accounted = (
            run.passed_count + run.failed_count + run.blocked_count + run.not_run_count
        )
        if accounted != run.total_test_cases:
            raise AppException(
                "Execution result statuses are inconsistent",
                status_code=500,
                code="invalid_execution_state",
                details={"run_id": run.run_id},
            )

        # A failed *test case* is a final result. Run status `failed` means the
        # executor itself failed unexpectedly and must not look completed.
        if run.total_test_cases > 0 and run.not_run_count == 0:
            if any(item.status not in _FINAL_STATUSES for item in results):
                raise AppException(
                    "Execution result statuses are inconsistent",
                    status_code=500,
                    code="invalid_execution_state",
                    details={"run_id": run.run_id},
                )
            run.status = RunStatus.COMPLETED.value
            run.completed_at = datetime.now(timezone.utc)
            return

        run.completed_at = None
        if preserve_failed or run.status == RunStatus.FAILED.value:
            run.status = RunStatus.FAILED.value
            return
        if run.not_run_count == run.total_test_cases:
            run.status = RunStatus.QUEUED.value
            return
        run.status = RunStatus.RUNNING.value

    def _to_summary(self, run: QaExecutionRun) -> ExecutionRunResponse:
        return ExecutionRunResponse(
            run_id=run.run_id,
            story_id=run.story_id,
            status=RunStatus(run.status),
            trigger_source=TriggerSource(run.trigger_source),
            started_at=run.started_at,
            completed_at=run.completed_at,
            total_test_cases=run.total_test_cases,
            passed_count=run.passed_count,
            failed_count=run.failed_count,
            blocked_count=run.blocked_count,
            not_run_count=run.not_run_count,
            created_at=run.created_at,
            updated_at=run.updated_at,
        )

    def _to_result(
        self,
        db: Session,
        run: QaExecutionRun,
        result: QaExecutionResult,
    ) -> ExecutionResultResponse:
        version = result.approved_version
        if version is None:
            raise AppException(
                "Approved version linked to this result is missing",
                status_code=500,
                code="approved_version_missing",
                details={
                    "run_id": run.run_id,
                    "test_case_id": result.test_case_id,
                    "approved_version_id": result.approved_version_id,
                },
            )
        classification, mapping_status, mapping = (
            self._mapping_service.classification_for_version(
                db,
                story_id=run.story_id,
                test_case_id=result.test_case_id,
                approved_version_id=result.approved_version_id,
            )
        )
        return ExecutionResultResponse(
            id=result.id,
            run_id=run.run_id,
            test_case_id=result.test_case_id,
            title=version.title,
            expected_result=version.expected_result,
            approved_version_id=result.approved_version_id,
            approved_version_number=version.version_number,
            status=ExecutionResultStatus(result.status),
            actual_result=result.actual_result,
            error_details=result.error_details,
            evidence=dict(result.evidence or {}),
            started_at=result.started_at,
            completed_at=result.completed_at,
            duration_seconds=result.duration_seconds,
            created_at=result.created_at,
            updated_at=result.updated_at,
            automation_classification=classification,
            mapping_status=mapping_status,
            mapping_id=mapping.mapping_id if mapping is not None else None,
            script_path=mapping.script_path if mapping is not None else None,
            test_identifier=mapping.test_identifier if mapping is not None else None,
        )

    def _to_detail_with_db(
        self, db: Session, run: QaExecutionRun
    ) -> ExecutionRunDetailResponse:
        summary = self._to_summary(run)
        results = [
            self._to_result(db, run, result)
            for result in sorted(run.results, key=lambda item: item.test_case_id)
        ]
        return ExecutionRunDetailResponse(
            **summary.model_dump(),
            results=results,
        )


def _duplicate_ids(test_case_ids: Sequence[str]) -> List[str]:
    seen: set[str] = set()
    duplicates: List[str] = []
    for test_case_id in test_case_ids:
        if test_case_id in seen and test_case_id not in duplicates:
            duplicates.append(test_case_id)
        seen.add(test_case_id)
    return duplicates


def _count(results: Sequence[QaExecutionResult], status: str) -> int:
    return sum(1 for item in results if item.status == status)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
