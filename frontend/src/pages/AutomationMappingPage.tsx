import { useCallback, useEffect, useState } from 'react'
import {
  AutomationClassificationBadge,
  MappingStatusBadge,
} from '../components/automationMapping/MappingStatusBadge'
import { SectionCard } from '../components/ui/SectionCard'
import {
  ApiRequestError,
  createAutomationMapping,
  deleteAutomationMapping,
  discoverMappings,
  fetchMappingHealth,
  fetchStoryMappings,
  updateAutomationMapping,
} from '../services/automationMapping'
import type {
  AutomationMappingHealth,
  DiscoverMappingsResponse,
  MappingSuggestion,
  StoryAutomationMapping,
} from '../types/automationMapping'

function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError || err instanceof Error) {
    return err.message
  }
  return fallback
}

export function AutomationMappingPage() {
  const [storyId, setStoryId] = useState('')
  const [loadedStoryId, setLoadedStoryId] = useState('')
  const [health, setHealth] = useState<AutomationMappingHealth | null>(null)
  const [summary, setSummary] = useState<StoryAutomationMapping | null>(null)
  const [discovery, setDiscovery] = useState<DiscoverMappingsResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchMappingHealth()
      .then((data) => {
        if (!cancelled) {
          setHealth(data)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHealth(null)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const refreshStory = useCallback(async (id: string) => {
    const trimmed = id.trim()
    if (!trimmed) {
      setError('Enter a story ID to load approved test cases and mappings.')
      return
    }
    setLoading(true)
    setError(null)
    setSuccess(null)
    try {
      const [story, discovered] = await Promise.all([
        fetchStoryMappings(trimmed),
        discoverMappings(trimmed),
      ])
      setSummary(story)
      setDiscovery(discovered)
      setLoadedStoryId(trimmed)
      if (story.approved_count === 0) {
        setError(
          'No approved test cases for this story. Approve cases in QA Review before mapping.',
        )
      }
    } catch (err) {
      setSummary(null)
      setDiscovery(null)
      setLoadedStoryId('')
      setError(errorMessage(err, 'Unable to load automation mappings.'))
    } finally {
      setLoading(false)
    }
  }, [])

  async function handleConfirm(suggestion: MappingSuggestion) {
    if (!loadedStoryId) {
      return
    }
    const key = `${suggestion.test_case_id}:${suggestion.script_path}:${suggestion.test_identifier}`
    setBusyKey(key)
    setError(null)
    setSuccess(null)
    try {
      const created = await createAutomationMapping({
        story_id: loadedStoryId,
        test_case_id: suggestion.test_case_id,
        framework: suggestion.framework,
        script_path: suggestion.script_path,
        test_identifier: suggestion.test_identifier,
        mapping_status: 'mapped',
        automation_type: suggestion.automation_type,
      })
      setSuccess(
        `Confirmed mapping ${created.mapping_id} for ${created.test_case_id}. No script was executed.`,
      )
      await refreshStory(loadedStoryId)
    } catch (err) {
      setError(errorMessage(err, 'Unable to confirm this mapping.'))
    } finally {
      setBusyKey(null)
    }
  }

  async function handleSaveNeedsReview(suggestion: MappingSuggestion) {
    if (!loadedStoryId) {
      return
    }
    const key = `review:${suggestion.test_case_id}:${suggestion.script_path}:${suggestion.test_identifier}`
    setBusyKey(key)
    setError(null)
    setSuccess(null)
    try {
      const created = await createAutomationMapping({
        story_id: loadedStoryId,
        test_case_id: suggestion.test_case_id,
        framework: suggestion.framework,
        script_path: suggestion.script_path,
        test_identifier: suggestion.test_identifier,
        mapping_status: 'needs_review',
        automation_type: suggestion.automation_type,
      })
      setSuccess(
        `Saved ${created.mapping_id} as needs review. It is not ready for automated execution.`,
      )
      await refreshStory(loadedStoryId)
    } catch (err) {
      setError(errorMessage(err, 'Unable to save this suggestion.'))
    } finally {
      setBusyKey(null)
    }
  }

  async function handleDisable(mappingId: string) {
    setBusyKey(mappingId)
    setError(null)
    setSuccess(null)
    try {
      await updateAutomationMapping(mappingId, { mapping_status: 'disabled' })
      setSuccess(`Disabled ${mappingId}.`)
      await refreshStory(loadedStoryId)
    } catch (err) {
      setError(errorMessage(err, 'Unable to disable this mapping.'))
    } finally {
      setBusyKey(null)
    }
  }

  async function handleEnable(mappingId: string) {
    setBusyKey(`enable:${mappingId}`)
    setError(null)
    setSuccess(null)
    try {
      await updateAutomationMapping(mappingId, { mapping_status: 'mapped' })
      setSuccess(`Enabled ${mappingId} as mapped.`)
      await refreshStory(loadedStoryId)
    } catch (err) {
      setError(errorMessage(err, 'Unable to enable this mapping.'))
    } finally {
      setBusyKey(null)
    }
  }

  async function handleDelete(mappingId: string) {
    const confirmed = window.confirm(`Delete mapping ${mappingId}?`)
    if (!confirmed) {
      return
    }
    setBusyKey(`delete:${mappingId}`)
    setError(null)
    setSuccess(null)
    try {
      await deleteAutomationMapping(mappingId)
      setSuccess(`Deleted ${mappingId}.`)
      await refreshStory(loadedStoryId)
    } catch (err) {
      setError(errorMessage(err, 'Unable to delete this mapping.'))
    } finally {
      setBusyKey(null)
    }
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Automation Mapping
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          Link QA-approved test cases to existing Playwright and pytest scripts.
          Discovery only suggests matches from explicit test case IDs or tags.
        </p>
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Scripts are not executed here. Confirming a mapping does not run the
          test, generate a script, or mark the case passed.
        </p>
        <p className="mt-3 text-sm text-slate-500">
          {health?.note ?? 'Checking automation mapping health…'}
        </p>
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[14rem] flex-1 text-sm">
            <span className="mb-1 block text-slate-600">Story ID</span>
            <input
              value={storyId}
              onChange={(event) => setStoryId(event.target.value)}
              placeholder="e.g. STORY-101"
              className="w-full rounded-md border border-slate-300 px-3 py-2 font-mono text-sm"
            />
          </label>
          <button
            type="button"
            disabled={loading}
            onClick={() => void refreshStory(storyId)}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:bg-slate-400"
          >
            {loading ? 'Loading…' : 'Load story and discover'}
          </button>
        </div>
      </section>

      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </p>
      ) : null}
      {success ? (
        <p
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          {success}
        </p>
      ) : null}

      {summary ? (
        <SectionCard title="Approved test cases">
          <p className="mb-3 text-sm text-slate-600">
            {summary.approved_count} approved · {summary.automated_count} automated ·{' '}
            {summary.manual_only_count} manual only · {summary.needs_review_count} needs
            review · {summary.disabled_count} disabled
          </p>
          {summary.test_cases.length === 0 ? (
            <p className="text-sm text-slate-500">No approved test cases for this story.</p>
          ) : (
            <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
              {summary.test_cases.map((item) => (
                <li key={item.test_case_id} className="space-y-3 px-3 py-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="font-mono text-sm text-slate-900">{item.test_case_id}</p>
                      <p className="mt-0.5 text-sm text-slate-700">{item.title}</p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        Approved version {item.approved_version_number} · id{' '}
                        {item.approved_version_id}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <AutomationClassificationBadge
                        classification={item.automation_classification}
                      />
                      <MappingStatusBadge status={item.mapping_status} />
                    </div>
                  </div>
                  {item.mappings.length > 0 ? (
                    <ul className="space-y-2">
                      {item.mappings.map((mapping) => (
                        <li
                          key={mapping.mapping_id}
                          className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div>
                              <p className="font-mono text-xs text-slate-700">
                                {mapping.mapping_id}
                              </p>
                              <p className="mt-1 text-slate-800">
                                {mapping.framework} · {mapping.automation_type}
                              </p>
                              <p className="mt-1 font-mono text-xs text-slate-600">
                                {mapping.script_path}
                              </p>
                              <p className="mt-1 text-xs text-slate-600">
                                {mapping.test_identifier}
                              </p>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <MappingStatusBadge status={mapping.mapping_status} />
                              {mapping.mapping_status === 'disabled' ? (
                                <button
                                  type="button"
                                  disabled={busyKey === `enable:${mapping.mapping_id}`}
                                  onClick={() => void handleEnable(mapping.mapping_id)}
                                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 disabled:text-slate-400"
                                >
                                  Enable
                                </button>
                              ) : (
                                <button
                                  type="button"
                                  disabled={busyKey === mapping.mapping_id}
                                  onClick={() => void handleDisable(mapping.mapping_id)}
                                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 disabled:text-slate-400"
                                >
                                  Disable
                                </button>
                              )}
                              <button
                                type="button"
                                disabled={busyKey === `delete:${mapping.mapping_id}`}
                                onClick={() => void handleDelete(mapping.mapping_id)}
                                className="rounded-md border border-rose-200 bg-white px-2.5 py-1 text-xs font-medium text-rose-700 disabled:text-slate-400"
                              >
                                Delete
                              </button>
                            </div>
                          </div>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-slate-500">
                      No confirmed mapping. Classified as manual only until QA confirms a
                      script.
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      ) : null}

      {discovery ? (
        <>
          <SectionCard title="Suggested matches">
            <p className="mb-3 text-sm text-slate-600">{discovery.note}</p>
            {discovery.suggestions.length === 0 ? (
              <p className="text-sm text-slate-500">
                No explicit test case ID or tag matches were found. Cases without a
                confirmed mapping remain manual only.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
                {discovery.suggestions.map((suggestion) => {
                  const confirmKey = `${suggestion.test_case_id}:${suggestion.script_path}:${suggestion.test_identifier}`
                  const reviewKey = `review:${confirmKey}`
                  return (
                    <li
                      key={confirmKey}
                      className="flex flex-wrap items-start justify-between gap-3 px-3 py-3"
                    >
                      <div>
                        <p className="font-mono text-sm text-slate-900">
                          {suggestion.test_case_id}
                        </p>
                        <p className="mt-0.5 text-sm text-slate-700">{suggestion.title}</p>
                        <p className="mt-1 font-mono text-xs text-slate-600">
                          {suggestion.script_path}
                        </p>
                        <p className="mt-1 text-xs text-slate-600">
                          {suggestion.framework} · {suggestion.test_identifier}
                        </p>
                        <p className="mt-1 text-xs text-slate-500">{suggestion.match_reason}</p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <MappingStatusBadge status={suggestion.suggested_status} />
                        <button
                          type="button"
                          disabled={busyKey === confirmKey}
                          onClick={() => void handleConfirm(suggestion)}
                          className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:bg-slate-400"
                        >
                          Confirm mapping
                        </button>
                        <button
                          type="button"
                          disabled={busyKey === reviewKey}
                          onClick={() => void handleSaveNeedsReview(suggestion)}
                          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 disabled:text-slate-400"
                        >
                          Save for review
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </SectionCard>

          <SectionCard title="Discovered scripts">
            <p className="mb-3 text-sm text-slate-600">
              Scanned {discovery.scanned_roots.join(' and ')}. {discovery.discovered_scripts.length}{' '}
              script entries found.
            </p>
            {discovery.discovered_scripts.length === 0 ? (
              <p className="text-sm text-slate-500">No supported automation files found.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[40rem] text-left text-sm">
                  <thead className="text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-2 py-2 font-medium">Framework</th>
                      <th className="px-2 py-2 font-medium">Script</th>
                      <th className="px-2 py-2 font-medium">Test</th>
                      <th className="px-2 py-2 font-medium">Referenced IDs</th>
                    </tr>
                  </thead>
                  <tbody>
                    {discovery.discovered_scripts.map((script) => (
                      <tr
                        key={`${script.script_path}:${script.test_identifier}`}
                        className="border-t border-slate-100 align-top"
                      >
                        <td className="px-2 py-2 text-slate-700">{script.framework}</td>
                        <td className="px-2 py-2 font-mono text-xs text-slate-700">
                          {script.script_path}
                        </td>
                        <td className="px-2 py-2 text-slate-700">{script.test_identifier}</td>
                        <td className="px-2 py-2 font-mono text-xs text-slate-600">
                          {script.referenced_test_case_ids.join(', ') || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SectionCard>
        </>
      ) : null}
    </main>
  )
}
