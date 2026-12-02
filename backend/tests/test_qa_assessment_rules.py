"""Unit tests for deterministic QA assessment decision rules."""

from __future__ import annotations

from app.services.qa_assessment_rules import (
    ASSESSMENT_RULE_VERSION,
    ApprovedCaseInput,
    CriterionInput,
    FinalStatus,
    CoverageStatus,
    RecordedResult,
    ResultStatus,
    assess_case,
    decide_final_status,
    is_automated_evidence,
    run_assessment,
)


def _case(
    test_case_id: str = "TC-001",
    *,
    ac: str = "AC-001",
    automated: bool = False,
    mapping_status: str = "unmapped",
    needs_clarification: bool = False,
    version_id: int = 1,
) -> ApprovedCaseInput:
    return ApprovedCaseInput(
        test_case_id=test_case_id,
        acceptance_criterion_id=ac,
        approved_version_id=version_id,
        approved_version_number=1,
        needs_clarification=needs_clarification,
        mapping_status=mapping_status,
        is_automated=automated,
    )


def _result(
    status: str,
    *,
    automated: bool = False,
    run_id: str = "RUN-1",
    test_case_id: str = "TC-001",
    version_id: int = 1,
) -> RecordedResult:
    evidence = (
        {"source": "automated_execution", "framework": "playwright", "exit_code": 0}
        if automated
        else {"source": "manual"}
    )
    return RecordedResult(
        run_id=run_id,
        test_case_id=test_case_id,
        approved_version_id=version_id,
        approved_version_number=1,
        status=status,
        evidence=evidence,
        completed_at=None,
        updated_at=None,
        artifact_names=["stdout.log"] if automated else [],
    )


def test_rule_version_constant() -> None:
    assert ASSESSMENT_RULE_VERSION == "qa-assessment-rules-v1"


def test_is_automated_evidence_classification() -> None:
    assert is_automated_evidence({"source": "automated_execution"})
    assert is_automated_evidence({"framework": "pytest", "exit_code": 1})
    assert not is_automated_evidence({"source": "manual"})
    assert not is_automated_evidence({})


def test_pass_when_all_required_evidence_present() -> None:
    cases = [
        _case("TC-001", automated=False),
        _case("TC-002", ac="AC-002", automated=True, mapping_status="mapped"),
    ]
    criteria = [
        CriterionInput("AC-001", "Users can reset passwords."),
        CriterionInput("AC-002", "Reset links expire."),
    ]
    results = {
        "TC-001": [_result("passed", test_case_id="TC-001")],
        "TC-002": [
            _result("passed", automated=True, test_case_id="TC-002", version_id=1)
        ],
    }
    decision = run_assessment(
        approved_cases=cases, criteria=criteria, results_by_case=results
    )
    assert decision.final_status == FinalStatus.PASS
    assert decision.summary_counts["passed"] == 2
    assert all(
        item.coverage_status == CoverageStatus.COVERED
        for item in decision.criterion_assessments
    )


def test_fail_when_any_confirmed_test_fails() -> None:
    cases = [_case("TC-001"), _case("TC-002", ac="AC-001")]
    criteria = [CriterionInput("AC-001", "Reset works.")]
    results = {
        "TC-001": [_result("passed", test_case_id="TC-001")],
        "TC-002": [_result("failed", test_case_id="TC-002")],
    }
    decision = run_assessment(
        approved_cases=cases, criteria=criteria, results_by_case=results
    )
    assert decision.final_status == FinalStatus.FAIL


def test_blocked_when_required_testing_blocked_without_failure() -> None:
    cases = [_case("TC-001")]
    criteria = [CriterionInput("AC-001", "Reset works.")]
    results = {"TC-001": [_result("blocked", test_case_id="TC-001")]}
    decision = run_assessment(
        approved_cases=cases, criteria=criteria, results_by_case=results
    )
    assert decision.final_status == FinalStatus.BLOCKED


def test_incomplete_when_required_tests_not_run() -> None:
    cases = [_case("TC-001")]
    criteria = [CriterionInput("AC-001", "Reset works.")]
    decision = run_assessment(
        approved_cases=cases, criteria=criteria, results_by_case={}
    )
    assert decision.final_status == FinalStatus.INCOMPLETE
    assert decision.summary_counts["not_run"] == 1


def test_fail_takes_precedence_over_blocked() -> None:
    cases = [_case("TC-001"), _case("TC-002")]
    case_assessments = [
        assess_case(cases[0], [_result("failed", test_case_id="TC-001")]),
        assess_case(cases[1], [_result("blocked", test_case_id="TC-002")]),
    ]
    status, reasons = decide_final_status(case_assessments, [])
    assert status == FinalStatus.FAIL
    assert any("FAIL" in reason for reason in reasons)


def test_blocked_takes_precedence_over_incomplete() -> None:
    cases = [_case("TC-001"), _case("TC-002")]
    case_assessments = [
        assess_case(cases[0], [_result("blocked", test_case_id="TC-001")]),
        assess_case(cases[1], []),
    ]
    status, _reasons = decide_final_status(case_assessments, [])
    assert status == FinalStatus.BLOCKED


def test_no_approved_cases_cannot_pass() -> None:
    decision = run_assessment(approved_cases=[], criteria=[], results_by_case={})
    assert decision.final_status != FinalStatus.PASS
    assert decision.final_status == FinalStatus.INCOMPLETE


def test_missing_acceptance_criteria_evidence_is_incomplete() -> None:
    cases = [_case("TC-001", ac="AC-001")]
    criteria = [
        CriterionInput("AC-001", "Linked."),
        CriterionInput("AC-002", "No linked cases."),
    ]
    results = {"TC-001": [_result("passed", test_case_id="TC-001")]}
    decision = run_assessment(
        approved_cases=cases, criteria=criteria, results_by_case=results
    )
    assert decision.final_status == FinalStatus.INCOMPLETE
    uncovered = [
        item
        for item in decision.criterion_assessments
        if item.criterion_id == "AC-002"
    ][0]
    assert uncovered.coverage_status == CoverageStatus.NOT_COVERED


def test_manual_pass_and_automated_fail_not_combined_into_pass() -> None:
    case = _case("TC-001", automated=True, mapping_status="mapped")
    results = [
        _result("passed", automated=False, test_case_id="TC-001"),
        _result("failed", automated=True, test_case_id="TC-001"),
    ]
    assessed = assess_case(case, results)
    assert assessed.manual_status == ResultStatus.PASSED
    assert assessed.automated_status == ResultStatus.FAILED
    assert assessed.overall_status == ResultStatus.FAILED


def test_mapped_case_manual_pass_alone_is_not_run() -> None:
    case = _case("TC-001", automated=True, mapping_status="mapped")
    assessed = assess_case(case, [_result("passed", automated=False)])
    assert assessed.overall_status == ResultStatus.NOT_RUN
    assert assessed.manual_status == ResultStatus.PASSED
    assert assessed.automated_status == ResultStatus.NOT_RUN


def test_mapping_without_execution_does_not_cover_ac() -> None:
    cases = [_case("TC-001", automated=True, mapping_status="mapped")]
    criteria = [CriterionInput("AC-001", "Reset works.")]
    decision = run_assessment(
        approved_cases=cases, criteria=criteria, results_by_case={}
    )
    assert decision.criterion_assessments[0].coverage_status == CoverageStatus.NOT_COVERED
    assert decision.final_status == FinalStatus.INCOMPLETE
