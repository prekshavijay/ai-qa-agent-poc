import { useCallback, useEffect, useState } from 'react'
import { AnalysisResults } from '../components/requirements/AnalysisResults'
import { StatusBadge } from '../components/requirements/StatusBadge'
import { SectionCard } from '../components/ui/SectionCard'
import { storeAnalysis, storeQaReviewStoryId } from '../services/analysisHandoff'
import {
  deleteStory,
  fetchStories,
  fetchStory,
  fetchStoryAnalysis,
} from '../services/stories'
import type { StoredAnalysis, StoryDetail, StorySummary } from '../types/stories'

type StoriesPageProps = {
  onNavigateToTestCases?: () => void
  onNavigateToQaReview?: (storyId: string) => void
  onOpenReport?: (storyId: string) => void
}

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function messageOf(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

export function StoriesPage({
  onNavigateToTestCases,
  onNavigateToQaReview,
  onOpenReport,
}: StoriesPageProps) {
  const [stories, setStories] = useState<StorySummary[] | null>(null)
  const [listError, setListError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<StoryDetail | null>(null)
  const [version, setVersion] = useState<StoredAnalysis | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const loadStories = useCallback(async () => {
    try {
      const data = await fetchStories()
      setStories(data.stories)
      setListError(null)
    } catch (error) {
      setStories([])
      setListError(messageOf(error, 'Stories could not be loaded.'))
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    fetchStories()
      .then((data) => {
        if (!cancelled) {
          setStories(data.stories)
          setListError(null)
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setStories([])
          setListError(messageOf(error, 'Stories could not be loaded.'))
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const openVersion = useCallback(async (storyId: string, versionNumber: number) => {
    setBusy(true)
    try {
      setVersion(await fetchStoryAnalysis(storyId, versionNumber))
      setDetailError(null)
    } catch (error) {
      setDetailError(messageOf(error, 'This analysis version could not be loaded.'))
    } finally {
      setBusy(false)
    }
  }, [])

  const openStory = useCallback(
    async (storyId: string) => {
      setSelectedId(storyId)
      setDetail(null)
      setVersion(null)
      setBusy(true)
      try {
        const data = await fetchStory(storyId)
        setDetail(data)
        setDetailError(null)
        if (data.latest_analysis_version > 0) {
          await openVersion(storyId, data.latest_analysis_version)
        }
      } catch (error) {
        setDetailError(messageOf(error, 'The story could not be loaded.'))
      } finally {
        setBusy(false)
      }
    },
    [openVersion],
  )

  const removeStory = async () => {
    if (!detail) return
    if (!window.confirm(`Delete story ${detail.story_id} and all its analysis versions?`)) {
      return
    }
    setBusy(true)
    try {
      await deleteStory(detail.story_id)
      setSelectedId(null)
      setDetail(null)
      setVersion(null)
      await loadStories()
    } catch (error) {
      setDetailError(messageOf(error, 'The story could not be deleted.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto grid max-w-6xl gap-8 px-6 py-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Stories</h1>
        <p className="mt-2 text-sm text-slate-600">
          Every story you analyze is saved here. Each analysis is kept as a numbered
          version; test cases stay linked to the version they were generated from.
        </p>

        {listError ? (
          <p role="alert" className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {listError}
          </p>
        ) : null}

        {stories === null ? (
          <p className="mt-6 text-sm text-slate-500" role="status">Loading stories…</p>
        ) : stories.length === 0 && !listError ? (
          <p className="mt-6 rounded-lg border border-dashed border-slate-300 bg-white px-4 py-6 text-sm text-slate-500">
            No stories yet. Analyze a story on the Requirement Analysis page and it appears here.
          </p>
        ) : (
          <ul className="mt-6 space-y-2" aria-label="Stored stories">
            {stories.map((story) => {
              const active = story.story_id === selectedId
              return (
                <li key={story.story_id}>
                  <button
                    type="button"
                    onClick={() => void openStory(story.story_id)}
                    aria-current={active ? 'true' : undefined}
                    className={`w-full rounded-lg border px-4 py-3 text-left shadow-sm ${
                      active
                        ? 'border-slate-900 bg-white'
                        : 'border-slate-200 bg-white hover:border-slate-400'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-sm font-medium text-slate-900">{story.title}</span>
                      {story.latest_analysis_status ? (
                        <StatusBadge status={story.latest_analysis_status} />
                      ) : null}
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {story.source === 'jira' ? 'Jira · ' : ''}
                      {story.story_id} · v{story.latest_analysis_version} ·{' '}
                      {story.requirement_count} requirements · {story.test_case_count} test cases
                    </p>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section aria-live="polite" className="space-y-4">
        {detailError ? (
          <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {detailError}
          </p>
        ) : null}

        {!selectedId ? (
          <p className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-6 text-sm text-slate-500">
            Select a story to see its analysis history.
          </p>
        ) : null}

        {busy && !detail ? (
          <p className="text-sm text-slate-500" role="status">Loading story…</p>
        ) : null}

        {detail ? (
          <SectionCard
            title={`${detail.story_id}${detail.project_id ? ` · ${detail.project_id}` : ''}`}
            action={
              <button
                type="button"
                onClick={() => void removeStory()}
                disabled={busy || detail.test_case_count > 0}
                title={
                  detail.test_case_count > 0
                    ? 'Stories with saved test cases cannot be deleted.'
                    : undefined
                }
                className="rounded-md border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Delete story
              </button>
            }
          >
            <p className="text-lg font-semibold text-slate-900">{detail.title}</p>
            {onOpenReport ? (
              <button
                type="button"
                onClick={() => onOpenReport(detail.story_id)}
                className="mr-3 text-xs text-sky-700 hover:underline"
              >
                QA report →
              </button>
            ) : null}
            {detail.external_url ? (
              <a href={detail.external_url} target="_blank" rel="noreferrer" className="text-xs text-sky-700 hover:underline">
                Open in Jira ↗
              </a>
            ) : null}
            <p className="mt-1 text-xs text-slate-500">
              Created {formatDate(detail.created_at)} · updated {formatDate(detail.updated_at)} ·{' '}
              {detail.test_case_count} saved test cases
            </p>

            <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Analysis versions
            </h3>
            <ul className="mt-2 flex flex-wrap gap-2" aria-label="Analysis versions">
              {detail.versions.map((item) => {
                const active = version?.version_number === item.version_number
                return (
                  <li key={item.version_number}>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void openVersion(detail.story_id, item.version_number)}
                      aria-pressed={active}
                      className={`rounded-md px-3 py-1.5 text-xs ${
                        active
                          ? 'bg-slate-900 text-white'
                          : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                      }`}
                    >
                      v{item.version_number} · {item.requirement_count} req ·{' '}
                      {formatDate(item.created_at)}
                    </button>
                  </li>
                )
              })}
            </ul>
          </SectionCard>
        ) : null}

        {version ? (
          <>
            <SectionCard title={`Story text analyzed in v${version.version_number}`}>
              <p className="text-sm font-medium text-slate-900">{version.title}</p>
              {version.description ? (
                <p className="mt-1 whitespace-pre-line text-sm text-slate-700">
                  {version.description}
                </p>
              ) : null}
              {version.acceptance_criteria.length > 0 ? (
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                  {version.acceptance_criteria.map((criterion) => (
                    <li key={criterion}>{criterion}</li>
                  ))}
                </ul>
              ) : null}
            </SectionCard>
            <AnalysisResults
              analysis={version.analysis}
              generateLabel={
                detail && detail.test_case_count > 0
                  ? 'View Test Cases'
                  : 'Generate Test Cases'
              }
              onGenerateTestCases={
                onNavigateToTestCases
                  ? () => {
                      storeAnalysis(version.analysis, {
                        viewExisting: Boolean(detail && detail.test_case_count > 0),
                      })
                      onNavigateToTestCases()
                    }
                  : undefined
              }
              onQaReview={
                detail && detail.test_case_count > 0 && onNavigateToQaReview
                  ? () => {
                      storeQaReviewStoryId(detail.story_id)
                      onNavigateToQaReview(detail.story_id)
                    }
                  : undefined
              }
            />
          </>
        ) : null}
      </section>
    </main>
  )
}
