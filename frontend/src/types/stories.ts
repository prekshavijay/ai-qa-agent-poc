import type { AnalysisStatus, RequirementAnalysisResponse } from './requirements'

export type StorySummary = {
  story_id: string
  source: string
  external_url: string | null
  project_id: string | null
  title: string
  latest_analysis_version: number
  latest_analysis_status: AnalysisStatus | null
  requirement_count: number
  test_case_count: number
  updated_at: string
}

export type StoryList = {
  stories: StorySummary[]
}

export type StoryAnalysisVersionSummary = {
  version_number: number
  analysis_status: AnalysisStatus
  provider: string
  requirement_count: number
  created_at: string
}

export type StoryDetail = {
  story_id: string
  source: string
  external_url: string | null
  project_id: string | null
  title: string
  description: string
  acceptance_criteria: string[]
  latest_analysis_version: number
  test_case_count: number
  created_at: string
  updated_at: string
  versions: StoryAnalysisVersionSummary[]
  latest_analysis: RequirementAnalysisResponse | null
}

export type StoredAnalysis = {
  story_id: string
  version_number: number
  created_at: string
  title: string
  description: string
  acceptance_criteria: string[]
  analysis: RequirementAnalysisResponse
}
