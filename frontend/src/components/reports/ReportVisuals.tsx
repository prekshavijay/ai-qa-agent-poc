import type { RequirementCoverage, ResultStatus, RunSummary } from '../../types/reports'
import { formatPercent } from './format'

/*
 * Visual encodings (dataviz method):
 * - Coverage meter: one hue (blue #2a78d6) on a lighter step of the same ramp.
 * - Run results: reserved status colors (good / serious / critical). These are
 *   not separable by color alone for color-blind readers (validated: ΔE 5.6),
 *   so every block prints its icon + count, blocks have 2px gaps, and a legend
 *   with icon + label + count is always shown. "Not run" is the unfilled track.
 */

const STATUS = {
  passed: { icon: '✓', label: 'Passed', fill: '#0ca30c', ink: '#ffffff' },
  blocked: { icon: '⊘', label: 'Blocked', fill: '#ec835a', ink: '#0b0b0b' },
  failed: { icon: '✕', label: 'Failed', fill: '#d03b3b', ink: '#ffffff' },
  not_run: { icon: '–', label: 'Not run', fill: '#e7e6e2', ink: '#52514e' },
} as const

const ORDER: Array<keyof typeof STATUS> = ['passed', 'blocked', 'failed', 'not_run']

export function StatTile({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
      {detail ? <p className="mt-0.5 text-xs text-slate-500">{detail}</p> : null}
    </div>
  )
}

/** Thin meter: share of a whole, one hue on a lighter track of the same hue. */
export function CoverageMeter({ value, label }: { value: number; label: string }) {
  const pct = Math.max(0, Math.min(1, value))
  return (
    <div className="flex items-center gap-2" role="img" aria-label={`${label}: ${formatPercent(pct)}`}>
      <div className="h-2 w-24 overflow-hidden rounded-full bg-[#dbe7f7]">
        <div className="h-full rounded-full bg-[#2a78d6]" style={{ width: `${pct * 100}%` }} />
      </div>
      <span className="w-9 text-right text-xs tabular-nums text-slate-700">{formatPercent(pct)}</span>
    </div>
  )
}

type Counts = Pick<RunSummary, 'passed' | 'failed' | 'blocked' | 'not_run'>

/** Tall segmented bar of run results plus an always-visible legend. */
export function ResultBar({ counts, compact = false }: { counts: Counts; compact?: boolean }) {
  const total = counts.passed + counts.failed + counts.blocked + counts.not_run
  if (total === 0) return <p className="text-xs text-slate-500">No results</p>
  const parts = ORDER.map((key) => ({ key, value: counts[key] })).filter((p) => p.value > 0)
  return (
    <div className="min-w-0">
      <div
        className={`flex w-full gap-[2px] ${compact ? 'h-2' : 'h-7'}`}
        role="img"
        aria-label={ORDER.map((k) => `${STATUS[k].label} ${counts[k]}`).join(', ')}
      >
        {parts.map((part) => {
          const meta = STATUS[part.key]
          const share = part.value / total
          return (
            <div
              key={part.key}
              title={`${meta.label}: ${part.value} of ${total} (${formatPercent(share)})`}
              className={`flex items-center overflow-hidden ${compact ? 'rounded-full' : 'rounded px-1.5'}`}
              style={{ width: `${share * 100}%`, background: meta.fill, color: meta.ink }}
            >
              {!compact && share >= 0.08 ? (
                <span className="truncate text-xs font-semibold">
                  {meta.icon} {part.value}
                </span>
              ) : null}
            </div>
          )
        })}
      </div>
      {!compact ? <ResultLegend counts={counts} /> : null}
    </div>
  )
}

export function ResultLegend({ counts }: { counts: Counts }) {
  return (
    <ul className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600" aria-label="Result counts">
      {ORDER.map((key) => (
        <li key={key} className="flex items-center gap-1">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: STATUS[key].fill }} aria-hidden="true" />
          <span aria-hidden="true">{STATUS[key].icon}</span>
          {STATUS[key].label} <span className="tabular-nums text-slate-900">{counts[key]}</span>
        </li>
      ))}
    </ul>
  )
}

export function ResultChip({ status }: { status: ResultStatus | null }) {
  if (!status) return <span className="text-xs text-slate-400">no result</span>
  const meta = STATUS[status]
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-xs text-slate-800 ring-1 ring-inset ring-slate-200">
      <span className="inline-block h-2 w-2 rounded-full" style={{ background: meta.fill }} aria-hidden="true" />
      {meta.icon} {meta.label}
    </span>
  )
}

const COVERAGE: Record<RequirementCoverage, { icon: string; label: string; tone: string }> = {
  none: { icon: '✕', label: 'No test cases', tone: 'bg-rose-50 text-rose-800 ring-rose-200' },
  drafted: { icon: '✎', label: 'Drafted', tone: 'bg-amber-50 text-amber-800 ring-amber-200' },
  approved: { icon: '☑', label: 'Approved, not run', tone: 'bg-sky-50 text-sky-800 ring-sky-200' },
  passed: { icon: '✓', label: 'Passing', tone: 'bg-emerald-50 text-emerald-800 ring-emerald-200' },
  failing: { icon: '✕', label: 'Failing', tone: 'bg-rose-50 text-rose-800 ring-rose-200' },
}

export function CoverageChip({ coverage }: { coverage: RequirementCoverage }) {
  const meta = COVERAGE[coverage]
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs ring-1 ring-inset ${meta.tone}`}>
      <span aria-hidden="true">{meta.icon}</span> {meta.label}
    </span>
  )
}

const GAP_TONE = {
  high: 'border-rose-200 bg-rose-50 text-rose-900',
  medium: 'border-amber-200 bg-amber-50 text-amber-900',
  low: 'border-slate-200 bg-slate-50 text-slate-700',
} as const

export function GapItem({ severity, message }: { severity: keyof typeof GAP_TONE; message: string }) {
  return (
    <li className={`rounded-md border px-3 py-2 text-sm ${GAP_TONE[severity]}`}>
      <span className="mr-2 text-xs font-semibold uppercase tracking-wide">{severity}</span>
      {message}
    </li>
  )
}
