"""QA reporting: story traceability, run results, and a cross-story summary."""

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel

ResultStatus = Literal["not_run", "passed", "failed", "blocked"]


class LatestResult(BaseModel):
    run_id: str
    status: ResultStatus
    executed_at: Optional[datetime] = None
    automated: bool = False


class TraceTestCase(BaseModel):
    test_case_id: str
    title: str
    review_status: str
    current_version: int
    source_analysis_version: Optional[int] = None
    outdated: bool = False  # generated from an older analysis version
    automated: bool = False  # approved version has a confirmed (mapped) script
    latest_result: Optional[LatestResult] = None


class TraceRequirement(BaseModel):
    requirement_id: str
    kind: str  # functional | non_functional | unknown
    description: str
    priority: Optional[str] = None
    testability_status: Optional[str] = None
    in_latest_analysis: bool = True
    test_cases: List[TraceTestCase]
    coverage: Literal["none", "drafted", "approved", "passed", "failing"]


class Coverage(BaseModel):
    requirements: int
    with_test_cases: int
    with_approved_cases: int
    executed: int
    passed: int
    failing: int
    test_cases: int
    by_review_status: Dict[str, int]
    approved_cases: int
    automated_cases: int
    outdated_cases: int


class Gap(BaseModel):
    severity: Literal["high", "medium", "low"]
    kind: str
    message: str
    ref: Optional[str] = None


class RunSummary(BaseModel):
    run_id: str
    status: str
    trigger_source: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    total: int
    passed: int
    failed: int
    blocked: int
    not_run: int
    pass_rate: Optional[float] = None  # passed / executed, None when nothing ran


class StoryReport(BaseModel):
    story_id: str
    stored: bool
    title: Optional[str] = None
    source: Optional[str] = None
    external_url: Optional[str] = None
    latest_analysis_version: int = 0
    analysis_status: Optional[str] = None
    open_questions: List[str] = []
    generated_at: datetime
    coverage: Coverage
    requirements: List[TraceRequirement]
    gaps: List[Gap]
    runs: List[RunSummary]


class RunResultRow(BaseModel):
    test_case_id: str
    title: str
    requirement_id: str
    approved_version: int
    status: ResultStatus
    automated: bool
    actual_result: Optional[str] = None
    error_details: Optional[str] = None
    duration_seconds: Optional[float] = None
    evidence_files: int = 0


class RunReport(BaseModel):
    story_id: str
    story_title: Optional[str] = None
    generated_at: datetime
    run: RunSummary
    results: List[RunResultRow]
    requirements_failing: List[str]


class StorySummaryRow(BaseModel):
    story_id: str
    title: Optional[str] = None
    source: Optional[str] = None
    requirements: int
    requirement_coverage: float  # share of requirements with an approved case
    test_cases: int
    approved_cases: int
    automated_cases: int
    latest_run: Optional[RunSummary] = None
    high_gaps: int


class ReportSummary(BaseModel):
    generated_at: datetime
    stories: int
    requirements: int
    requirements_covered: int
    test_cases: int
    approved_cases: int
    automated_cases: int
    runs: int
    results_passed: int
    results_failed: int
    results_blocked: int
    rows: List[StorySummaryRow]
