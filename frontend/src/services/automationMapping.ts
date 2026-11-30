import type { ApiError } from '../types'
import type {
  AutomationMapping,
  AutomationMappingHealth,
  CreateAutomationMappingRequest,
  DiscoverMappingsResponse,
  StoryAutomationMapping,
  UpdateAutomationMappingRequest,
} from '../types/automationMapping'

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

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, init)
  } catch {
    throw new ApiRequestError('Unable to reach the automation mapping service.', 0)
  }

  if (!response.ok) {
    let body: unknown = null
    try {
      body = await response.json()
    } catch {
      body = null
    }
    throw new ApiRequestError(messageFromBody(body, response.status), response.status)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return response.json() as Promise<T>
}

export function fetchMappingHealth(): Promise<AutomationMappingHealth> {
  return requestJson<AutomationMappingHealth>('/api/automation-mapping/health')
}

export function discoverMappings(storyId: string): Promise<DiscoverMappingsResponse> {
  return requestJson<DiscoverMappingsResponse>('/api/automation-mapping/discover', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ story_id: storyId }),
  })
}

export function fetchStoryMappings(storyId: string): Promise<StoryAutomationMapping> {
  return requestJson<StoryAutomationMapping>(
    `/api/automation-mapping/stories/${encodeURIComponent(storyId)}`,
  )
}

export function createAutomationMapping(
  payload: CreateAutomationMappingRequest,
): Promise<AutomationMapping> {
  return requestJson<AutomationMapping>('/api/automation-mapping', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateAutomationMapping(
  mappingId: string,
  payload: UpdateAutomationMappingRequest,
): Promise<AutomationMapping> {
  return requestJson<AutomationMapping>(
    `/api/automation-mapping/${encodeURIComponent(mappingId)}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )
}

export function deleteAutomationMapping(mappingId: string): Promise<void> {
  return requestJson<void>(`/api/automation-mapping/${encodeURIComponent(mappingId)}`, {
    method: 'DELETE',
  })
}
