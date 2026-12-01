import { useEffect, useState } from 'react'
import {
  CoverageChip,
  CoverageMeter,
  GapItem,
  ResultBar,
  ResultChip,
  StatTile,
} from '../components/reports/ReportVisuals'
import { formatPercent } from '../components/reports/format'
import {
  fetchReportSummary,
  fetchRunReport,
  fetchStoryReport,
  runMarkdownUrl,
  storyMarkdownUrl,
} from '../services/reports'
import type { ReportSummary, RunReport, StoryReport } from '../types/reports'

type View = { kind: 'summary' } | { kind: 'story'; storyId: string } | { kind: 'run'; runId: string; storyId: string }

type ReportsPageProps = {
  initialStoryId?: string | null
}

function when(value: string | null | undefined) {
  if (!value) return '–'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString()
}

function ExportBar({ markdownUrl, label }: { markdownUrl: string; label: string }) {
  return (
    <div className="flex gap-2 print:hidden">
      <a
        href={markdownUrl}
        download
        className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
      >
        Download Markdown
      </a>
      <button
        type="button"
        onClick={() => window.print()}
        className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700"
        aria-label={`Print or save ${label} as PDF`}
      >
        Print / Save as PDF
      </button>
    </div>
  )
}

export function ReportsPage({ initialStoryId }: ReportsPageProps) {
  const [view, setView] = useState<View>(
    initialStoryId ? { kind: 'story', storyId: initialStoryId } : { kind: 'summary' },
  )
  const [summary, setSummary] = useState<ReportSummary | null>(null)
  const [story, setStory] = useState<StoryReport | null>(null)
  const [run, setRun] = useState<RunReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const load =
      view.kind === 'summary'
        ? fetchReportSummary().then((d) => !cancelled && setSummary(d))
        : view.kind === 'story'
          ? fetchStoryReport(view.storyId).then((d) => !cancelled && setStory(d))
          : fetchRunReport(view.runId).then((d) => !cancelled && setRun(d))
    load
      .then(() => !cancelled && setError(null))
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : 'The report could not be loaded.')
      })
    return () => {
      cancelled = true
    }
  }, [view])

  const crumbs = (
    <nav className="flex flex-wrap items-center gap-1 text-sm text-slate-500 print:hidden" aria-label="Report breadcrumbs">
      <button type="button" className="hover:text-slate-900" onClick={() => setView({ kind: 'summary' })}>
        All stories
      </button>
      {view.kind !== 'summary' ? (
        <>
          <span aria-hidden="true">/</span>
          <button type="button" className="hover:text-slate-900" onClick={() => setView({ kind: 'story', storyId: view.storyId })}>
            {view.storyId}
          </button>
        </>
      ) : null}
      {view.kind === 'run' ? (
        <>
          <span aria-hidden="true">/</span>
          <span className="text-slate-900">{view.runId}</span>
        </>
      ) : null}
    </nav>
  )

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">QA Reports</h1>
        <p className="text-sm text-slate-600 print:hidden">
          Coverage, traceability from requirement to result, and run outcomes. Export any report as
          Markdown, or print it to PDF.
        </p>
        {crumbs}
      </header>

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </p>
      ) : null}

      {view.kind === 'summary' && summary ? (
        <SummaryView summary={summary} onOpen={(storyId) => setView({ kind: 'story', storyId })} />
      ) : null}
      {view.kind === 'story' && story && story.story_id === view.storyId ? (
        <StoryView report={story} onOpenRun={(runId) => setView({ kind: 'run', runId, storyId: story.story_id })} />
      ) : null}
      {view.kind === 'run' && run && run.run.run_id === view.runId ? <RunView report={run} /> : null}
    </main>
  )
}

function SummaryView({ summary, onOpen }: { summary: ReportSummary; onOpen: (storyId: string) => void }) {
  const executed = summary.results_passed + summary.results_failed + summary.results_blocked
  if (summary.stories === 0) {
    return (
      <p className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-6 text-sm text-slate-500">
        No stories yet. Analyze a story or import one from Jira, generate test cases, and run them to see reports here.
      </p>
    )
  }
  return (
    <div className="space-y-6">
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Totals">
        <StatTile label="Stories" value={String(summary.stories)} detail={`${summary.runs} ${summary.runs === 1 ? 'run' : 'runs'}`} />
        <StatTile
          label="Requirement coverage"
          value={formatPercent(summary.requirements ? summary.requirements_covered / summary.requirements : null)}
          detail={`${summary.requirements_covered} of ${summary.requirements} requirements have an approved case`}
        />
        <StatTile
          label="Approved test cases"
          value={`${summary.approved_cases} / ${summary.test_cases}`}
          detail={`${summary.automated_cases} automated`}
        />
        <StatTile
          label="Pass rate (all runs)"
          value={formatPercent(executed ? summary.results_passed / executed : null)}
          detail={`${summary.results_failed} failed · ${summary.results_blocked} blocked`}
        />
      </section>

      <section className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Coverage and latest run by story</caption>
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-semibold">Story</th>
              <th className="px-4 py-2 font-semibold">Requirement coverage</th>
              <th className="px-4 py-2 font-semibold">Cases</th>
              <th className="px-4 py-2 font-semibold">Latest run</th>
              <th className="px-4 py-2 font-semibold">High gaps</th>
            </tr>
          </thead>
          <tbody>
            {summary.rows.map((row) => (
              <tr key={row.story_id} className="border-b border-slate-100 last:border-0 hover:bg-slate-50">
                <td className="px-4 py-2">
                  <button type="button" onClick={() => onOpen(row.story_id)} className="text-left hover:underline">
                    <span className="block font-medium text-slate-900">{row.title ?? row.story_id}</span>
                    <span className="text-xs text-slate-500">
                      {row.source === 'jira' ? 'Jira · ' : ''}
                      {row.story_id} · {row.requirements} requirements
                    </span>
                  </button>
                </td>
                <td className="px-4 py-2">
                  <CoverageMeter value={row.requirement_coverage} label={`${row.story_id} requirement coverage`} />
                </td>
                <td className="px-4 py-2 tabular-nums text-slate-700">
                  {row.approved_cases}/{row.test_cases} approved · {row.automated_cases} automated
                </td>
                <td className="w-56 px-4 py-2">
                  {row.latest_run ? (
                    <>
                      <ResultBar counts={row.latest_run} compact />
                      <span className="text-xs text-slate-600">
                        ✓ {row.latest_run.passed} · ✕ {row.latest_run.failed} · ⊘ {row.latest_run.blocked} · – {row.latest_run.not_run}
                        <span className="text-slate-500"> · pass rate {formatPercent(row.latest_run.pass_rate)}</span>
                      </span>
                    </>
                  ) : (
                    <span className="text-xs text-slate-400">no runs</span>
                  )}
                </td>
                <td className="px-4 py-2 tabular-nums">
                  {row.high_gaps ? <span className="font-semibold text-rose-700">{row.high_gaps}</span> : <span className="text-slate-400">0</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}

function StoryView({ report, onOpenRun }: { report: StoryReport; onOpenRun: (runId: string) => void }) {
  const c = report.coverage
  const share = (n: number) => (c.requirements ? n / c.requirements : null)
  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">{report.title ?? report.story_id}</h2>
          <p className="text-sm text-slate-500">
            {report.story_id}
            {report.latest_analysis_version ? ` · analysis v${report.latest_analysis_version} (${report.analysis_status})` : ''}
            {' · generated '}
            {when(report.generated_at)}
            {report.external_url ? (
              <>
                {' · '}
                <a className="text-sky-700 hover:underline" href={report.external_url} target="_blank" rel="noreferrer">
                  Open in Jira ↗
                </a>
              </>
            ) : null}
          </p>
        </div>
        <ExportBar markdownUrl={storyMarkdownUrl(report.story_id)} label="this story report" />
      </section>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Coverage">
        <StatTile label="Requirements" value={String(c.requirements)} detail={`${c.with_test_cases} with test cases`} />
        <StatTile label="Covered by approved cases" value={formatPercent(share(c.with_approved_cases))} detail={`${c.with_approved_cases} of ${c.requirements}`} />
        <StatTile label="Requirements passing" value={formatPercent(share(c.passed))} detail={`${c.failing} failing · ${c.requirements - c.executed} not executed`} />
        <StatTile label="Test cases" value={`${c.approved_cases} / ${c.test_cases}`} detail={`approved · ${c.automated_cases} automated · ${c.outdated_cases} outdated`} />
      </section>

      <section aria-labelledby="gaps-h">
        <h3 id="gaps-h" className="text-sm font-semibold text-slate-900">Gaps</h3>
        {report.gaps.length ? (
          <ul className="mt-2 space-y-1.5">
            {report.gaps.map((g, i) => (
              <GapItem key={`${g.kind}-${g.ref ?? i}`} severity={g.severity} message={g.message} />
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-slate-500">No gaps found.</p>
        )}
      </section>

      <section aria-labelledby="trace-h" className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <h3 id="trace-h" className="px-4 pt-3 text-sm font-semibold text-slate-900">Traceability</h3>
        <table className="mt-2 w-full text-left text-sm">
          <caption className="sr-only">Requirements, their test cases, review status, automation, and latest result</caption>
          <thead className="border-y border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-semibold">Requirement</th>
              <th className="px-4 py-2 font-semibold">Coverage</th>
              <th className="px-4 py-2 font-semibold">Test case</th>
              <th className="px-4 py-2 font-semibold">Review</th>
              <th className="px-4 py-2 font-semibold">Automated</th>
              <th className="px-4 py-2 font-semibold">Latest result</th>
            </tr>
          </thead>
          <tbody>
            {report.requirements.map((r) => {
              const rows = r.test_cases.length ? r.test_cases : [null]
              return rows.map((tc, i) => (
                <tr key={`${r.requirement_id}-${tc?.test_case_id ?? 'none'}`} className={i === rows.length - 1 ? 'border-b border-slate-100' : ''}>
                  {i === 0 ? (
                    <>
                      <td className="max-w-xs px-4 py-2 align-top" rowSpan={rows.length}>
                        <span className="font-mono text-xs text-slate-500">{r.requirement_id}</span>
                        <span className="block text-slate-800">{r.description}</span>
                      </td>
                      <td className="px-4 py-2 align-top" rowSpan={rows.length}>
                        <CoverageChip coverage={r.coverage} />
                      </td>
                    </>
                  ) : null}
                  {tc ? (
                    <>
                      <td className="px-4 py-2">
                        <span className="font-mono text-xs text-slate-500">{tc.test_case_id}</span>
                        <span className="block text-slate-800">{tc.title}</span>
                        {tc.outdated ? (
                          <span className="text-xs text-amber-700">⚠ from analysis v{tc.source_analysis_version}</span>
                        ) : null}
                      </td>
                      <td className="px-4 py-2 text-xs text-slate-700">{tc.review_status.replace('_', ' ')}</td>
                      <td className="px-4 py-2 text-xs text-slate-700">{tc.automated ? 'yes' : 'no'}</td>
                      <td className="px-4 py-2">
                        <ResultChip status={tc.latest_result?.status ?? null} />
                      </td>
                    </>
                  ) : (
                    <td className="px-4 py-2 text-xs text-slate-400" colSpan={4}>
                      No test cases
                    </td>
                  )}
                </tr>
              ))
            })}
          </tbody>
        </table>
      </section>

      {report.open_questions.length ? (
        <section>
          <h3 className="text-sm font-semibold text-slate-900">Open questions</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
            {report.open_questions.map((q) => (
              <li key={q}>{q}</li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-labelledby="runs-h">
        <h3 id="runs-h" className="text-sm font-semibold text-slate-900">Runs</h3>
        {report.runs.length ? (
          <ul className="mt-2 space-y-2">
            {report.runs.map((r) => (
              <li key={r.run_id} className="rounded-lg border border-slate-200 bg-white p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button type="button" onClick={() => onOpenRun(r.run_id)} className="font-mono text-sm text-sky-700 hover:underline">
                    {r.run_id}
                  </button>
                  <span className="text-xs text-slate-500">
                    {r.status} · {r.trigger_source} · {when(r.created_at)} · pass rate {formatPercent(r.pass_rate)}
                  </span>
                </div>
                <div className="mt-2">
                  <ResultBar counts={r} />
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-slate-500">No runs yet.</p>
        )}
      </section>
    </div>
  )
}

function RunView({ report }: { report: RunReport }) {
  const r = report.run
  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-mono text-xl font-semibold text-slate-900">{r.run_id}</h2>
          <p className="text-sm text-slate-500">
            {report.story_title ?? report.story_id} · {r.status} · {r.trigger_source} · created {when(r.created_at)}
          </p>
        </div>
        <ExportBar markdownUrl={runMarkdownUrl(r.run_id)} label="this run report" />
      </section>

      <section className="grid gap-3 sm:grid-cols-[1fr_2fr]">
        <StatTile label="Pass rate" value={formatPercent(r.pass_rate)} detail={`${r.passed + r.failed + r.blocked} of ${r.total} executed`} />
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Results</p>
          <div className="mt-2">
            <ResultBar counts={r} />
          </div>
        </div>
      </section>

      {report.requirements_failing.length ? (
        <p className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-900">
          Requirements with failed or blocked cases: {report.requirements_failing.join(', ')}
        </p>
      ) : null}

      <section className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Run results</caption>
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-semibold">Test case</th>
              <th className="px-4 py-2 font-semibold">Requirement</th>
              <th className="px-4 py-2 font-semibold">Result</th>
              <th className="px-4 py-2 font-semibold">How</th>
              <th className="px-4 py-2 font-semibold">Duration</th>
              <th className="px-4 py-2 font-semibold">Notes</th>
            </tr>
          </thead>
          <tbody>
            {report.results.map((row) => (
              <tr key={row.test_case_id} className="border-b border-slate-100 last:border-0 align-top">
                <td className="px-4 py-2">
                  <span className="font-mono text-xs text-slate-500">{row.test_case_id} · v{row.approved_version}</span>
                  <span className="block text-slate-800">{row.title}</span>
                </td>
                <td className="px-4 py-2 font-mono text-xs text-slate-700">{row.requirement_id}</td>
                <td className="px-4 py-2"><ResultChip status={row.status} /></td>
                <td className="px-4 py-2 text-xs text-slate-700">
                  {row.automated ? `automated · ${row.evidence_files} files` : 'manual'}
                </td>
                <td className="px-4 py-2 text-xs tabular-nums text-slate-700">
                  {row.duration_seconds !== null ? `${row.duration_seconds.toFixed(1)}s` : '–'}
                </td>
                <td className="max-w-sm px-4 py-2 text-xs text-slate-600">{row.error_details ?? row.actual_result ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
