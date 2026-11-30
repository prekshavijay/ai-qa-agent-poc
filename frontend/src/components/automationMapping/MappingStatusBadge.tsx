import type {
  AutomationClassification,
  MappingStatus,
} from '../../types/automationMapping'

const STATUS_LABEL: Record<MappingStatus, string> = {
  mapped: 'Mapped',
  unmapped: 'Unmapped',
  needs_review: 'Needs review',
  disabled: 'Disabled',
}

const STATUS_CLASS: Record<MappingStatus, string> = {
  mapped: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  unmapped: 'bg-slate-50 text-slate-700 ring-slate-200',
  needs_review: 'bg-amber-50 text-amber-800 ring-amber-200',
  disabled: 'bg-rose-50 text-rose-800 ring-rose-200',
}

const CLASS_LABEL: Record<AutomationClassification, string> = {
  automated: 'Automated',
  manual_only: 'Manual only',
}

const CLASS_CLASS: Record<AutomationClassification, string> = {
  automated: 'bg-sky-50 text-sky-800 ring-sky-200',
  manual_only: 'bg-slate-50 text-slate-700 ring-slate-200',
}

export function MappingStatusBadge({ status }: { status: MappingStatus }) {
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${STATUS_CLASS[status]}`}
    >
      {STATUS_LABEL[status]}
    </span>
  )
}

export function AutomationClassificationBadge({
  classification,
}: {
  classification: AutomationClassification
}) {
  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${CLASS_CLASS[classification]}`}
    >
      {CLASS_LABEL[classification]}
    </span>
  )
}
