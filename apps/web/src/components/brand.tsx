import type { CSSProperties } from 'react'

/** Lines of an account book, one of them marked. The same drawing as favicon.svg. */
export function Brand() {
  return (
    <p className="brand">
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="7" fill="#1e4d3e" />
        <rect x="5" y="12.5" width="22" height="7" rx="1" fill="#ffdc66" />
        <path d="M8 8h16M8 24h10" stroke="#b3c8bc" strokeWidth="2" strokeLinecap="round" />
        <path d="M8 16h9" stroke="#12372c" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
      Business Analyzer
    </p>
  )
}

const RIGHT = 412

/** Blocks in place of digits. An invented amount may not be shown anywhere. */
function Amount({ y, groups, size = 8 }: { y: number; groups: number[]; size?: number }) {
  let x = RIGHT
  return groups.map((width, index) => {
    x -= width
    const block = (
      <rect key={index} className="traced-amount" x={x} y={y} width={width} height={size} rx="1" />
    )
    x -= size / 2
    return block
  })
}

type MarkProps = { x: number; y: number; height: number; turn: number }

function Marked({ x, y, height, turn }: MarkProps) {
  const style = { '--turn': turn } as CSSProperties
  return (
    <rect
      className="traced-marker"
      style={style}
      x={x}
      y={y}
      width={RIGHT + 8 - x}
      height={height}
      rx="1"
    />
  )
}

// The width of the name, the groups of the amount, and whether the total uses it.
const ROWS = [
  { name: 118, amount: [22, 14] },
  { name: 86, amount: [22, 22], turn: 1 },
  { name: 140, amount: [22, 7] },
  { name: 104, amount: [22, 22, 7], turn: 2 },
  { name: 72, amount: [22, 14], turn: 3 },
  { name: 126, amount: [22, 22] },
]

/** A total, and the rows it was added up from. The words beside it say the same. */
export function TracedDrawing() {
  return (
    <svg className="traced" viewBox="0 0 440 304" aria-hidden="true">
      <rect className="traced-paper" width="440" height="304" rx="8" />
      {ROWS.map(({ name, amount, turn }, index) => {
        const y = 32 + index * 32
        return (
          <g key={name}>
            {turn && <Marked x={330} y={y - 7} height={22} turn={turn} />}
            <rect className="traced-word" x="28" y={y} width="44" height="8" rx="1" />
            <rect className="traced-word" x="100" y={y} width={name} height="8" rx="1" />
            <Amount y={y} groups={amount} />
            <path className="traced-rule" d={`M28 ${y + 20}H412`} />
          </g>
        )
      })}
      <Marked x={270} y={228} height={36} turn={0} />
      <rect className="traced-amount" x="28" y="241" width="62" height="10" rx="1" />
      <Amount y={238} groups={[40, 40, 26]} size={16} />
      <path className="traced-total" d="M270 272H420M270 276.5H420" />
    </svg>
  )
}
