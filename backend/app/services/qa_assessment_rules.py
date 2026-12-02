"""Deterministic Final QA Assessment decision rules.

Rule version: qa-assessment-rules-v1

An LLM must never invent results or override these rules. Narrative text is
derived from the same recorded evidence and final status.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple

ASSESSMENT_RULE_VERSION = "qa-assessment-rules-v1"


class FinalStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    BLOCKED = "blocked"
    INCOMPLETE = "incomplete"


class CoverageStatus(str, Enum):
    COVERED = "covered"
    PARTIALLY_COVERED = "partially_covered"
    NOT_COVERED = "not_covered"
    BLOCKED = "blocked"


class ResultStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"
    NOT_RUN = "not_run"


class EvidenceChannel(str, Enum):
    MANUAL = "manual"
    AUTOMATED = "automated"
    NONE = "none"


@dataclass
class RecordedResult:
    """One execution result row used as assessment evidence."""

    run_id: str
    test_case_id: str
    approved_version_id: int
    approved_version_number: int
    status: str
    evidence: Dict[str, Any]
    completed_at: Optional[datetime]
    updated_at: Optional[datetime]
    artifact_names: List[str] = field(default_factory=list)


@dataclass
class ApprovedCaseInput:
    test_case_id: str
    acceptance_criterion_id: Optional[str]
    approved_version_id: int
    approved_version_number: int
    needs_clarification: bool
    mapping_status: str  # mapped | needs_review | disabled | unmapped
    is_automated: bool


@dataclass
class CriterionInput:
    criterion_id: str
    original_text: str


@dataclass
class CaseAssessment:
    test_case_id: str
    approved_version_id: int
    approved_version_number: int
    mapping_status: str
    is_automated: bool
    needs_clarification: bool
    required_channel: EvidenceChannel
    manual_status: ResultStatus
    automated_status: ResultStatus
    overall_status: ResultStatus
    manual_result: Optional[RecordedResult] = None
    automated_result: Optional[RecordedResult] = None
    notes: List[str] = field(default_factory=list)


@dataclass
class CriterionAssessment:
    criterion_id: str
    original_text: str
    linked_test_case_ids: List[str]
    approved_linked_count: int
    manual_statuses: Dict[str, str]
    automated_statuses: Dict[str, str]
    coverage_status: CoverageStatus
    notes: List[str] = field(default_factory=list)


@dataclass
class AssessmentDecision:
    final_status: FinalStatus
    case_assessments: List[CaseAssessment]
    criterion_assessments: List[CriterionAssessment]
    summary_counts: Dict[str, int]
    decision_reasons: List[str]
    narrative_summary: str


def is_automated_evidence(evidence: Optional[Dict[str, Any]]) -> bool:
    """Classify a stored result as automated based on recorded evidence only."""
    if not evidence or not isinstance(evidence, dict):
        return False
    source = str(evidence.get("source") or "").lower()
    if source in {"automated_execution", "automated", "playwright", "pytest"}:
        return True
    framework = str(evidence.get("framework") or "").lower()
    if framework in {"playwright", "pytest"}:
        return True
    if "exit_code" in evidence:
        return True
    if evidence.get("script_path") and evidence.get("test_identifier"):
        return True
    return False


def _result_status(value: str) -> ResultStatus:
    try:
        return ResultStatus(value)
    except ValueError:
        return ResultStatus.NOT_RUN


def _sort_key(result: RecordedResult) -> Tuple[datetime, datetime, str]:
    completed = result.completed_at or datetime.min
    updated = result.updated_at or datetime.min
    # Prefer timezone-aware comparison by normalizing naive to UTC-less min
    if completed.tzinfo is not None:
        completed = completed.replace(tzinfo=None)
    if updated.tzinfo is not None:
        updated = updated.replace(tzinfo=None)
    return (completed, updated, result.run_id)


def pick_latest_by_channel(
    results: Sequence[RecordedResult],
) -> Tuple[Optional[RecordedResult], Optional[RecordedResult]]:
    """Return (latest_manual, latest_automated) among recorded results."""
    manual: List[RecordedResult] = []
    automated: List[RecordedResult] = []
    for item in results:
        if is_automated_evidence(item.evidence):
            automated.append(item)
        else:
            # Results still not_run with empty evidence are treated as no channel
            # until a final status is recorded; keep them available as manual slot.
            manual.append(item)

    latest_manual = max(manual, key=_sort_key) if manual else None
    latest_automated = max(automated, key=_sort_key) if automated else None
    return latest_manual, latest_automated


def assess_case(
    case: ApprovedCaseInput,
    results: Sequence[RecordedResult],
) -> CaseAssessment:
    """Assess one approved test case from recorded evidence only."""
    manual_result, automated_result = pick_latest_by_channel(results)
    notes: List[str] = []

    manual_status = (
        _result_status(manual_result.status)
        if manual_result is not None
        else ResultStatus.NOT_RUN
    )
    automated_status = (
        _result_status(automated_result.status)
        if automated_result is not None
        else ResultStatus.NOT_RUN
    )

    # Ignore not_run placeholders that have never been executed when a later
    # same-channel final result exists — already handled by pick_latest.

    if case.is_automated:
        required = EvidenceChannel.AUTOMATED
        notes.append(
            "Mapped automation requires a confirmed automated result; "
            "a manual pass alone is not sufficient."
        )
    else:
        required = EvidenceChannel.MANUAL
        notes.append("Manual-only case requires a confirmed manual result.")

    # Any confirmed failure on either channel fails the case.
    if ResultStatus.FAILED in {manual_status, automated_status}:
        overall = ResultStatus.FAILED
        if manual_status == ResultStatus.FAILED and automated_status == ResultStatus.PASSED:
            notes.append(
                "Manual failed while automated passed — overall is failed "
                "(results are not combined into a pass)."
            )
        if automated_status == ResultStatus.FAILED and manual_status == ResultStatus.PASSED:
            notes.append(
                "Automated failed while manual passed — overall is failed "
                "(results are not combined into a pass)."
            )
    elif required == EvidenceChannel.AUTOMATED:
        if automated_status == ResultStatus.BLOCKED:
            overall = ResultStatus.BLOCKED
        elif automated_status == ResultStatus.PASSED:
            # Manual failure already handled above; automated pass is required evidence.
            overall = ResultStatus.PASSED
        else:
            overall = ResultStatus.NOT_RUN
            if manual_status == ResultStatus.PASSED:
                notes.append(
                    "Manual result is passed but automated evidence is missing — "
                    "case remains not_run for assessment."
                )
    else:
        if manual_status == ResultStatus.BLOCKED:
            overall = ResultStatus.BLOCKED
        elif manual_status == ResultStatus.PASSED:
            overall = ResultStatus.PASSED
        else:
            overall = ResultStatus.NOT_RUN

    if case.needs_clarification and overall != ResultStatus.FAILED:
        notes.append("Approved version still requires clarification.")

    return CaseAssessment(
        test_case_id=case.test_case_id,
        approved_version_id=case.approved_version_id,
        approved_version_number=case.approved_version_number,
        mapping_status=case.mapping_status,
        is_automated=case.is_automated,
        needs_clarification=case.needs_clarification,
        required_channel=required,
        manual_status=manual_status,
        automated_status=automated_status,
        overall_status=overall,
        manual_result=manual_result,
        automated_result=automated_result,
        notes=notes,
    )


def assess_criterion(
    criterion: CriterionInput,
    linked_cases: Sequence[CaseAssessment],
) -> CriterionAssessment:
    """Coverage for one acceptance criterion from linked case assessments."""
    linked_ids = [item.test_case_id for item in linked_cases]
    manual_statuses = {item.test_case_id: item.manual_status.value for item in linked_cases}
    automated_statuses = {
        item.test_case_id: item.automated_status.value for item in linked_cases
    }
    notes: List[str] = []

    if not linked_cases:
        notes.append("No approved test cases are linked to this acceptance criterion.")
        return CriterionAssessment(
            criterion_id=criterion.criterion_id,
            original_text=criterion.original_text,
            linked_test_case_ids=[],
            approved_linked_count=0,
            manual_statuses={},
            automated_statuses={},
            coverage_status=CoverageStatus.NOT_COVERED,
            notes=notes,
        )

    overalls = [item.overall_status for item in linked_cases]
    passed = sum(1 for status in overalls if status == ResultStatus.PASSED)
    failed = sum(1 for status in overalls if status == ResultStatus.FAILED)
    blocked = sum(1 for status in overalls if status == ResultStatus.BLOCKED)
    not_run = sum(1 for status in overalls if status == ResultStatus.NOT_RUN)

    if failed > 0:
        # Failed evidence means the AC is not successfully covered.
        coverage = (
            CoverageStatus.PARTIALLY_COVERED
            if passed > 0
            else CoverageStatus.NOT_COVERED
        )
        notes.append("At least one linked approved test has failed.")
    elif blocked > 0 and not_run == 0 and passed + blocked == len(overalls):
        coverage = CoverageStatus.BLOCKED
        notes.append("Required linked testing is blocked; no confirmed failure.")
    elif blocked > 0 and passed > 0:
        coverage = CoverageStatus.PARTIALLY_COVERED
        notes.append("Some linked tests passed; others are blocked or incomplete.")
    elif passed == len(overalls):
        coverage = CoverageStatus.COVERED
        notes.append("All linked approved tests have passing required evidence.")
    elif passed == 0:
        coverage = CoverageStatus.NOT_COVERED
        notes.append("No linked approved tests have passing required evidence.")
    else:
        coverage = CoverageStatus.PARTIALLY_COVERED
        notes.append("Some linked approved tests passed; others remain not_run.")

    # Mapping alone never marks covered — only recorded passing evidence does.
    if coverage == CoverageStatus.COVERED:
        for item in linked_cases:
            required_status = (
                item.automated_status if item.is_automated else item.manual_status
            )
            if required_status != ResultStatus.PASSED:
                coverage = CoverageStatus.NOT_COVERED
                notes.append(
                    "Coverage withdrawn: mapped automation without passing "
                    "execution evidence is not sufficient."
                )
                break

    return CriterionAssessment(
        criterion_id=criterion.criterion_id,
        original_text=criterion.original_text,
        linked_test_case_ids=linked_ids,
        approved_linked_count=len(linked_cases),
        manual_statuses=manual_statuses,
        automated_statuses=automated_statuses,
        coverage_status=coverage,
        notes=notes,
    )


def build_summary_counts(
    cases: Sequence[CaseAssessment],
    criteria: Sequence[CriterionAssessment],
) -> Dict[str, int]:
    counts = {
        "total_approved_test_cases": len(cases),
        "passed": 0,
        "failed": 0,
        "blocked": 0,
        "not_run": 0,
        "automated_test_count": 0,
        "manual_test_count": 0,
        "tests_requiring_clarification": 0,
        "tests_without_automation_mappings": 0,
        "manual_passed": 0,
        "manual_failed": 0,
        "manual_blocked": 0,
        "manual_not_run": 0,
        "automated_passed": 0,
        "automated_failed": 0,
        "automated_blocked": 0,
        "automated_not_run": 0,
        "acceptance_criteria_total": len(criteria),
        "acceptance_criteria_covered": 0,
        "acceptance_criteria_partially_covered": 0,
        "acceptance_criteria_not_covered": 0,
        "acceptance_criteria_blocked": 0,
    }

    for case in cases:
        if case.is_automated:
            counts["automated_test_count"] += 1
        else:
            counts["manual_test_count"] += 1
            counts["tests_without_automation_mappings"] += 1
        if case.needs_clarification:
            counts["tests_requiring_clarification"] += 1

        if case.overall_status == ResultStatus.PASSED:
            counts["passed"] += 1
        elif case.overall_status == ResultStatus.FAILED:
            counts["failed"] += 1
        elif case.overall_status == ResultStatus.BLOCKED:
            counts["blocked"] += 1
        else:
            counts["not_run"] += 1

        _bump_channel(counts, "manual", case.manual_status)
        _bump_channel(counts, "automated", case.automated_status)

    for criterion in criteria:
        key = f"acceptance_criteria_{criterion.coverage_status.value}"
        if key in counts:
            counts[key] += 1

    return counts


def _bump_channel(counts: Dict[str, int], channel: str, status: ResultStatus) -> None:
    counts[f"{channel}_{status.value}"] = counts.get(f"{channel}_{status.value}", 0) + 1


def decide_final_status(
    cases: Sequence[CaseAssessment],
    criteria: Sequence[CriterionAssessment],
) -> Tuple[FinalStatus, List[str]]:
    """Apply priority: FAIL > BLOCKED > INCOMPLETE > PASS."""
    reasons: List[str] = []

    if not cases:
        reasons.append("No approved test cases exist for this story — cannot PASS.")
        return FinalStatus.INCOMPLETE, reasons

    if any(case.overall_status == ResultStatus.FAILED for case in cases):
        failed_ids = [
            case.test_case_id
            for case in cases
            if case.overall_status == ResultStatus.FAILED
        ]
        reasons.append(
            "FAIL: at least one relevant confirmed manual or automated test failed: "
            + ", ".join(failed_ids)
        )
        return FinalStatus.FAIL, reasons

    if any(case.overall_status == ResultStatus.BLOCKED for case in cases):
        blocked_ids = [
            case.test_case_id
            for case in cases
            if case.overall_status == ResultStatus.BLOCKED
        ]
        reasons.append(
            "BLOCKED: required testing is blocked with no confirmed failure: "
            + ", ".join(blocked_ids)
        )
        return FinalStatus.BLOCKED, reasons

    if any(
        criterion.coverage_status == CoverageStatus.BLOCKED for criterion in criteria
    ):
        blocked_ac = [
            criterion.criterion_id
            for criterion in criteria
            if criterion.coverage_status == CoverageStatus.BLOCKED
        ]
        reasons.append(
            "BLOCKED: acceptance criteria lack executable evidence due to blocks: "
            + ", ".join(blocked_ac)
        )
        return FinalStatus.BLOCKED, reasons

    incomplete_cases = [
        case.test_case_id
        for case in cases
        if case.overall_status == ResultStatus.NOT_RUN
    ]
    incomplete_ac = [
        criterion.criterion_id
        for criterion in criteria
        if criterion.coverage_status
        in {CoverageStatus.NOT_COVERED, CoverageStatus.PARTIALLY_COVERED}
    ]

    if incomplete_cases or incomplete_ac or not criteria:
        if incomplete_cases:
            reasons.append(
                "INCOMPLETE: required approved tests remain not_run or missing "
                "required-channel evidence: " + ", ".join(incomplete_cases)
            )
        if incomplete_ac:
            reasons.append(
                "INCOMPLETE: acceptance criteria lack sufficient passing evidence: "
                + ", ".join(incomplete_ac)
            )
        if not criteria:
            reasons.append(
                "INCOMPLETE: no acceptance criteria were available to assess coverage."
            )
        return FinalStatus.INCOMPLETE, reasons

    if any(case.needs_clarification for case in cases):
        clarified = [
            case.test_case_id for case in cases if case.needs_clarification
        ]
        reasons.append(
            "INCOMPLETE: approved tests still require clarification: "
            + ", ".join(clarified)
        )
        return FinalStatus.INCOMPLETE, reasons

    # All cases passed and all criteria covered.
    if not all(case.overall_status == ResultStatus.PASSED for case in cases):
        reasons.append("INCOMPLETE: not all required approved tests have passing evidence.")
        return FinalStatus.INCOMPLETE, reasons

    if not all(
        criterion.coverage_status == CoverageStatus.COVERED for criterion in criteria
    ):
        reasons.append(
            "INCOMPLETE: not all acceptance criteria have supporting passing evidence."
        )
        return FinalStatus.INCOMPLETE, reasons

    reasons.append(
        "PASS: all required approved tests have final passing results and all "
        "acceptance criteria have supporting passing evidence."
    )
    return FinalStatus.PASS, reasons


def build_narrative(
    final_status: FinalStatus,
    summary_counts: Dict[str, int],
    decision_reasons: Sequence[str],
) -> str:
    """Deterministic summary text. Does not invent evidence or override status."""
    lines = [
        f"Final QA assessment status: {final_status.value.upper()}.",
        (
            f"Approved cases: {summary_counts.get('total_approved_test_cases', 0)} "
            f"(passed={summary_counts.get('passed', 0)}, "
            f"failed={summary_counts.get('failed', 0)}, "
            f"blocked={summary_counts.get('blocked', 0)}, "
            f"not_run={summary_counts.get('not_run', 0)})."
        ),
        (
            f"Channels kept separate — manual "
            f"(passed={summary_counts.get('manual_passed', 0)}, "
            f"failed={summary_counts.get('manual_failed', 0)}, "
            f"blocked={summary_counts.get('manual_blocked', 0)}, "
            f"not_run={summary_counts.get('manual_not_run', 0)}); "
            f"automated "
            f"(passed={summary_counts.get('automated_passed', 0)}, "
            f"failed={summary_counts.get('automated_failed', 0)}, "
            f"blocked={summary_counts.get('automated_blocked', 0)}, "
            f"not_run={summary_counts.get('automated_not_run', 0)})."
        ),
        (
            f"Acceptance criteria: "
            f"covered={summary_counts.get('acceptance_criteria_covered', 0)}, "
            f"partial={summary_counts.get('acceptance_criteria_partially_covered', 0)}, "
            f"not_covered={summary_counts.get('acceptance_criteria_not_covered', 0)}, "
            f"blocked={summary_counts.get('acceptance_criteria_blocked', 0)}."
        ),
    ]
    lines.extend(decision_reasons)
    lines.append(
        f"Decision rule version: {ASSESSMENT_RULE_VERSION}. "
        "Status is derived only from recorded evidence."
    )
    return " ".join(lines)


def run_assessment(
    *,
    approved_cases: Sequence[ApprovedCaseInput],
    criteria: Sequence[CriterionInput],
    results_by_case: Dict[str, Sequence[RecordedResult]],
) -> AssessmentDecision:
    """Full deterministic assessment for one story snapshot."""
    case_assessments = [
        assess_case(case, results_by_case.get(case.test_case_id, []))
        for case in approved_cases
    ]
    cases_by_id = {item.test_case_id: item for item in case_assessments}

    criterion_assessments: List[CriterionAssessment] = []
    for criterion in criteria:
        linked = [
            cases_by_id[case.test_case_id]
            for case in approved_cases
            if case.acceptance_criterion_id == criterion.criterion_id
            and case.test_case_id in cases_by_id
        ]
        criterion_assessments.append(assess_criterion(criterion, linked))

    summary = build_summary_counts(case_assessments, criterion_assessments)
    final_status, reasons = decide_final_status(case_assessments, criterion_assessments)
    narrative = build_narrative(final_status, summary, reasons)
    return AssessmentDecision(
        final_status=final_status,
        case_assessments=case_assessments,
        criterion_assessments=criterion_assessments,
        summary_counts=summary,
        decision_reasons=list(reasons),
        narrative_summary=narrative,
    )
