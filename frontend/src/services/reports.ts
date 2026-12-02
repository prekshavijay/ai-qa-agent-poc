import type { ApiError } from '../types'
import type { ReportSummary, RunReport, StoryReport } from '../types/reports'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

async function request<T>(path: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`)
  } catch {
    throw new Error('Unable to reach the backend.')
  }
  if (!response.ok) {
    let body: ApiError | null = null
    try {
      body = (await response.json()) as ApiError
    } catch {
      body = null
    }
    throw new Error(body?.error?.message ?? `Request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

const enc = encodeURIComponent

export const fetchReportSummary = () => request<ReportSummary>('/api/reports/summary')
export const fetchStoryReport = (storyId: string) => request<StoryReport>(`/api/reports/stories/${enc(storyId)}`)
export const fetchRunReport = (runId: string) => request<RunReport>(`/api/reports/runs/${enc(runId)}`)
export const storyMarkdownUrl = (storyId: string) => `${API_BASE}/api/reports/stories/${enc(storyId)}/markdown`
export const runMarkdownUrl = (runId: string) => `${API_BASE}/api/reports/runs/${enc(runId)}/markdown`
