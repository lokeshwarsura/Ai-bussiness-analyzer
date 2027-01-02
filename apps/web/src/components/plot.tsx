import { useState } from 'react'
import type { KeyboardEvent, MouseEvent, ReactNode } from 'react'
import { ticks } from '../lib/ticks'
import { useSize } from '../lib/size'

const EDGE = { top: 12, right: 8, bottom: 28 }
const LABEL = 42 // room for the widest date below a place
const LETTER = 7.2 // and for a letter beside the lines

/** Where things are, for what is drawn on it. */
export type Room = {
  /** The middle of a place, counted from the left. */
  x: (index: number) => number
  y: (value: number) => number
  /** How wide one place is. */
  band: number
  active: number | null
}

type PlotProps = {
  label: string
  /** At least so high. It fills its place when that is higher. */
  least?: number
  /** Everything that has to fit between the lowest and the highest line. */
  values: number[]
  /** What stands beside a line. */
  mark: (value: number) => string
  places: string[]
  /** What stands below a place, when only one in so many has room. */
  below: (index: number, every: number) => string
  /** The first place the arrow keys go to. */
  start: number
  /** What is marked where somebody points: a line, or the whole place. */
  pointer: 'line' | 'place'
  tip: (index: number) => ReactNode
  children: (room: Room) => ReactNode
}

/** The frame of every chart over time: lines with amounts, dates, and a card that
 * says what is where somebody points. The arrow keys do the same as the mouse, and the
 * card is read out. */
export function Plot(props: PlotProps) {
  const { label, least = 280, values, mark, places, below, start, pointer, tip, children } = props
  const [ref, size] = useSize()
  const [chosen, setChosen] = useState<number | null>(null)
  const { width } = size
  const height = Math.max(least, size.height || 0)
  const last = places.length - 1
  // New data can have fewer places than what somebody was reading.
  const active = chosen !== null && chosen <= last ? chosen : null

  const marks = ticks(Math.min(...values), Math.max(...values))
  const low = marks[0]!
  const high = marks.at(-1)!
  const amounts = marks.map(mark)
  const left = Math.max(...amounts.map((amount) => amount.length)) * LETTER + 10
  const right = width - EDGE.right
  const band = Math.max(0, right - left) / places.length
  const x = (index: number) => left + (index + 0.5) * band
  const y = (value: number) =>
    EDGE.top + ((high - value) / (high - low)) * (height - EDGE.top - EDGE.bottom)
  const every = Math.ceil(places.length / Math.max(1, Math.floor((right - left) / 64)))

  function move(event: KeyboardEvent) {
    if (event.key === 'Escape') setChosen(null)
    const next = {
      ArrowLeft: (active ?? start) - 1,
      ArrowRight: active === null ? start : active + 1,
      Home: 0,
      End: last,
    }[event.key]
    if (next === undefined) return
    event.preventDefault()
    setChosen(Math.min(last, Math.max(0, next)))
  }

  function point(event: MouseEvent<SVGSVGElement>) {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left - left
    setChosen(Math.min(last, Math.max(0, Math.floor(at / band))))
  }

  return (
    <div className="chart" ref={ref} style={{ minHeight: least }}>
      {width > 0 && (
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={label}
          tabIndex={0}
          onKeyDown={move}
          onBlur={() => setChosen(null)}
          onMouseMove={point}
          onMouseLeave={() => setChosen(null)}
        >
          {marks.map((value, index) => (
            <g key={value}>
              <line
                x1={left}
                x2={right}
                y1={y(value)}
                y2={y(value)}
                className={value === 0 ? 'axis-zero' : 'axis-line'}
              />
              <text x={left - 8} y={y(value)} dy="0.32em" textAnchor="end" className="axis-text">
                {amounts[index]}
              </text>
            </g>
          ))}
          {active !== null && pointer === 'place' && (
            <rect
              x={left + active * band}
              y={EDGE.top}
              width={band}
              height={height - EDGE.top - EDGE.bottom}
              className="band-on"
            />
          )}
          {active !== null && pointer === 'line' && (
            <line
              x1={x(active)}
              x2={x(active)}
              y1={EDGE.top}
              y2={height - EDGE.bottom}
              className="axis-zero"
            />
          )}
          {children({ x, y, band, active })}
          {places.map(
            (key, index) =>
              (last - index) % every === 0 && (
                <text
                  key={key}
                  x={Math.min(x(index), width - LABEL / 2)}
                  y={height - 8}
                  textAnchor="middle"
                  className="axis-text"
                >
                  {below(index, every)}
                </text>
              ),
          )}
        </svg>
      )}
      <div
        className="chart-tip"
        role="status"
        hidden={active === null}
        style={
          active === null
            ? undefined
            : { left: Math.min(Math.max(x(active), 100), Math.max(100, width - 100)) }
        }
      >
        {active !== null && tip(active)}
      </div>
    </div>
  )
}
