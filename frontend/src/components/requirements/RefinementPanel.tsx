import { useState } from 'react'
import { applyRefinement, createRefinement, discardRefinement } from '../../services/stories'
import type { Refinement, ReviewerKind } from '../../types/refinement'
import type { RequirementAnalysisResponse, StoryInput } from '../../types/requirements'

type RefinementPanelProps = {
  storyId: string
  onApplied: (analysis: RequirementAnalysisResponse, story: StoryInput) => void
}

type CriterionDraft = {
  id: string
  text: string
  accepted: boolean
  assumptions: string[]
  findingIds: string[]
}

const REVIEWER_LABEL: Record<ReviewerKind, string> = {
  ambiguity: 'Ambiguity',
  testability: 'Testability',
  completeness: 'Completeness',
  scope: 'Scope',
}

const PLACEHOLDER = /\[[^[\]]+\]/

function messageOf(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback
}

export function RefinementPanel({ storyId, onApplied }: RefinementPanelProps) {
  const [refinement, setRefinement] = useState<Refinement | null>(null)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [criteria, setCriteria] = useState<CriterionDraft[]>([])
  const [busy, setBusy] = useState<'refine' | 'apply' | 'discard' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const start = async () => {
    setBusy('refine')
    setError(null)
    setNotice(null)
    try {
      const result = await createRefinement(storyId)
      setRefinement(result)
      setTitle(result.proposal.title)
      setDescription(result.proposal.description)
      setCriteria(
        result.proposal.acceptance_criteria.map((item) => ({
          id: item.criterion_id,
          text: item.text,
          accepted: true,
          assumptions: item.assumptions,
          findingIds: item.finding_ids,
        })),
      )
    } catch (caught) {
      setError(messageOf(caught, 'The story could not be refined.'))
    } finally {
      setBusy(null)
    }
  }

  const accepted = criteria.filter((item) => item.accepted && item.text.trim())
  const unfilled = accepted.filter((item) => PLACEHOLDER.test(item.text))

  const apply = async () => {
    if (!refinement) return
    setBusy('apply')
    setError(null)
    const story = {
      title: title.trim() || refinement.original.title,
      description: description.trim(),
      acceptance_criteria: accepted.map((item) => item.text.trim()),
    }
    try {
      const result = await applyRefinement(storyId, refinement.refinement_id, story)
      setRefinement(null)
      setNotice(
        `Applied as version ${result.analysis.analysis_version}. The analysis below is the new version.`,
      )
      onApplied(result.analysis, { ...story, story_id: storyId })
    } catch (caught) {
      setError(messageOf(caught, 'The refinement could not be applied.'))
    } finally {
      setBusy(null)
    }
  }

  const discard = async () => {
    if (!refinement) return
    setBusy('discard')
    try {
      await discardRefinement(storyId, refinement.refinement_id)
      setRefinement(null)
      setNotice('Proposal discarded. The story is unchanged.')
    } catch (caught) {
      setError(messageOf(caught, 'The refinement could not be discarded.'))
    } finally {
      setBusy(null)
    }
  }

  const update = (id: string, patch: Partial<CriterionDraft>) =>
    setCriteria((current) => current.map((item) => (item.id === id ? { ...item, ...patch } : item)))

  return (
    <section className="mb-4 rounded-lg border border-violet-200 bg-violet-50/40 p-4" aria-label="Story refinement">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Refine this story</h2>
          <p className="mt-0.5 text-xs text-slate-600">
            Four independent reviewers check ambiguity, testability, completeness, and scope.
            A resolver proposes a clearer story. Nothing changes until you apply it.
          </p>
        </div>
        {!refinement ? (
          <button
            type="button"
            onClick={() => void start()}
            disabled={busy !== null}
            className="rounded-md bg-violet-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-violet-600 disabled:opacity-60"
          >
            {busy === 'refine' ? 'Reviewing…' : 'Refine story'}
          </button>
        ) : null}
      </div>

      {error ? (
        <p role="alert" className="mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="mt-3 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {notice}
        </p>
      ) : null}

      {refinement ? (
        <div className="mt-4 space-y-4">
          <p className="text-xs text-slate-500">{refinement.provider_note}</p>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Reviewers</h3>
            <ul className="mt-1.5 flex flex-wrap gap-1.5" aria-label="Reviewer results">
              {refinement.reviewers.map((run) => (
                <li
                  key={run.reviewer}
                  title={run.error ?? undefined}
                  className={`rounded-full px-2.5 py-1 text-xs ring-1 ring-inset ${
                    run.status === 'completed'
                      ? 'bg-white text-slate-700 ring-slate-200'
                      : 'bg-amber-50 text-amber-800 ring-amber-200'
                  }`}
                >
                  {REVIEWER_LABEL[run.reviewer]}:{' '}
                  {run.status === 'completed'
                    ? `${run.finding_count} ${run.finding_count === 1 ? 'finding' : 'findings'}`
                    : 'not run'}
                  {run.dropped_ungrounded ? ` · ${run.dropped_ungrounded} dropped (not in story)` : ''}
                </li>
              ))}
            </ul>
          </div>

          {refinement.findings.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Findings</h3>
              <ul className="mt-1.5 space-y-2" aria-label="Findings">
                {refinement.findings.map((finding) => (
                  <li key={finding.finding_id} className="rounded-md border border-slate-200 bg-white px-3 py-2 text-sm">
                    <p className="text-xs text-slate-500">
                      <span className="font-semibold text-slate-700">{finding.finding_id}</span> ·{' '}
                      {REVIEWER_LABEL[finding.reviewer]} ·{' '}
                      <span className={finding.severity === 'major' ? 'text-rose-700' : 'text-slate-500'}>
                        {finding.severity}
                      </span>
                    </p>
                    <p className="mt-1 border-l-2 border-slate-300 pl-2 text-xs italic text-slate-600">
                      “{finding.quote}”
                    </p>
                    <p className="mt-1 text-slate-800">{finding.issue}</p>
                    <p className="text-xs text-slate-600">Suggestion: {finding.suggestion}</p>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="text-sm text-slate-600">No reviewer found a problem.</p>
          )}

          <div className="space-y-3 rounded-md border border-slate-200 bg-white p-3">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Proposed story</h3>
            <label className="block text-sm">
              <span className="font-medium text-slate-700">Title</span>
              <input
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <label className="block text-sm">
              <span className="font-medium text-slate-700">Description</span>
              <textarea
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                rows={2}
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </label>
            <div role="group" aria-labelledby="refined-criteria-label">
              <p id="refined-criteria-label" className="text-sm font-medium text-slate-700">Acceptance criteria</p>
              <ul className="mt-1.5 space-y-2">
                {criteria.map((item) => (
                  <li key={item.id} className="rounded-md border border-slate-200 p-2">
                    <label className="flex items-center gap-2 text-xs text-slate-600">
                      <input
                        type="checkbox"
                        checked={item.accepted}
                        onChange={(event) => update(item.id, { accepted: event.target.checked })}
                      />
                      Keep {item.id}
                      {item.findingIds.length ? ` · addresses ${item.findingIds.join(', ')}` : ''}
                    </label>
                    <textarea
                      aria-label={`Criterion ${item.id}`}
                      value={item.text}
                      onChange={(event) => update(item.id, { text: event.target.value })}
                      rows={2}
                      disabled={!item.accepted}
                      className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1 text-sm disabled:bg-slate-50 disabled:text-slate-400"
                    />
                    {item.assumptions.length ? (
                      <div className="mt-1 flex flex-wrap gap-1">
                        {item.assumptions.map((note) => (
                          <span key={note} className="rounded bg-amber-50 px-1.5 py-0.5 text-xs text-amber-800 ring-1 ring-inset ring-amber-200">
                            {note}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>

            {refinement.proposal.open_questions.length ? (
              <div>
                <h4 className="text-sm font-medium text-slate-700">Open questions for the product owner</h4>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
                  {refinement.proposal.open_questions.map((q) => (
                    <li key={q.question}>{q.question}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            <details className="text-sm">
              <summary className="cursor-pointer text-slate-600">Original story (v{refinement.base_analysis_version})</summary>
              <p className="mt-1 font-medium text-slate-800">{refinement.original.title}</p>
              <p className="text-slate-700">{refinement.original.description}</p>
              <ul className="list-disc pl-5 text-slate-700">
                {refinement.original.acceptance_criteria.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </details>
          </div>

          {unfilled.length ? (
            <p className="text-sm text-amber-800" role="status">
              Fill in or untick the criteria that still contain [placeholders] ({unfilled.map((c) => c.id).join(', ')}) before applying.
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void apply()}
              disabled={busy !== null || unfilled.length > 0 || !title.trim()}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === 'apply' ? 'Applying…' : 'Apply as new version'}
            </button>
            <button
              type="button"
              onClick={() => void discard()}
              disabled={busy !== null}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              Discard proposal
            </button>
          </div>
        </div>
      ) : null}
    </section>
  )
}
