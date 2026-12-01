export type ResultStatus = 'not_run' | 'passed' | 'failed' | 'blocked'
export type RequirementCoverage = 'none' | 'drafted' | 'approved' | 'passed' | 'failing'

export type RunSummary = {
  run_id: string
  status: string
  trigger_source: string
  created_at: string
  completed_at: string | null
  total: number
  passed: number
  failed: number
  blocked: number
  not_run: number
  pass_rate: number | null
}

export type TraceTestCase = {
  test_case_id: string
  title: string
  review_status: string
  current_version: number
  source_analysis_version: number | null
  outdated: boolean
  automated: boolean
  latest_result: { run_id: string; status: ResultStatus; executed_at: string | null; automated: boolean } | null
}

export type TraceRequirement = {
  requirement_id: string
  kind: string
  description: string
  priority: string | null
  testability_status: string | null
  in_latest_analysis: boolean
  test_cases: TraceTestCase[]
  coverage: RequirementCoverage
}

export type Coverage = {
  requirements: number
  with_test_cases: number
  with_approved_cases: number
  executed: number
  passed: number
  failing: number
  test_cases: number
  by_review_status: Record<string, number>
  approved_cases: number
  automated_cases: number
  outdated_cases: number
}

export type Gap = { severity: 'high' | 'medium' | 'low'; kind: string; message: string; ref: string | null }

export type StoryReport = {
  story_id: string
  stored: boolean
  title: string | null
  source: string | null
  external_url: string | null
  latest_analysis_version: number
  analysis_status: string | null
  open_questions: string[]
  generated_at: string
  coverage: Coverage
  requirements: TraceRequirement[]
  gaps: Gap[]
  runs: RunSummary[]
}

export type RunResultRow = {
  test_case_id: string
  title: string
  requirement_id: string
  approved_version: number
  status: ResultStatus
  automated: boolean
  actual_result: string | null
  error_details: string | null
  duration_seconds: number | null
  evidence_files: number
}

export type RunReport = {
  story_id: string
  story_title: string | null
  generated_at: string
  run: RunSummary
  results: RunResultRow[]
  requirements_failing: string[]
}

export type StorySummaryRow = {
  story_id: string
  title: string | null
  source: string | null
  requirements: number
  requirement_coverage: number
  test_cases: number
  approved_cases: number
  automated_cases: number
  latest_run: RunSummary | null
  high_gaps: number
}

export type ReportSummary = {
  generated_at: string
  stories: number
  requirements: number
  requirements_covered: number
  test_cases: number
  approved_cases: number
  automated_cases: number
  runs: number
  results_passed: number
  results_failed: number
  results_blocked: number
  rows: StorySummaryRow[]
}
