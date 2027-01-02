import type { ReactNode } from 'react'
import { count } from '../lib/format'
import { Plot } from './plot'

export type Part = {
  key: string
  name: string
  /** A chart colour from tokens.css, such as `--sold`. */
  colour: string
  values: number[]
}

type Props = {
  label: string
  places: string[]
  /** From the bottom up. Each has a value for every place. */
  parts: Part[]
  mark?: (value: number) => string
  below: (index: number, every: number) => string
  /** What the card says where somebody points. Otherwise the number of each part. */
  tip?: (index: number) => ReactNode
  heading?: (index: number) => string
  least?: number
}

const GAP = 2 // between two parts that lie on each other

/** Columns over time or over equal steps, made of one part or of several. */
export function Columns(props: Props) {
  const { label, places, parts, mark = count, below, tip, heading, least } = props
  const before = (part: number, index: number) =>
    parts.slice(0, part).reduce((sum, item) => sum + item.values[index]!, 0)
  const highest = Math.max(...places.map((_, index) => before(parts.length, index)))
  const last = (index: number) => parts.findLastIndex((part) => part.values[index]! > 0)
  return (
    <>
      {parts.length > 1 && (
        <ul className="legend-row">
          {parts.map((part) => (
            <li key={part.key}>
              <span
                className="key-bar"
                style={{ background: `var(${part.colour})` }}
                aria-hidden="true"
              />
              {part.name}
            </li>
          ))}
        </ul>
      )}
      <Plot
        label={`${label}. Use the arrow keys to read each one.`}
        least={least}
        values={[0, highest]}
        mark={mark}
        places={places}
        below={below}
        start={places.length - 1}
        pointer="place"
        tip={(index) =>
          tip?.(index) ?? (
            <>
              <strong>{heading?.(index)}</strong>
              {parts.toReversed().map((part) => (
                <span key={part.key}>
                  {part.name}: {mark(part.values[index]!)}
                </span>
              ))}
            </>
          )
        }
      >
        {({ x, y, band }) =>
          parts.map((part, level) =>
            part.values.map((value, index) => {
              if (value <= 0) return null
              const bottom = y(before(level, index)) - (level > 0 ? GAP : 0)
              const height = Math.max(1, bottom - y(before(level, index) + value))
              const wide = Math.min(44, band * 0.7)
              const round = level === last(index) ? Math.min(4, height, wide / 2) : 0
              return (
                <path
                  key={`${part.key} ${places[index]}`}
                  className="column-part"
                  style={{ fill: `var(${part.colour})` }}
                  d={`M${x(index) - wide / 2},${bottom}v${round - height}q0,${-round} ${round},${-round}h${wide - 2 * round}q${round},0 ${round},${round}v${height - round}z`}
                />
              )
            }),
          )
        }
      </Plot>
    </>
  )
}
