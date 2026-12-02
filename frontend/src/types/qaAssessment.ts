export type FinalAssessmentStatus = 'pass' | 'fail' | 'blocked' | 'incomplete'

export type CoverageStatus =
  | 'covered'
  | 'partially_covered'
  | 'not_covered'
  | 'blocked'

export type EvidenceChannel = 'manual' | 'automated' | 'none'

export type AssessmentSummaryCounts = {
  total_approved_test_cases: number
  passed: number
  failed: number
  blocked: number
  not_run: number
  automated_test_count: number
  manual_test_count: number
  tests_requiring_clarification: number
  tests_without_automation_mappings: number
  manual_passed: number
  manual_failed: number
  manual_blocked: number
  manual_not_run: number
  automated_passed: number
  automated_failed: number
  automated_blocked: number
  automated_not_run: number
  acceptance_criteria_total: number
  acceptance_criteria_covered: number
  acceptance_criteria_partially_covered: number
  acceptance_criteria_not_covered: number
  acceptance_criteria_blocked: number
}

export type CriterionAssessment = {
  criterion_id: string
  original_text: string
  linked_test_case_ids: string[]
  approved_linked_count: number
  manual_statuses: Record<string, string>
  automated_statuses: Record<string, string>
  coverage_status: CoverageStatus
  notes: string[]
}

export type EvidenceReference = {
  test_case_id: string
  approved_version_id: number
  approved_version_number: number
  channel: EvidenceChannel
  run_id: string | null
  result_status: string
  mapping_status: string
  evidence_metadata: Record<string, unknown>
  artifact_names: string[]
}

export type AssessmentReportSummary = {
  assessment_id: string
  story_id: string
  final_status: FinalAssessmentStatus
  rule_version: string
  assessed_at: string
  story_summary: string | null
  analysis_status: string | null
  summary_counts: AssessmentSummaryCounts
  input_execution_run_ids: string[]
  decision_reasons: string[]
  narrative_summary: string
  created_at: string
}

export type AssessmentReportDetail = AssessmentReportSummary & {
  criterion_assessments: CriterionAssessment[]
  evidence_references: EvidenceReference[]
}

export type AssessmentReportList = {
  story_id: string
  total: number
  reports: AssessmentReportSummary[]
}

export type QaAssessmentHealth = {
  status: 'ok'
  module: 'qa_assessment'
  rule_version: string
  note: string
}

export type GenerateAssessmentRequest = {
  analysis?: unknown
  execution_run_ids?: string[]
}
