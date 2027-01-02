import { useState } from 'react'
import { Link } from 'react-router'
import { count, percent } from '../lib/format'

export type Slice = {
  key: string
  name: string
  number: number
  share: string
  /** Its place in the order of the part colours, the same wherever it is shown. */
  part: number
  to: string
}

type DonutProps = {
  slices: Slice[]
  /** What the slices add up to, in words. */
  of: string
}

const GAP = 0.6 // of a hundred, between two slices

/** Parts of a whole, each named with its number and share beside the ring. */
export function Donut({ slices, of }: DonutProps) {
  const [active, setActive] = useState<string | null>(null)
  const total = slices.reduce((sum, slice) => sum + slice.number, 0)
  const seen = slices.find((slice) => slice.key === active)
  const part = (number: number) => (total > 0 ? (number / total) * 100 : 0)
  const before = (index: number) =>
    part(slices.slice(0, index).reduce((sum, slice) => sum + slice.number, 0))
  const point = (key: string) => ({
    onMouseEnter: () => setActive(key),
    onMouseLeave: () => setActive(null),
  })
  return (
    <div className="donut-room">
      <div className="donut">
        {/* Everything the ring shows is in the list beside it. */}
        <div className="donut-ring" aria-hidden="true">
          <svg viewBox="0 0 120 120">
            {slices.map(({ key, number, part: colour }, index) => {
              const length = Math.max(0.4, part(number) - (slices.length > 1 ? GAP : 0))
              return (
                <circle
                  key={key}
                  cx="60"
                  cy="60"
                  r="49"
                  pathLength="100"
                  strokeDasharray={`${length} ${100 - length}`}
                  strokeDashoffset={-before(index)}
                  className={active !== null && active !== key ? 'slice slice-back' : 'slice'}
                  style={{ stroke: `var(--part-${colour})` }}
                  {...point(key)}
                />
              )
            })}
          </svg>
          <p className="donut-middle">
            <strong>{count(seen?.number ?? total)}</strong>
            <span>{seen?.name ?? of}</span>
          </p>
        </div>
        <ul className="donut-names">
          {slices.map((slice) => (
            <li key={slice.key} {...point(slice.key)}>
              <span
                className="donut-key"
                style={{ background: `var(--part-${slice.part})` }}
                aria-hidden="true"
              />
              <Link to={slice.to}>{slice.name}</Link>{' '}
              <span className="donut-number">{count(slice.number)}</span>{' '}
              <span className="donut-share soft">{percent(slice.share)}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
