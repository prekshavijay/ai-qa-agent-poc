import type { ApiError } from '../types'
import type { ApplyRefinementResponse, Refinement, StoryText } from '../types/refinement'
import type { StoredAnalysis, StoryDetail, StoryList } from '../types/stories'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export class StoryApiError extends Error {
  status: number
  code: string | null

  constructor(message: string, status: number, code: string | null) {
    super(message)
    this.name = 'StoryApiError'
    this.status = status
    this.code = code
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, init)
  } catch {
    throw new StoryApiError('Unable to reach the story service.', 0, null)
  }

  if (!response.ok) {
    let body: ApiError | null = null
    try {
      body = (await response.json()) as ApiError
    } catch {
      body = null
    }
    throw new StoryApiError(
      body?.error?.message ?? `Request failed (${response.status})`,
      response.status,
      body?.error?.code ?? null,
    )
  }

  if (response.status === 204) {
    return undefined as T
  }
  return response.json() as Promise<T>
}

const storyPath = (storyId: string) => `/api/stories/${encodeURIComponent(storyId)}`

export function fetchStories(): Promise<StoryList> {
  return request<StoryList>('/api/stories')
}

export function fetchStory(storyId: string): Promise<StoryDetail> {
  return request<StoryDetail>(storyPath(storyId))
}

export function fetchStoryAnalysis(
  storyId: string,
  versionNumber: number,
): Promise<StoredAnalysis> {
  return request<StoredAnalysis>(`${storyPath(storyId)}/analyses/${versionNumber}`)
}

export function deleteStory(storyId: string): Promise<void> {
  return request<void>(storyPath(storyId), { method: 'DELETE' })
}

const refinementPath = (storyId: string, refinementId: string) =>
  `${storyPath(storyId)}/refinements/${encodeURIComponent(refinementId)}`

export function createRefinement(storyId: string): Promise<Refinement> {
  return request<Refinement>(`${storyPath(storyId)}/refinements`, { method: 'POST' })
}

export function applyRefinement(
  storyId: string,
  refinementId: string,
  story: StoryText,
): Promise<ApplyRefinementResponse> {
  return request<ApplyRefinementResponse>(`${refinementPath(storyId, refinementId)}/apply`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(story),
  })
}

export function discardRefinement(storyId: string, refinementId: string): Promise<Refinement> {
  return request<Refinement>(`${refinementPath(storyId, refinementId)}/discard`, { method: 'POST' })
}
