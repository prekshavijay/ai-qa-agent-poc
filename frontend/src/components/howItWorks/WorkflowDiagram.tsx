import type { KeyboardEvent } from 'react'
import { EDGES, STEPS, TOUR, type StepId, type WorkflowStep } from './workflowSteps'

const NODE_W = 140
const NODE_H = 64

type WorkflowDiagramProps = {
  active: StepId
  animate: boolean
  onSelect: (id: StepId) => void
}

const byId = new Map(STEPS.map((step) => [step.id, step]))

/** Straight connector between the facing sides of two nodes. */
function edgePath(from: WorkflowStep, to: WorkflowStep): string {
  if (from.y === to.y) {
    const dir = to.x > from.x ? 1 : -1
    return `M ${from.x + (dir * NODE_W) / 2} ${from.y} L ${to.x - (dir * NODE_W) / 2 - dir * 4} ${to.y}`
  }
  const dir = to.y > from.y ? 1 : -1
  return `M ${from.x} ${from.y + (dir * NODE_H) / 2} L ${to.x} ${to.y - (dir * NODE_H) / 2 - dir * 4}`
}

/** Greedy wrap to at most two lines of ~13 characters. */
function wrapTitle(title: string): string[] {
  const lines: string[] = []
  for (const word of title.split(' ')) {
    const last = lines[lines.length - 1]
    if (last !== undefined && `${last} ${word}`.length <= 13) {
      lines[lines.length - 1] = `${last} ${word}`
    } else {
      lines.push(word)
    }
  }
  return lines.length > 2 ? [lines[0], lines.slice(1).join(' ')] : lines
}

function midpoint(from: WorkflowStep, to: WorkflowStep) {
  return { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 }
}

export function WorkflowDiagram({ active, animate, onSelect }: WorkflowDiagramProps) {
  const activeIndex = TOUR.indexOf(active)

  const onKey = (event: KeyboardEvent<SVGGElement>, id: StepId) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onSelect(id)
    }
  }

  return (
    <svg
      viewBox="0 0 1180 380"
      className="h-auto w-full"
      role="group"
      aria-label="Workflow from user story to test results"
    >
      <defs>
        <marker id="hiw-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" className="fill-slate-400" />
        </marker>
        <marker id="hiw-arrow-active" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" className="fill-sky-600" />
        </marker>
      </defs>

      {/* Lanes */}
      <rect x="6" y="30" width="1168" height="122" rx="14" className="fill-sky-50/60" />
      <text x="20" y="22" className="fill-slate-500 text-[12px] font-semibold uppercase tracking-wider">
        Manual QA path
      </text>
      <rect x="640" y="232" width="534" height="122" rx="14" className="fill-violet-50/70" />
      <text x="654" y="372" className="fill-slate-500 text-[12px] font-semibold uppercase tracking-wider">
        Automation path
      </text>

      {/* Legend */}
      <g aria-hidden="true">
        <text x="20" y="250" className="fill-slate-500 text-[12px] font-semibold uppercase tracking-wider">
          Legend
        </text>
        <rect x="20" y="266" width="26" height="18" rx="5" strokeWidth="2.5" className="fill-white stroke-sky-600" />
        <text x="56" y="280" className="fill-slate-600 text-[12px]">Current step</text>
        <rect x="20" y="296" width="26" height="18" rx="5" strokeWidth="1.5" className="fill-white stroke-emerald-400" />
        <text x="56" y="310" className="fill-slate-600 text-[12px]">Already visited in this tour</text>
        <line x1="20" y1="335" x2="46" y2="335" strokeWidth="2" strokeDasharray="6 10" className="stroke-sky-600" />
        <circle cx="33" cy="335" r="4" className="fill-sky-600" />
        <text x="56" y="339" className="fill-slate-600 text-[12px]">Data arriving at the current step</text>
        <text x="330" y="280" className="fill-slate-600 text-[12px]">Approval freezes a version.</text>
        <text x="330" y="298" className="fill-slate-600 text-[12px]">Runs and automation both</text>
        <text x="330" y="316" className="fill-slate-600 text-[12px]">point at that exact version.</text>
      </g>

      {/* Edges */}
      {EDGES.map((edge) => {
        const from = byId.get(edge.from)!
        const to = byId.get(edge.to)!
        const d = edgePath(from, to)
        const isActive = edge.to === active
        const mid = midpoint(from, to)
        const vertical = from.x === to.x
        return (
          <g key={`${edge.from}-${edge.to}`}>
            <path
              d={d}
              fill="none"
              strokeWidth={isActive ? 2.5 : 1.5}
              strokeDasharray="6 10"
              markerEnd={`url(#${isActive ? 'hiw-arrow-active' : 'hiw-arrow'})`}
              className={`${isActive ? 'stroke-sky-600' : 'stroke-slate-300'} ${
                animate ? 'animate-dash-flow' : ''
              }`}
            />
            {edge.label && vertical ? (
              <text
                x={mid.x + 8}
                y={mid.y + 4}
                className={`text-[11px] ${isActive ? 'fill-sky-700 font-semibold' : 'fill-slate-400'}`}
              >
                {edge.label}
              </text>
            ) : null}
            {isActive && animate ? (
              <circle key={`token-${active}`} r="5" className="fill-sky-600">
                <animateMotion dur="1.1s" repeatCount="indefinite" path={d} />
              </circle>
            ) : null}
          </g>
        )
      })}

      {/* Nodes */}
      {STEPS.map((step) => {
        const index = TOUR.indexOf(step.id)
        const isActive = step.id === active
        const visited = index < activeIndex
        const left = step.x - NODE_W / 2
        const top = step.y - NODE_H / 2
        return (
          <g
            key={step.id}
            role="button"
            tabIndex={0}
            aria-label={`Step ${index + 1}: ${step.title}`}
            aria-pressed={isActive}
            onClick={() => onSelect(step.id)}
            onKeyDown={(event) => onKey(event, step.id)}
            className="cursor-pointer outline-none [&:focus-visible>rect.hiw-node]:stroke-sky-500"
          >
            {isActive ? (
              <rect
                x={left - 7}
                y={top - 7}
                width={NODE_W + 14}
                height={NODE_H + 14}
                rx="16"
                className={`fill-sky-200 ${animate ? 'animate-soft-pulse' : 'opacity-50'}`}
              />
            ) : null}
            <rect
              x={left}
              y={top}
              width={NODE_W}
              height={NODE_H}
              rx="12"
              strokeWidth={isActive ? 2.5 : 1.5}
              className={`hiw-node transition-colors duration-300 ${
                isActive
                  ? 'fill-white stroke-sky-600'
                  : visited
                    ? 'fill-white stroke-emerald-400'
                    : 'fill-white stroke-slate-300 hover:stroke-slate-500'
              }`}
            />
            <circle
              cx={left + 16}
              cy={top + 16}
              r="10"
              className={`transition-colors duration-300 ${
                isActive ? 'fill-sky-600' : visited ? 'fill-emerald-500' : 'fill-slate-200'
              }`}
            />
            <text
              x={left + 16}
              y={top + 20}
              textAnchor="middle"
              className={`text-[11px] font-semibold ${isActive || visited ? 'fill-white' : 'fill-slate-600'}`}
            >
              {visited ? '✓' : index + 1}
            </text>
            {wrapTitle(step.title).map((line, i) => (
              <text
                key={line}
                x={i === 0 ? left + 32 : left + 12}
                y={top + 21 + i * 17}
                className="fill-slate-900 text-[12.5px] font-semibold"
              >
                {line}
              </text>
            ))}
            <text x={left + 12} y={top + 55} className="fill-slate-500 text-[11px]">
              {step.subtitle}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
