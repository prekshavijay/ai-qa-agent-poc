import { useEffect, useState } from 'react'
import { AnalysisResults } from '../components/requirements/AnalysisResults'
import { JiraImport } from '../components/requirements/JiraImport'
import { RefinementPanel } from '../components/requirements/RefinementPanel'
import { StoryForm } from '../components/requirements/StoryForm'
import { useRequirementAnalysis } from '../hooks/useRequirementAnalysis'
import { storeAnalysis } from '../services/analysisHandoff'
import { fetchRequirementHealth } from '../services/requirements'
import type { RequirementAnalysisHealth, StoryInput } from '../types/requirements'

type RequirementAnalysisPageProps = {
  onNavigateToTestCases?: () => void
}

export function RequirementAnalysisPage({
  onNavigateToTestCases,
}: RequirementAnalysisPageProps) {
  const { result, error, loading, analyze, setResult } = useRequirementAnalysis()
  const [formSeed, setFormSeed] = useState<{ key: number; story?: StoryInput }>({ key: 0 })
  const [source, setSource] = useState<'write' | 'jira'>('write')
  const [health, setHealth] = useState<RequirementAnalysisHealth | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)


  useEffect(() => {
    let cancelled = false
    fetchRequirementHealth()
      .then((data) => {
        if (!cancelled) {
          setHealth(data)
          setHealthError(null)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHealth(null)
          setHealthError('Requirement service health is unavailable.')
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <main className="mx-auto grid max-w-6xl gap-8 px-6 py-8 lg:grid-cols-2">
      <section>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Requirement Analysis
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Turn a user story into structured, testable requirements. The analyzer keeps only
          statements that are written in the story. Write a new story, or import ones you already
          have in Jira.
        </p>
        <p className="mt-3 text-sm text-slate-500">
          {health
            ? health.note
            : (healthError ?? 'Checking the requirement analysis service…')}
        </p>
        <div className="mt-6 inline-flex rounded-lg border border-slate-200 bg-white p-1" role="tablist" aria-label="Story source">
          {([
            ['write', 'Write a story'],
            ['jira', 'Import from Jira'],
          ] as const).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={source === id}
              onClick={() => setSource(id)}
              className={`rounded-md px-3 py-1.5 text-sm ${
                source === id ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="mt-4" role="tabpanel">
          {source === 'write' ? (
            <StoryForm
              key={formSeed.key}
              initialStory={formSeed.story}
              loading={loading}
              onSubmit={analyze}
            />
          ) : (
            <JiraImport
              onOpenStory={(analysis, story) => {
                setResult(analysis)
                setFormSeed((seed) => ({ key: seed.key + 1, story }))
              }}
            />
          )}
        </div>
      </section>

      <section aria-live="polite">
        {loading ? (
          <div className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 shadow-sm">
            <span
              className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-slate-800"
              aria-hidden="true"
            />
            <span role="status">Analyzing requirements…</span>
          </div>
        ) : null}

        {error ? (
          <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}
          </p>
        ) : null}

        {result?.analysis_version ? (
          <p className="mb-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800">
            Saved as version {result.analysis_version} of story {result.story_id}. See it on the
            Stories page.
          </p>
        ) : null}

        {result?.analysis_version ? (
          <RefinementPanel
            key={`${result.story_id}-${result.analysis_version}`}
            storyId={result.story_id}
            onApplied={(analysis, story) => {
              setResult(analysis)
              setFormSeed((seed) => ({ key: seed.key + 1, story }))
            }}
          />
        ) : null}

        {result ? (
          <AnalysisResults
            analysis={result}
            onGenerateTestCases={
              onNavigateToTestCases
                ? () => {
                    storeAnalysis(result)
                    onNavigateToTestCases()
                  }
                : undefined
            }
          />
        ) : null}

        {!loading && !error && !result ? (
          <p className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-6 text-sm text-slate-500">
            Analysis results appear here after you submit a story.
          </p>
        ) : null}
      </section>
    </main>
  )
}
