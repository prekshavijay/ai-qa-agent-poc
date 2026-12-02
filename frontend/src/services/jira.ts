import type { ApiError } from '../types'
import type { JiraImportResult, JiraIssuePreview, JiraStatus } from '../types/jira'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, init)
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
    const jiraErrors = body?.error?.details?.jira_errors
    const extra = Array.isArray(jiraErrors) && jiraErrors.length ? ` ${jiraErrors.join(' ')}` : ''
    throw new Error(`${body?.error?.message ?? `Request failed (${response.status})`}${extra}`)
  }
  return response.json() as Promise<T>
}

export function fetchJiraStatus(): Promise<JiraStatus> {
  return request<JiraStatus>('/api/jira/status')
}

export function searchJira(jql: string, limit = 25): Promise<{ jql: string; issues: JiraIssuePreview[] }> {
  const params = new URLSearchParams({ jql, limit: String(limit) })
  return request(`/api/jira/issues?${params.toString()}`)
}

export function importJiraIssues(issueKeys: string[]): Promise<{ results: JiraImportResult[] }> {
  return request('/api/jira/import', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ issue_keys: issueKeys }),
  })
}
