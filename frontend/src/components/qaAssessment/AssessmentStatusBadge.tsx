import type { CoverageStatus, FinalAssessmentStatus } from '../../types/qaAssessment'

const FINAL_STYLES: Record<FinalAssessmentStatus, string> = {
  pass: 'bg-emerald-100 text-emerald-800',
  fail: 'bg-rose-100 text-rose-800',
  blocked: 'bg-amber-100 text-amber-900',
  incomplete: 'bg-slate-200 text-slate-700',
}

const COVERAGE_STYLES: Record<CoverageStatus, string> = {
  covered: 'bg-emerald-100 text-emerald-800',
  partially_covered: 'bg-sky-100 text-sky-800',
  not_covered: 'bg-slate-200 text-slate-700',
  blocked: 'bg-amber-100 text-amber-900',
}

export function FinalStatusBadge({ status }: { status: FinalAssessmentStatus }) {
  return (
    <span
      className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium uppercase tracking-wide ${FINAL_STYLES[status]}`}
    >
      {status}
    </span>
  )
}

export function CoverageStatusBadge({ status }: { status: CoverageStatus }) {
  return (
    <span
      className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium ${COVERAGE_STYLES[status]}`}
    >
      {status.replaceAll('_', ' ')}
    </span>
  )
}
