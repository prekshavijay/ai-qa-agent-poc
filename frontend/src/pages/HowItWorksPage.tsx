import { useEffect, useState } from 'react'
import { AgentLoop } from '../components/howItWorks/AgentLoop'
import { WorkflowDiagram } from '../components/howItWorks/WorkflowDiagram'
import { PLANNED, STEPS, TOUR, type StepId } from '../components/howItWorks/workflowSteps'
import type { PageId } from '../components/layout/AppHeader'

const STEP_MS = 3200

type HowItWorksPageProps = {
  onNavigate: (page: PageId) => void
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true
  )
}

const TRACE_CHAIN = [
  'Story',
  'Analysis vN',
  'Requirement FR-###',
  'Test case TC-###',
  'Approved version',
  'Run result',
  'Evidence',
]

export function HowItWorksPage({ onNavigate }: HowItWorksPageProps) {
  const [reduced] = useState(prefersReducedMotion)
  const [active, setActive] = useState<StepId>('story')
  const [playing, setPlaying] = useState(!reduced)

  useEffect(() => {
    if (!playing) return
    const timer = window.setInterval(() => {
      setActive((current) => TOUR[(TOUR.indexOf(current) + 1) % TOUR.length])
    }, STEP_MS)
    return () => window.clearInterval(timer)
  }, [playing])

  const index = TOUR.indexOf(active)
  const step = STEPS.find((item) => item.id === active)!
  const animate = !reduced

  const go = (delta: number) => {
    setPlaying(false)
    setActive(TOUR[(index + delta + TOUR.length) % TOUR.length])
  }

  const select = (id: StepId) => {
    setPlaying(false)
    setActive(id)
  }

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-6 py-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">How it works</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          From a user story to traceable, executed test results. Every step either keeps a
          human in control (approval, mapping confirmation) or keeps a frozen version, so each
          result can be traced back to the exact story text it came from.
        </p>
      </header>

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm font-medium text-slate-700" aria-live="polite">
            Step {index + 1} of {TOUR.length}: <span className="text-slate-900">{step.title}</span>
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => go(-1)}
              className="rounded-md border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              ← Previous
            </button>
            <button
              type="button"
              onClick={() => setPlaying((value) => !value)}
              aria-pressed={playing}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-700"
            >
              {playing ? 'Pause tour' : 'Play tour'}
            </button>
            <button
              type="button"
              onClick={() => go(1)}
              className="rounded-md border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
            >
              Next →
            </button>
          </div>
        </div>

        <div className="mt-2 h-1 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
          <div
            className="h-full rounded-full bg-sky-600 transition-[width] duration-500"
            style={{ width: `${((index + 1) / TOUR.length) * 100}%` }}
          />
        </div>

        <div className="mt-4 hidden md:block">
          <WorkflowDiagram active={active} animate={animate} onSelect={select} />
        </div>
        <ol className="mt-4 space-y-1.5 md:hidden" aria-label="Workflow steps">
          {TOUR.map((id, i) => {
            const item = STEPS.find((s) => s.id === id)!
            const isActive = id === active
            const visited = i < index
            return (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => select(id)}
                  aria-current={isActive ? 'step' : undefined}
                  className={`flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left transition-colors duration-300 ${
                    isActive
                      ? 'border-sky-600 bg-sky-50'
                      : visited
                        ? 'border-emerald-300 bg-white'
                        : 'border-slate-200 bg-white'
                  }`}
                >
                  <span
                    className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                      isActive
                        ? 'bg-sky-600 text-white'
                        : visited
                          ? 'bg-emerald-500 text-white'
                          : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    {visited ? '✓' : i + 1}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-medium text-slate-900">{item.title}</span>
                    <span className="block text-xs text-slate-500">
                      {item.lane === 'automation' ? 'Automation · ' : ''}
                      {item.subtitle}
                    </span>
                  </span>
                </button>
              </li>
            )
          })}
        </ol>
        <p className="mt-2 text-xs text-slate-500">
          Click a step to inspect it.
          <span className="hidden md:inline"> The blue dot shows data arriving at the selected step.</span>
        </p>
      </section>

      <section
        key={step.id}
        className="grid gap-4 motion-safe:animate-fade-up lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]"
        aria-label={`${step.title} details`}
      >
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-sky-700">
                Step {index + 1} · {step.lane === 'automation' ? 'Automation path' : 'Manual QA path'}
              </p>
              <h2 className="mt-1 text-lg font-semibold text-slate-900">{step.title}</h2>
            </div>
            {step.page ? (
              <button
                type="button"
                onClick={() => onNavigate(step.page!.id)}
                className="rounded-md border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs font-medium text-sky-800 hover:bg-sky-100"
              >
                Open {step.page.label} →
              </button>
            ) : null}
          </div>
          <p className="mt-2 text-sm text-slate-700">{step.summary}</p>
          <ul className="mt-3 space-y-1.5 text-sm text-slate-700">
            {step.happens.map((line) => (
              <li key={line} className="flex gap-2">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-sky-500" aria-hidden="true" />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          {step.endpoints.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">API</h3>
              <ul className="mt-1.5 space-y-1">
                {step.endpoints.map((endpoint) => (
                  <li key={endpoint}>
                    <code className="block break-all rounded bg-slate-100 px-2 py-1 text-xs text-slate-800">
                      {endpoint}
                    </code>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {step.stores.length > 0 ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Stored</h3>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {step.stores.map((item) => (
                  <span key={item} className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs text-emerald-800 ring-1 ring-inset ring-emerald-200">
                    {item}
                  </span>
                ))}
              </div>
            </div>
          ) : null}
          {step.statuses ? (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {step.statuses.field}
              </h3>
              <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-slate-700">
                {step.statuses.values.map((value, i) => (
                  <span key={value} className="flex items-center gap-1">
                    {i > 0 ? <span className="text-slate-300">·</span> : null}
                    <code className="rounded bg-slate-100 px-1.5 py-0.5">{value}</code>
                  </span>
                ))}
              </div>
            </div>
          ) : null}
          {step.endpoints.length === 0 && step.stores.length === 0 && !step.statuses ? (
            <p className="text-sm text-slate-500">Nothing is stored yet; the story is sent for analysis.</p>
          ) : null}
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Inside each agent</h2>
          <p className="mt-1 text-sm text-slate-600">
            Analysis and generation follow the same loop. The deterministic draft is the safety
            net, so a missing or misbehaving model never invents requirements.
          </p>
          <div className="mt-4">
            <AgentLoop animate={animate} />
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Traceability chain</h2>
          <p className="mt-1 text-sm text-slate-600">
            Each link is stored, so any result can be walked back to the story text it tested.
          </p>
          <ol className="mt-4 flex flex-wrap items-center gap-2" aria-label="Traceability chain">
            {TRACE_CHAIN.map((item, i) => (
              <li key={item} className="flex items-center gap-2">
                {i > 0 ? (
                  <span className="text-slate-300" aria-hidden="true">→</span>
                ) : null}
                <span
                  className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-800 motion-safe:animate-fade-up"
                  style={{ animationDelay: `${i * 90}ms` }}
                >
                  {item}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section>
        <h2 className="text-sm font-semibold text-slate-900">Coming next</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          {PLANNED.map((item) => (
            <div key={item.title} className="rounded-xl border border-dashed border-slate-300 bg-white/60 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{item.stage}</p>
              <p className="mt-1 text-sm font-semibold text-slate-800">{item.title}</p>
              <p className="mt-1 text-sm text-slate-600">{item.text}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  )
}
