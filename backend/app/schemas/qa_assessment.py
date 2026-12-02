"""Schemas for Final QA Assessment and Reporting."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.requirements import RequirementAnalysisResponse


class FinalAssessmentStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    BLOCKED = "blocked"
    INCOMPLETE = "incomplete"


class CoverageStatus(str, Enum):
    COVERED = "covered"
    PARTIALLY_COVERED = "partially_covered"
    NOT_COVERED = "not_covered"
    BLOCKED = "blocked"


class EvidenceChannel(str, Enum):
    MANUAL = "manual"
    AUTOMATED = "automated"
    NONE = "none"


class GenerateAssessmentRequest(BaseModel):
    """Optional inputs for generating a new immutable assessment snapshot.

    Analysis is optional because Step 1 does not persist analysis in the DB.
    When provided, acceptance criterion text is snapshotted into the report.
    When omitted, criterion IDs are reconstructed from linked test case records.
    """

    analysis: Optional[RequirementAnalysisResponse] = None
    execution_run_ids: Optional[List[str]] = None

    @field_validator("execution_run_ids")
    @classmethod
    def strip_run_ids(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        cleaned: List[str] = []
        for item in value:
            run_id = item.strip()
            if not run_id:
                raise ValueError("execution_run_id must not be empty")
            cleaned.append(run_id)
        return cleaned


class AssessmentSummaryCounts(BaseModel):
    total_approved_test_cases: int = 0
    passed: int = 0
    failed: int = 0
    blocked: int = 0
    not_run: int = 0
    automated_test_count: int = 0
    manual_test_count: int = 0
    tests_requiring_clarification: int = 0
    tests_without_automation_mappings: int = 0
    manual_passed: int = 0
    manual_failed: int = 0
    manual_blocked: int = 0
    manual_not_run: int = 0
    automated_passed: int = 0
    automated_failed: int = 0
    automated_blocked: int = 0
    automated_not_run: int = 0
    acceptance_criteria_total: int = 0
    acceptance_criteria_covered: int = 0
    acceptance_criteria_partially_covered: int = 0
    acceptance_criteria_not_covered: int = 0
    acceptance_criteria_blocked: int = 0


class CriterionAssessmentResponse(BaseModel):
    criterion_id: str
    original_text: str
    linked_test_case_ids: List[str]
    approved_linked_count: int
    manual_statuses: Dict[str, Any]
    automated_statuses: Dict[str, Any]
    coverage_status: CoverageStatus
    notes: List[str] = Field(default_factory=list)


class EvidenceReferenceResponse(BaseModel):
    test_case_id: str
    approved_version_id: int
    approved_version_number: int
    channel: EvidenceChannel
    run_id: Optional[str] = None
    result_status: str
    mapping_status: str
    evidence_metadata: Dict[str, Any] = Field(default_factory=dict)
    artifact_names: List[str] = Field(default_factory=list)


class AssessmentReportSummary(BaseModel):
    assessment_id: str
    story_id: str
    final_status: FinalAssessmentStatus
    rule_version: str
    assessed_at: datetime
    story_summary: Optional[str] = None
    analysis_status: Optional[str] = None
    summary_counts: AssessmentSummaryCounts
    input_execution_run_ids: List[str]
    decision_reasons: List[str]
    narrative_summary: str
    created_at: datetime


class AssessmentReportDetail(AssessmentReportSummary):
    criterion_assessments: List[CriterionAssessmentResponse]
    evidence_references: List[EvidenceReferenceResponse]


class AssessmentReportListResponse(BaseModel):
    story_id: str
    total: int
    reports: List[AssessmentReportSummary]


class QaAssessmentHealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    module: Literal["qa_assessment"] = "qa_assessment"
    rule_version: str
    note: str
