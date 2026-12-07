import type { RequirementAnalysisResponse } from '../types/requirements'

const ANALYSIS_STORAGE_KEY = 'qa_agent_requirement_analysis'
const VIEW_EXISTING_KEY = 'qa_agent_view_existing_test_cases'
const QA_REVIEW_STORY_KEY = 'qa_agent_qa_review_story_id'

export type AnalysisHandoffOptions = {
  viewExisting?: boolean
}

export function readStoredAnalysis(): RequirementAnalysisResponse | null {
  try {
    const raw = sessionStorage.getItem(ANALYSIS_STORAGE_KEY)
    if (!raw) {
      return null
    }
    return JSON.parse(raw) as RequirementAnalysisResponse
  } catch {
    return null
  }
}

export function storeAnalysis(
  analysis: RequirementAnalysisResponse,
  options?: AnalysisHandoffOptions,
) {
  sessionStorage.setItem(ANALYSIS_STORAGE_KEY, JSON.stringify(analysis))
  if (options?.viewExisting) {
    sessionStorage.setItem(VIEW_EXISTING_KEY, '1')
  } else {
    sessionStorage.removeItem(VIEW_EXISTING_KEY)
  }
}

export function clearStoredAnalysis() {
  sessionStorage.removeItem(ANALYSIS_STORAGE_KEY)
}

export function consumeViewExistingFlag(): boolean {
  const flagged = sessionStorage.getItem(VIEW_EXISTING_KEY) === '1'
  sessionStorage.removeItem(VIEW_EXISTING_KEY)
  return flagged
}

export function storeQaReviewStoryId(storyId: string) {
  sessionStorage.setItem(QA_REVIEW_STORY_KEY, storyId)
}

export function consumeQaReviewStoryId(): string | null {
  const storyId = sessionStorage.getItem(QA_REVIEW_STORY_KEY)
  sessionStorage.removeItem(QA_REVIEW_STORY_KEY)
  return storyId?.trim() || null
}
