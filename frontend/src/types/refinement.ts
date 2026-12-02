import type { RequirementAnalysisResponse } from './requirements'

export type ReviewerKind = 'ambiguity' | 'testability' | 'completeness' | 'scope'

export type RefinementFinding = {
  finding_id: string
  reviewer: ReviewerKind
  severity: 'major' | 'minor'
  quote: string
  issue: string
  suggestion: string
}

export type ReviewerRun = {
  reviewer: ReviewerKind
  status: 'completed' | 'not_run'
  finding_count: number
  dropped_ungrounded: number
  error: string | null
}

export type ProposedCriterion = {
  criterion_id: string
  text: string
  finding_ids: string[]
  assumptions: string[]
}

export type StoryText = {
  title: string
  description: string
  acceptance_criteria: string[]
}

export type Refinement = {
  refinement_id: string
  story_id: string
  base_analysis_version: number
  status: 'proposed' | 'applied' | 'discarded'
  provider: string
  provider_note: string
  original: StoryText
  reviewers: ReviewerRun[]
  findings: RefinementFinding[]
  proposal: {
    title: string
    description: string
    acceptance_criteria: ProposedCriterion[]
    open_questions: Array<{ question: string; finding_ids: string[] }>
  }
  applied_analysis_version: number | null
  created_at: string
}

export type ApplyRefinementResponse = {
  refinement: Refinement
  analysis: RequirementAnalysisResponse
}
