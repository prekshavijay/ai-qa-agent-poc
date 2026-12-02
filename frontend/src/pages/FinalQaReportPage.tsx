import { useCallback, useEffect, useState } from 'react'
import {
  CoverageStatusBadge,
  FinalStatusBadge,
} from '../components/qaAssessment/AssessmentStatusBadge'
import { SectionCard } from '../components/ui/SectionCard'
import {
  ApiRequestError,
  artifactDownloadUrl,
  fetchAssessmentHealth,
  fetchAssessmentReport,
  fetchStoryAssessments,
  generateAssessment,
} from '../services/qaAssessment'
import type {
  AssessmentReportDetail,
  AssessmentReportSummary,
  QaAssessmentHealth,
} from '../types/qaAssessment'

function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiRequestError || err instanceof Error) {
    return err.message
  }
  return fallback
}

function formatWhen(value: string | null | undefined): string {
  if (!value) {
    return '—'
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return date.toLocaleString()
}

export function FinalQaReportPage() {
  const [storyId, setStoryId] = useState('')
  const [loadedStoryId, setLoadedStoryId] = useState('')
  const [health, setHealth] = useState<QaAssessmentHealth | null>(null)
  const [history, setHistory] = useState<AssessmentReportSummary[]>([])
  const [report, setReport] = useState<AssessmentReportDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchAssessmentHealth()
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

  const refreshHistory = useCallback(async (id: string) => {
    const listed = await fetchStoryAssessments(id)
    setHistory(listed.reports)
    setLoadedStoryId(id)
    return listed
  }, [])

  const loadStory = useCallback(async () => {
    const trimmed = storyId.trim()
    if (!trimmed) {
      setError('Enter a story ID to load assessment history.')
      return
    }
    setLoading(true)
    setError(null)
    setSuccess(null)
    try {
      const listed = await refreshHistory(trimmed)
      if (listed.total === 0) {
        setReport(null)
        setSuccess('No assessments yet for this story. Generate the first snapshot.')
      } else {
        const latest = await fetchAssessmentReport(listed.reports[0].assessment_id)
        setReport(latest)
        setSuccess(`Loaded ${listed.total} assessment report(s).`)
      }
    } catch (err) {
      setError(errorMessage(err, 'Failed to load assessments.'))
      setReport(null)
      setHistory([])
    } finally {
      setLoading(false)
    }
  }, [refreshHistory, storyId])

  const handleGenerate = useCallback(async () => {
    const trimmed = storyId.trim() || loadedStoryId
    if (!trimmed) {
      setError('Enter a story ID before generating an assessment.')
      return
    }
    const confirmed = window.confirm(
      `Generate a new Final QA Assessment for ${trimmed}?\n\n` +
        'This creates an immutable snapshot from recorded evidence only. ' +
        'It does not invent results or auto-approve anything.',
    )
    if (!confirmed) {
      return
    }
    setGenerating(true)
    setError(null)
    setSuccess(null)
    try {
      const created = await generateAssessment(trimmed, {})
      setReport(created)
      setStoryId(trimmed)
      await refreshHistory(trimmed)
      setSuccess(
        `Created ${created.assessment_id} with final status ${created.final_status.toUpperCase()}.`,
      )
    } catch (err) {
      setError(errorMessage(err, 'Failed to generate assessment.'))
    } finally {
      setGenerating(false)
    }
  }, [loadedStoryId, refreshHistory, storyId])

  const openReport = useCallback(async (assessmentId: string) => {
    setLoading(true)
    setError(null)
    try {
      const detail = await fetchAssessmentReport(assessmentId)
      setReport(detail)
      setSuccess(`Showing assessment ${assessmentId}.`)
    } catch (err) {
      setError(errorMessage(err, 'Failed to open assessment report.'))
    } finally {
      setLoading(false)
    }
  }, [])

  const counts = report?.summary_counts

  return (
    <main className="mx-auto max-w-6xl px-6 py-8">
      <div className="mb-8">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Final QA Report
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          Deterministic assessment of recorded requirement, manual, and automated
          evidence. Missing evidence is never treated as a pass. Reports are
          immutable snapshots.
        </p>
        {health ? (
          <p className="mt-2 text-xs text-slate-500">
            {health.module} · rules {health.rule_version} · {health.note}
          </p>
        ) : (
          <p className="mt-2 text-xs text-amber-700">
            Assessment API health unavailable — start the backend on port 8000.
          </p>
        )}
      </div>

      <SectionCard title="Story assessment">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-[16rem] flex-1 flex-col gap-1 text-sm">
            <span className="font-medium text-slate-700">Story ID</span>
            <input
              value={storyId}
              onChange={(event) => setStoryId(event.target.value)}
              className="rounded-md border border-slate-300 px-3 py-2"
              placeholder="STORY-…"
            />
          </label>
          <button
            type="button"
            onClick={() => void loadStory()}
            disabled={loading || generating}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {loading ? 'Loading…' : 'Load history'}
          </button>
          <button
            type="button"
            onClick={() => void handleGenerate()}
            disabled={loading || generating}
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 disabled:opacity-50"
          >
            {generating ? 'Generating…' : 'Generate new assessment'}
          </button>
        </div>
        {error ? <p className="mt-3 text-sm text-rose-700">{error}</p> : null}
        {success ? <p className="mt-3 text-sm text-emerald-700">{success}</p> : null}
      </SectionCard>

      {report ? (
        <div className="mt-6 space-y-6">
          <SectionCard title="Final decision">
            <div className="flex flex-wrap items-center gap-3">
              <FinalStatusBadge status={report.final_status} />
              <span className="font-mono text-sm text-slate-700">
                {report.assessment_id}
              </span>
              <span className="text-sm text-slate-500">
                Story {report.story_id} · assessed {formatWhen(report.assessed_at)}
              </span>
            </div>
            <p className="mt-3 text-sm text-slate-700">{report.narrative_summary}</p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-600">
              {report.decision_reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-slate-500">
              Rule version {report.rule_version}. Input runs:{' '}
              {report.input_execution_run_ids.length
                ? report.input_execution_run_ids.join(', ')
                : 'none'}
            </p>
          </SectionCard>

          {counts ? (
            <SectionCard title="Consolidated test summary">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <SummaryStat label="Approved cases" value={counts.total_approved_test_cases} />
                <SummaryStat label="Passed" value={counts.passed} tone="pass" />
                <SummaryStat label="Failed" value={counts.failed} tone="fail" />
                <SummaryStat label="Blocked" value={counts.blocked} tone="blocked" />
                <SummaryStat label="Not run" value={counts.not_run} tone="missing" />
                <SummaryStat label="Automated cases" value={counts.automated_test_count} />
                <SummaryStat label="Manual cases" value={counts.manual_test_count} />
                <SummaryStat
                  label="Needs clarification"
                  value={counts.tests_requiring_clarification}
                  tone="missing"
                />
                <SummaryStat
                  label="Without automation mapping"
                  value={counts.tests_without_automation_mappings}
                />
              </div>
              <div className="mt-5 grid gap-4 md:grid-cols-2">
                <ChannelPanel
                  title="Manual results"
                  passed={counts.manual_passed}
                  failed={counts.manual_failed}
                  blocked={counts.manual_blocked}
                  notRun={counts.manual_not_run}
                />
                <ChannelPanel
                  title="Automated results"
                  passed={counts.automated_passed}
                  failed={counts.automated_failed}
                  blocked={counts.automated_blocked}
                  notRun={counts.automated_not_run}
                />
              </div>
              <p className="mt-3 text-xs text-slate-500">
                Manual and automated counts stay separate. A manual pass plus an
                automated failure is never shown as an overall pass.
              </p>
            </SectionCard>
          ) : null}

          <SectionCard title="Acceptance criteria coverage">
            {report.criterion_assessments.length === 0 ? (
              <p className="text-sm text-amber-800">
                No acceptance criteria were available. Missing criteria evidence
                cannot produce a PASS.
              </p>
            ) : (
              <ul className="space-y-4">
                {report.criterion_assessments.map((item) => (
                  <li
                    key={item.criterion_id}
                    className="rounded-md border border-slate-200 px-4 py-3"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm font-medium text-slate-800">
                        {item.criterion_id}
                      </span>
                      <CoverageStatusBadge status={item.coverage_status} />
                      <span className="text-xs text-slate-500">
                        {item.approved_linked_count} approved linked case(s)
                      </span>
                    </div>
                    <p className="mt-2 text-sm text-slate-700">{item.original_text}</p>
                    <p className="mt-2 text-xs text-slate-500">
                      Linked:{" "}
                      {item.linked_test_case_ids.length
                        ? item.linked_test_case_ids.join(', ')
                        : 'none'}
                    </p>
                    {item.notes.length > 0 ? (
                      <ul className="mt-2 list-disc pl-5 text-xs text-slate-600">
                        {item.notes.map((note) => (
                          <li key={note}>{note}</li>
                        ))}
                      </ul>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>

          <SectionCard title="Evidence references">
            {report.evidence_references.length === 0 ? (
              <p className="text-sm text-slate-600">No evidence references stored.</p>
            ) : (
              <ul className="space-y-3">
                {report.evidence_references.map((ref, index) => {
                  const missing = ref.channel === 'none' || ref.result_status === 'not_run'
                  const failed = ref.result_status === 'failed'
                  return (
                    <li
                      key={`${ref.test_case_id}-${ref.channel}-${index}`}
                      className={`rounded-md border px-4 py-3 ${
                        failed
                          ? 'border-rose-200 bg-rose-50'
                          : missing
                            ? 'border-slate-200 bg-slate-50'
                            : 'border-slate-200 bg-white'
                      }`}
                    >
                      <div className="flex flex-wrap items-center gap-2 text-sm">
                        <span className="font-mono font-medium">{ref.test_case_id}</span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs uppercase">
                          {ref.channel}
                        </span>
                        <span className="text-xs text-slate-600">
                          {ref.result_status}
                        </span>
                        <span className="text-xs text-slate-500">
                          v{ref.approved_version_number} (id {ref.approved_version_id})
                        </span>
                        {ref.run_id ? (
                          <span className="font-mono text-xs text-slate-500">
                            {ref.run_id}
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        Mapping: {ref.mapping_status}
                        {missing
                          ? ' · Missing execution evidence (not a pass)'
                          : failed
                            ? ' · Failed evidence'
                            : ''}
                      </p>
                      {ref.run_id && ref.artifact_names.length > 0 ? (
                        <div className="mt-2 flex flex-wrap gap-2">
                          {ref.artifact_names.map((name) => (
                            <a
                              key={name}
                              href={artifactDownloadUrl(
                                ref.run_id as string,
                                ref.test_case_id,
                                name,
                              )}
                              className="text-xs font-medium text-sky-700 underline"
                              target="_blank"
                              rel="noreferrer"
                            >
                              {name}
                            </a>
                          ))}
                        </div>
                      ) : null}
                    </li>
                  )
                })}
              </ul>
            )}
          </SectionCard>
        </div>
      ) : null}

      <div className="mt-6">
        <SectionCard title="Previous assessment history">
          {history.length === 0 ? (
            <p className="text-sm text-slate-600">
              {loadedStoryId
                ? 'No previous reports for this story.'
                : 'Load a story ID to see prior immutable snapshots.'}
            </p>
          ) : (
            <ul className="divide-y divide-slate-200">
              {history.map((item) => (
                <li
                  key={item.assessment_id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm">{item.assessment_id}</span>
                      <FinalStatusBadge status={item.final_status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {formatWhen(item.assessed_at)} · {item.rule_version}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void openReport(item.assessment_id)}
                    className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
                  >
                    Inspect
                  </button>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
    </main>
  )
}

function SummaryStat({
  label,
  value,
  tone,
}: {
  label: string
  value: number
  tone?: 'pass' | 'fail' | 'blocked' | 'missing'
}) {
  const toneClass =
    tone === 'pass'
      ? 'text-emerald-700'
      : tone === 'fail'
        ? 'text-rose-700'
        : tone === 'blocked'
          ? 'text-amber-800'
          : tone === 'missing'
            ? 'text-slate-600'
            : 'text-slate-900'
  return (
    <div className="rounded-md border border-slate-200 px-3 py-2">
      <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-semibold ${toneClass}`}>{value}</p>
    </div>
  )
}

function ChannelPanel({
  title,
  passed,
  failed,
  blocked,
  notRun,
}: {
  title: string
  passed: number
  failed: number
  blocked: number
  notRun: number
}) {
  return (
    <div className="rounded-md border border-slate-200 px-4 py-3">
      <p className="text-sm font-medium text-slate-800">{title}</p>
      <p className="mt-2 text-sm text-slate-600">
        {passed} passed · {failed} failed · {blocked} blocked · {notRun} not run
      </p>
    </div>
  )
}
