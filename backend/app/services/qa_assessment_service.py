"""Final QA Assessment service — consolidates recorded evidence into snapshots."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.models.qa_assessment import (
    QaAcceptanceCriterionAssessment,
    QaAssessmentEvidenceReference,
    QaAssessmentReport,
)
from app.models.qa_execution import QaExecutionResult, QaExecutionRun
from app.models.test_case_management import TestCaseRecord, TestCaseVersion
from app.schemas.automation_mapping import (
    AutomationClassification,
    MappingStatus,
)
from app.schemas.qa_assessment import (
    AssessmentReportDetail,
    AssessmentReportListResponse,
    AssessmentReportSummary,
    AssessmentSummaryCounts,
    CriterionAssessmentResponse,
    CoverageStatus,
    EvidenceChannel,
    EvidenceReferenceResponse,
    FinalAssessmentStatus,
    GenerateAssessmentRequest,
)
from app.schemas.test_case_management import ReviewStatus
from app.services.automation_discovery import resolve_project_root
from app.services.automation_mapping_service import AutomationMappingService
from app.services.qa_assessment_rules import (
    ASSESSMENT_RULE_VERSION,
    ApprovedCaseInput,
    CriterionInput,
    RecordedResult,
    run_assessment,
)
from app.services.test_execution_runner import list_artifact_names

logger = get_logger(__name__)


class QaAssessmentService:
    """Generate and retrieve immutable Final QA Assessment reports."""

    def __init__(
        self,
        *,
        mapping_service: Optional[AutomationMappingService] = None,
        project_root: Optional[Path] = None,
    ) -> None:
        self._project_root = project_root or resolve_project_root()
        self._mapping_service = mapping_service or AutomationMappingService(
            project_root=self._project_root
        )

    def generate(
        self,
        db: Session,
        story_id: str,
        request: Optional[GenerateAssessmentRequest] = None,
    ) -> AssessmentReportDetail:
        story_id = story_id.strip()
        if not story_id:
            raise AppException(
                "story_id must not be empty",
                status_code=422,
                code="validation_error",
            )
        request = request or GenerateAssessmentRequest()

        approved_records = self._load_approved_records(db, story_id)
        runs = self._load_runs(db, story_id, request.execution_run_ids)
        run_ids = [run.run_id for run in runs]

        approved_cases: List[ApprovedCaseInput] = []
        results_by_case: Dict[str, List[RecordedResult]] = {}

        for record in approved_records:
            version = self._approved_version(record)
            if version is None:
                raise AppException(
                    "Approved test case is missing an approved version snapshot",
                    status_code=409,
                    code="approved_version_missing",
                    details={
                        "story_id": story_id,
                        "test_case_id": record.test_case_id,
                    },
                )
            classification, mapping_status, _mapping = (
                self._mapping_service.classification_for_version(
                    db,
                    story_id=story_id,
                    test_case_id=record.test_case_id,
                    approved_version_id=version.id,
                )
            )
            approved_cases.append(
                ApprovedCaseInput(
                    test_case_id=record.test_case_id,
                    acceptance_criterion_id=record.acceptance_criterion_id,
                    approved_version_id=version.id,
                    approved_version_number=version.version_number,
                    needs_clarification=bool(version.needs_clarification),
                    mapping_status=mapping_status.value,
                    is_automated=(
                        classification == AutomationClassification.AUTOMATED
                        and mapping_status == MappingStatus.MAPPED
                    ),
                )
            )
            results_by_case[record.test_case_id] = self._results_for_case(
                runs, record.test_case_id
            )

        criteria = self._resolve_criteria(approved_records, request)
        decision = run_assessment(
            approved_cases=approved_cases,
            criteria=criteria,
            results_by_case=results_by_case,
        )

        story_summary = None
        analysis_status = None
        if request.analysis is not None:
            story_summary = request.analysis.story_summary
            analysis_status = request.analysis.analysis_status.value

        assessed_at = datetime.now(timezone.utc)
        assessment_id = self._new_assessment_id(db)

        report = QaAssessmentReport(
            assessment_id=assessment_id,
            story_id=story_id,
            final_status=decision.final_status.value,
            rule_version=ASSESSMENT_RULE_VERSION,
            assessed_at=assessed_at,
            story_summary=story_summary,
            analysis_status=analysis_status,
            summary_counts=dict(decision.summary_counts),
            input_execution_run_ids=run_ids,
            decision_reasons=list(decision.decision_reasons),
            narrative_summary=decision.narrative_summary,
        )
        db.add(report)
        db.flush()

        for criterion in decision.criterion_assessments:
            db.add(
                QaAcceptanceCriterionAssessment(
                    assessment_report_id=report.id,
                    criterion_id=criterion.criterion_id,
                    original_text=criterion.original_text,
                    linked_test_case_ids=list(criterion.linked_test_case_ids),
                    approved_linked_count=criterion.approved_linked_count,
                    manual_statuses=dict(criterion.manual_statuses),
                    automated_statuses=dict(criterion.automated_statuses),
                    coverage_status=criterion.coverage_status.value,
                    notes=list(criterion.notes),
                )
            )

        for case in decision.case_assessments:
            self._add_evidence_refs(db, report.id, case)

        db.commit()
        logger.info(
            "Generated QA assessment assessment_id=%s story_id=%s status=%s "
            "approved=%d runs=%d",
            assessment_id,
            story_id,
            decision.final_status.value,
            len(approved_cases),
            len(run_ids),
        )
        return self.get_report(db, assessment_id)

    def list_for_story(self, db: Session, story_id: str) -> AssessmentReportListResponse:
        story_id = story_id.strip()
        if not story_id:
            raise AppException(
                "story_id must not be empty",
                status_code=422,
                code="validation_error",
            )
        stmt = (
            select(QaAssessmentReport)
            .where(QaAssessmentReport.story_id == story_id)
            .order_by(
                QaAssessmentReport.assessed_at.desc(),
                QaAssessmentReport.id.desc(),
            )
        )
        reports = list(db.scalars(stmt).all())
        return AssessmentReportListResponse(
            story_id=story_id,
            total=len(reports),
            reports=[self._to_summary(item) for item in reports],
        )

    def get_report(self, db: Session, assessment_id: str) -> AssessmentReportDetail:
        report = self._require_report(db, assessment_id)
        return self._to_detail(report)

    def _add_evidence_refs(self, db: Session, report_id: int, case) -> None:
        # Always record a reference for the required channel outcome.
        refs: List[tuple] = []
        if case.manual_result is not None:
            refs.append((EvidenceChannel.MANUAL.value, case.manual_result, case.manual_status.value))
        if case.automated_result is not None:
            refs.append(
                (
                    EvidenceChannel.AUTOMATED.value,
                    case.automated_result,
                    case.automated_status.value,
                )
            )
        if not refs:
            db.add(
                QaAssessmentEvidenceReference(
                    assessment_report_id=report_id,
                    test_case_id=case.test_case_id,
                    approved_version_id=case.approved_version_id,
                    approved_version_number=case.approved_version_number,
                    channel=EvidenceChannel.NONE.value,
                    run_id=None,
                    result_status=case.overall_status.value,
                    mapping_status=case.mapping_status,
                    evidence_metadata={"note": "No recorded execution evidence"},
                    artifact_names=[],
                )
            )
            return

        for channel, result, status in refs:
            evidence = dict(result.evidence or {})
            # Strip anything that looks like a secret-bearing env dump.
            evidence.pop("env", None)
            evidence.pop("credentials", None)
            evidence.pop("access_token", None)
            db.add(
                QaAssessmentEvidenceReference(
                    assessment_report_id=report_id,
                    test_case_id=case.test_case_id,
                    approved_version_id=result.approved_version_id,
                    approved_version_number=result.approved_version_number,
                    channel=channel,
                    run_id=result.run_id,
                    result_status=status,
                    mapping_status=case.mapping_status,
                    evidence_metadata=evidence,
                    artifact_names=list(result.artifact_names),
                )
            )

    def _load_approved_records(
        self, db: Session, story_id: str
    ) -> List[TestCaseRecord]:
        stmt = (
            select(TestCaseRecord)
            .where(
                TestCaseRecord.story_id == story_id,
                TestCaseRecord.review_status == ReviewStatus.APPROVED.value,
            )
            .options(selectinload(TestCaseRecord.versions))
            .order_by(TestCaseRecord.test_case_id.asc())
        )
        return list(db.scalars(stmt).all())

    def _approved_version(self, record: TestCaseRecord) -> Optional[TestCaseVersion]:
        approved = [
            version
            for version in record.versions
            if version.is_approved_snapshot
            and version.version_number == record.current_version
        ]
        if approved:
            return approved[0]
        # Fallback: latest approved snapshot if current_version drifted.
        snapshots = [
            version for version in record.versions if version.is_approved_snapshot
        ]
        if not snapshots:
            return None
        return max(snapshots, key=lambda item: item.version_number)

    def _load_runs(
        self,
        db: Session,
        story_id: str,
        execution_run_ids: Optional[Sequence[str]],
    ) -> List[QaExecutionRun]:
        stmt = (
            select(QaExecutionRun)
            .where(QaExecutionRun.story_id == story_id)
            .options(
                selectinload(QaExecutionRun.results).selectinload(
                    QaExecutionResult.approved_version
                )
            )
            .order_by(QaExecutionRun.created_at.asc(), QaExecutionRun.id.asc())
        )
        runs = list(db.scalars(stmt).all())
        if execution_run_ids is None:
            return runs

        wanted = {item.strip() for item in execution_run_ids}
        selected = [run for run in runs if run.run_id in wanted]
        missing = wanted - {run.run_id for run in selected}
        if missing:
            raise AppException(
                "One or more execution_run_ids were not found for this story",
                status_code=404,
                code="execution_run_not_found",
                details={"story_id": story_id, "missing_run_ids": sorted(missing)},
            )
        return selected

    def _results_for_case(
        self, runs: Sequence[QaExecutionRun], test_case_id: str
    ) -> List[RecordedResult]:
        collected: List[RecordedResult] = []
        for run in runs:
            for result in run.results:
                if result.test_case_id != test_case_id:
                    continue
                version = result.approved_version
                artifacts: List[str] = []
                try:
                    artifacts = list_artifact_names(
                        run.run_id,
                        test_case_id,
                        project_root=self._project_root,
                    )
                except Exception:
                    artifacts = []
                collected.append(
                    RecordedResult(
                        run_id=run.run_id,
                        test_case_id=result.test_case_id,
                        approved_version_id=result.approved_version_id,
                        approved_version_number=(
                            version.version_number if version is not None else 0
                        ),
                        status=result.status,
                        evidence=dict(result.evidence or {}),
                        completed_at=result.completed_at,
                        updated_at=result.updated_at,
                        artifact_names=artifacts,
                    )
                )
        return collected

    def _resolve_criteria(
        self,
        approved_records: Sequence[TestCaseRecord],
        request: GenerateAssessmentRequest,
    ) -> List[CriterionInput]:
        text_by_id: Dict[str, str] = {}
        order: List[str] = []

        if request.analysis is not None:
            for item in request.analysis.acceptance_criteria:
                if item.criterion_id not in text_by_id:
                    order.append(item.criterion_id)
                text_by_id[item.criterion_id] = item.description

        for record in approved_records:
            for criterion_id in record.linked_acceptance_criterion_ids or []:
                if criterion_id not in text_by_id:
                    order.append(criterion_id)
                    text_by_id[criterion_id] = (
                        "(Acceptance criterion text was not provided with this "
                        "assessment; ID reconstructed from linked test cases.)"
                    )
            if record.acceptance_criterion_id:
                cid = record.acceptance_criterion_id
                if cid not in text_by_id:
                    order.append(cid)
                    text_by_id[cid] = (
                        "(Acceptance criterion text was not provided with this "
                        "assessment; ID reconstructed from linked test cases.)"
                    )

        return [
            CriterionInput(criterion_id=cid, original_text=text_by_id[cid])
            for cid in order
        ]

    def _new_assessment_id(self, db: Session) -> str:
        for _ in range(8):
            candidate = f"ASR-{uuid.uuid4().hex[:12].upper()}"
            exists = db.scalar(
                select(QaAssessmentReport.id).where(
                    QaAssessmentReport.assessment_id == candidate
                )
            )
            if exists is None:
                return candidate
        raise AppException(
            "Could not allocate assessment_id",
            status_code=500,
            code="assessment_id_allocation_failed",
        )

    def _require_report(self, db: Session, assessment_id: str) -> QaAssessmentReport:
        cleaned = assessment_id.strip()
        stmt = (
            select(QaAssessmentReport)
            .where(QaAssessmentReport.assessment_id == cleaned)
            .options(
                selectinload(QaAssessmentReport.criterion_assessments),
                selectinload(QaAssessmentReport.evidence_references),
            )
        )
        report = db.scalars(stmt).first()
        if report is None:
            raise AppException(
                "Assessment report not found",
                status_code=404,
                code="not_found",
                details={"assessment_id": cleaned},
            )
        return report

    def _to_summary(self, report: QaAssessmentReport) -> AssessmentReportSummary:
        counts = AssessmentSummaryCounts(**(report.summary_counts or {}))
        return AssessmentReportSummary(
            assessment_id=report.assessment_id,
            story_id=report.story_id,
            final_status=FinalAssessmentStatus(report.final_status),
            rule_version=report.rule_version,
            assessed_at=report.assessed_at,
            story_summary=report.story_summary,
            analysis_status=report.analysis_status,
            summary_counts=counts,
            input_execution_run_ids=list(report.input_execution_run_ids or []),
            decision_reasons=list(report.decision_reasons or []),
            narrative_summary=report.narrative_summary or "",
            created_at=report.created_at,
        )

    def _to_detail(self, report: QaAssessmentReport) -> AssessmentReportDetail:
        summary = self._to_summary(report)
        criteria = [
            CriterionAssessmentResponse(
                criterion_id=item.criterion_id,
                original_text=item.original_text,
                linked_test_case_ids=list(item.linked_test_case_ids or []),
                approved_linked_count=item.approved_linked_count,
                manual_statuses=dict(item.manual_statuses or {}),
                automated_statuses=dict(item.automated_statuses or {}),
                coverage_status=CoverageStatus(item.coverage_status),
                notes=list(item.notes or []),
            )
            for item in report.criterion_assessments
        ]
        evidence = [
            EvidenceReferenceResponse(
                test_case_id=item.test_case_id,
                approved_version_id=item.approved_version_id,
                approved_version_number=item.approved_version_number,
                channel=EvidenceChannel(item.channel),
                run_id=item.run_id,
                result_status=item.result_status,
                mapping_status=item.mapping_status,
                evidence_metadata=dict(item.evidence_metadata or {}),
                artifact_names=list(item.artifact_names or []),
            )
            for item in report.evidence_references
        ]
        return AssessmentReportDetail(
            **summary.model_dump(),
            criterion_assessments=criteria,
            evidence_references=evidence,
        )
