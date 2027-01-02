import { useId } from 'react'
import type { CSSProperties } from 'react'
import { PRODUCT } from '../lib/product'

/** Bars of data, and above them the line of points that is read from them. The same
 * drawing as favicon.svg. */
export function Brand() {
  const ground = useId()
  return (
    <p className="brand">
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <linearGradient id={ground} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#2563eb" />
          <stop offset="1" stopColor="#7c3aed" />
        </linearGradient>
        <rect width="32" height="32" rx="8" fill={`url(#${ground})`} />
        <g fill="none" stroke="#fff" strokeLinecap="round">
          <path d="M8.5 24.5v-5M16 24.5v-8M23.5 24.5V13" strokeOpacity=".45" strokeWidth="4" />
          <path d="M8.5 15.5 16 11l7.5-3.5" strokeWidth="2" />
          <path d="M8.5 15.5h.01M16 11h.01M23.5 7.5h.01" strokeWidth="5" />
        </g>
      </svg>
      <span>{PRODUCT}</span>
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
