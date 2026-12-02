import type { ApiError } from '../types'
import type {
  AssessmentReportDetail,
  AssessmentReportList,
  GenerateAssessmentRequest,
  QaAssessmentHealth,
} from '../types/qaAssessment'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiRequestError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
  }
}

function messageFromBody(body: unknown, status: number): string {
  if (typeof body === 'object' && body !== null && 'error' in body) {
    const error = (body as ApiError).error
    if (error?.message) {
      return error.message
    }
  }
  return `Request failed (${status})`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      Accept: 'application/json',
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
    ...init,
  })
  const text = await response.text()
  let body: unknown = null
  if (text) {
    try {
      body = JSON.parse(text)
    } catch {
      body = text
    }
  }
  if (!response.ok) {
    throw new ApiRequestError(messageFromBody(body, response.status), response.status)
  }
  return body as T
}

export function fetchAssessmentHealth(): Promise<QaAssessmentHealth> {
  return request('/api/qa-assessment/health')
}

export function generateAssessment(
  storyId: string,
  payload: GenerateAssessmentRequest = {},
): Promise<AssessmentReportDetail> {
  return request(`/api/qa-assessment/stories/${encodeURIComponent(storyId)}/generate`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function fetchStoryAssessments(storyId: string): Promise<AssessmentReportList> {
  return request(`/api/qa-assessment/stories/${encodeURIComponent(storyId)}`)
}

export function fetchAssessmentReport(
  assessmentId: string,
): Promise<AssessmentReportDetail> {
  return request(`/api/qa-assessment/reports/${encodeURIComponent(assessmentId)}`)
}

export function artifactDownloadUrl(
  runId: string,
  testCaseId: string,
  artifactName: string,
): string {
  return (
    `${API_BASE}/api/qa-execution/runs/${encodeURIComponent(runId)}` +
    `/results/${encodeURIComponent(testCaseId)}` +
    `/artifacts/${encodeURIComponent(artifactName)}`
  )
}
