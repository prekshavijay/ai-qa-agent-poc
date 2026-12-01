import { useEffect, useState } from 'react'
import { fetchJiraStatus, importJiraIssues, searchJira } from '../../services/jira'
import { fetchStory } from '../../services/stories'
import type { JiraImportResult, JiraIssuePreview, JiraStatus } from '../../types/jira'
import type { RequirementAnalysisResponse, StoryInput } from '../../types/requirements'

type JiraImportProps = {
  /** Show an imported story's analysis, skipping manual entry. */
  onOpenStory: (analysis: RequirementAnalysisResponse, story: StoryInput) => void
}

function messageOf(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback
}

const SOURCE_LABEL: Record<JiraIssuePreview['criteria_source'], string> = {
  field: 'from criteria field',
  description: 'from description',
  none: 'none found',
}

export function JiraImport({ onOpenStory }: JiraImportProps) {
  const [status, setStatus] = useState<JiraStatus | null>(null)
  const [jql, setJql] = useState('')
  const [issues, setIssues] = useState<JiraIssuePreview[] | null>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [results, setResults] = useState<JiraImportResult[]>([])
  const [busy, setBusy] = useState<'search' | 'import' | 'open' | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchJiraStatus()
      .then((data) => {
        if (!cancelled) {
          setStatus(data)
          setJql(data.default_jql)
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(messageOf(caught, 'Jira status is unavailable.'))
      })
    return () => {
      cancelled = true
    }
  }, [])

  const search = async () => {
    setBusy('search')
    setError(null)
    setResults([])
    try {
      const data = await searchJira(jql)
      setIssues(data.issues)
      setSelected(new Set())
    } catch (caught) {
      setError(messageOf(caught, 'Jira search failed.'))
    } finally {
      setBusy(null)
    }
  }

  const runImport = async () => {
    setBusy('import')
    setError(null)
    try {
      const data = await importJiraIssues([...selected])
      setResults(data.results)
      setSelected(new Set())
      // Refresh the "imported" tags.
      if (issues) {
        const imported = new Map(
          data.results
            .filter((r) => r.analysis_version)
            .map((r) => [r.issue_key, r.analysis_version as number]),
        )
        setIssues(
          issues.map((issue) =>
            imported.has(issue.key)
              ? { ...issue, already_imported: true, stored_version: imported.get(issue.key)! }
              : issue,
          ),
        )
      }
    } catch (caught) {
      setError(messageOf(caught, 'Jira import failed.'))
    } finally {
      setBusy(null)
    }
  }

  const open = async (key: string) => {
    setBusy('open')
    setError(null)
    try {
      const story = await fetchStory(key)
      if (story.latest_analysis) {
        onOpenStory(story.latest_analysis, {
          story_id: story.story_id,
          project_id: story.project_id ?? undefined,
          title: story.title,
          description: story.description,
          acceptance_criteria: story.acceptance_criteria,
        })
      }
    } catch (caught) {
      setError(messageOf(caught, 'The imported story could not be opened.'))
    } finally {
      setBusy(null)
    }
  }

  const toggle = (key: string) =>
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  if (status && !status.configured) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-white p-4 text-sm text-slate-700">
        <p className="font-medium text-slate-900">Jira is not connected</p>
        <p className="mt-1">{status.note}</p>
        <pre className="mt-3 overflow-x-auto rounded bg-slate-100 p-3 text-xs text-slate-800">
{`JIRA_BASE_URL=https://<your-site>.atlassian.net
JIRA_EMAIL=<your Atlassian account email>
JIRA_API_TOKEN=<API token>
# optional: JIRA_ACCEPTANCE_CRITERIA_FIELD=customfield_XXXXX`}
        </pre>
        <p className="mt-2 text-xs text-slate-500">
          Create a token at id.atlassian.com → Security → API tokens. Jira is only read, never changed.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4" aria-label="Import from Jira">
      {status ? (
        <p className="text-xs text-slate-500">
          Connected to {status.base_url} ({status.deployment === 'cloud' ? 'Jira Cloud' : 'Jira Data Center'}).
          Acceptance criteria are read from{' '}
          {status.acceptance_criteria_field ?? 'the "Acceptance Criteria" section of the description'}.
        </p>
      ) : null}

      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          void search()
        }}
      >
        <label className="sr-only" htmlFor="jira-jql">JQL</label>
        <input
          id="jira-jql"
          value={jql}
          onChange={(event) => setJql(event.target.value)}
          placeholder="project = QA AND issuetype = Story"
          className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-3 py-2 font-mono text-xs"
        />
        <button
          type="submit"
          disabled={busy !== null || !status}
          className="rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {busy === 'search' ? 'Searching…' : 'Search Jira'}
        </button>
      </form>

      {error ? (
        <p role="alert" className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {error}
        </p>
      ) : null}

      {issues !== null && issues.length === 0 ? (
        <p className="text-sm text-slate-500">No issues match this JQL.</p>
      ) : null}

      {issues && issues.length > 0 ? (
        <>
          <ul className="space-y-2" aria-label="Jira issues">
            {issues.map((issue) => (
              <li key={issue.key} className="rounded-md border border-slate-200 bg-white p-3 text-sm">
                <label className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    className="mt-1"
                    checked={selected.has(issue.key)}
                    onChange={() => toggle(issue.key)}
                    aria-label={`Select ${issue.key}`}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <a href={issue.url} target="_blank" rel="noreferrer" className="font-mono text-xs text-sky-700 hover:underline">
                        {issue.key}
                      </a>
                      <span className="font-medium text-slate-900">{issue.title}</span>
                      {issue.already_imported ? (
                        <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-xs text-emerald-800 ring-1 ring-inset ring-emerald-200">
                          imported · v{issue.stored_version}
                        </span>
                      ) : null}
                    </span>
                    <span className="mt-0.5 block text-xs text-slate-500">
                      {[issue.issue_type, issue.status].filter(Boolean).join(' · ')} ·{' '}
                      {issue.acceptance_criteria.length} criteria ({SOURCE_LABEL[issue.criteria_source]})
                    </span>
                    {issue.warnings.map((w) => (
                      <span key={w} className="mt-0.5 block text-xs text-amber-700">{w}</span>
                    ))}
                  </span>
                </label>
                {issue.already_imported ? (
                  <button
                    type="button"
                    onClick={() => void open(issue.key)}
                    disabled={busy !== null}
                    className="mt-2 rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
                  >
                    Open analysis →
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
          <button
            type="button"
            onClick={() => void runImport()}
            disabled={busy !== null || selected.size === 0}
            className="rounded-md bg-violet-700 px-3 py-2 text-sm font-medium text-white hover:bg-violet-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy === 'import' ? 'Importing and analyzing…' : `Import and analyze ${selected.size || ''} selected`.trim()}
          </button>
        </>
      ) : null}

      {results.length > 0 ? (
        <ul className="space-y-1 text-sm" aria-label="Import results">
          {results.map((r) => (
            <li key={r.issue_key} className={r.status === 'failed' ? 'text-rose-700' : 'text-slate-700'}>
              <span className="font-mono text-xs">{r.issue_key}</span>{' '}
              {r.status === 'failed'
                ? `failed: ${r.error}`
                : r.status === 'unchanged'
                  ? `unchanged (still v${r.analysis_version})`
                  : `imported as v${r.analysis_version}`}
              {r.status !== 'failed' ? (
                <button
                  type="button"
                  onClick={() => void open(r.issue_key)}
                  className="ml-2 text-xs text-sky-700 hover:underline"
                >
                  Open analysis
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
