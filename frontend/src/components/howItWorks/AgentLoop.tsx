type AgentLoopProps = {
  animate: boolean
}

const BOXES = [
  { x: 20, label: 'Draft', sub: 'service · rules' },
  { x: 150, label: 'LLM', sub: 'mock or Claude' },
  { x: 280, label: 'Validate', sub: 'service · vs draft' },
  { x: 410, label: 'Result', sub: 'stored' },
]

const MAIN_PATH = 'M 120 55 L 150 55 M 250 55 L 280 55 M 380 55 L 410 55'
const TOKEN_PATH = 'M 70 55 L 460 55'
const FALLBACK_PATH = 'M 200 82 C 200 140, 460 140, 460 86'

/** How each agent turns input into a trusted result, including the fallback. */
export function AgentLoop({ animate }: AgentLoopProps) {
  return (
    <svg viewBox="0 0 530 150" className="h-auto w-full" role="img"
      aria-label="Agent loop: the service drafts, the LLM refines, the service validates. If the provider is unavailable or the reply fails validation, the draft is used.">
      <defs>
        <marker id="al-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M 0 0 L 10 5 L 0 10 z" className="fill-slate-400" />
        </marker>
        <marker id="al-arrow-amber" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M 0 0 L 10 5 L 0 10 z" className="fill-amber-500" />
        </marker>
      </defs>

      <path d={MAIN_PATH} fill="none" strokeWidth="1.5" markerEnd="url(#al-arrow)" className="stroke-slate-400" />
      <path
        d={FALLBACK_PATH}
        fill="none"
        strokeWidth="1.5"
        strokeDasharray="6 8"
        markerEnd="url(#al-arrow-amber)"
        className={`stroke-amber-500 ${animate ? 'animate-dash-flow' : ''}`}
      />
      <text x="330" y="138" textAnchor="middle" className="fill-amber-700 text-[11px]">
        provider missing · unreachable · reply fails check → use draft
      </text>

      {BOXES.map((box) => (
        <g key={box.label}>
          <rect x={box.x} y={28} width={100} height={54} rx={10} strokeWidth={1.5}
            className={box.label === 'LLM' ? 'fill-violet-50 stroke-violet-300' : 'fill-white stroke-slate-300'} />
          <text x={box.x + 50} y={52} textAnchor="middle" className="fill-slate-900 text-[13px] font-semibold">
            {box.label}
          </text>
          <text x={box.x + 50} y={70} textAnchor="middle" className="fill-slate-500 text-[10.5px]">
            {box.sub}
          </text>
        </g>
      ))}

      {animate ? (
        <>
          <circle r="5" className="fill-sky-600">
            <animateMotion dur="3s" repeatCount="indefinite" path={TOKEN_PATH} keyPoints="0;0.33;0.66;1;1" keyTimes="0;0.25;0.5;0.75;1" calcMode="linear" />
          </circle>
          <circle r="4" className="fill-amber-500">
            <animateMotion dur="3s" begin="1.5s" repeatCount="indefinite" path={FALLBACK_PATH} />
          </circle>
        </>
      ) : null}
    </svg>
  )
}
