import { useState } from 'react'
import type { KeyboardEvent, MouseEvent } from 'react'
import { Button } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { longDay, money, monthYear, plural, range, roughly, shortDay, shortMoney } from '../../lib/format'
import { ticks } from '../../lib/ticks'
import { useWidth } from '../../lib/width'

type Sold = Schemas['SoldWeek']
type Expected = Schemas['ExpectedWeek']
type Props = { sold: Sold[]; expected: Expected[]; currency: string }

const HEIGHT = 300
const EDGE = { top: 12, right: 8, bottom: 28 }
const LETTER = 7.2 // room for a letter beside the lines
/** A year and a quarter, so the same weeks of last year are in view. */
const RECENT = 65

export function WeekByWeek({ sold, expected, currency }: Props) {
  const [asTable, setAsTable] = useState(false)
  const recent = sold.slice(-RECENT)
  return (
    <div className="trend">
      {asTable ? (
        <WeekTable sold={sold} expected={expected} currency={currency} />
      ) : (
        <>
          <ul className="legend-row soft">
            <li>
              <Key className="line-sold" /> Sold
            </li>
            <li>
              <Key className="line-expected" /> Expected
            </li>
            <li>
              <span className="key-range" aria-hidden="true" /> Likely range
            </li>
          </ul>
          <WeekChart sold={recent} expected={expected} currency={currency} />
        </>
      )}
      <div className="trend-foot">
        <p className="soft">
          Revenue by week, Monday to Sunday.
          {!asTable &&
            recent.length < sold.length &&
            ` Shown from ${longDay(recent[0]!.start)}. The table has all ${plural(sold.length, 'week', 'weeks')}.`}
        </p>
        <Button look="quiet" onClick={() => setAsTable(!asTable)}>
          {asTable ? 'Show as chart' : 'Show as table'}
        </Button>
      </div>
    </div>
  )
}

const Key = ({ className }: { className: string }) => (
  <svg width="22" height="8" aria-hidden="true">
    <path d="M0,4H22" className={className} />
  </svg>
)

function WeekChart({ sold, expected, currency }: Props) {
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const weeks = [...sold, ...expected]
  const first = sold.length // the first week that is not known yet

  // Positions on screen are the only place an amount becomes a float.
  const past = sold.map((week) => Number(week.revenue))
  const ahead = expected.map((week) => Number(week.expected))
  const lows = expected.map((week) => Number(week.low))
  const highs = expected.map((week) => Number(week.high))
  const marks = ticks(Math.min(...past, ...lows), Math.max(...past, ...highs))
  const bottom = marks[0]!
  const top = marks.at(-1)!
  const amounts = marks.map((mark) => shortMoney(mark, currency))
  const left = Math.max(...amounts.map((amount) => amount.length)) * LETTER + 10
  const inner = Math.max(0, width - left - EDGE.right)
  const band = inner / weeks.length
  const x = (index: number) => left + (index + 0.5) * band
  const y = (value: number) =>
    EDGE.top + ((top - value) / (top - bottom)) * (HEIGHT - EDGE.top - EDGE.bottom)
  const line = (values: number[], from: number) =>
    values.map((value, index) => `${index ? 'L' : 'M'}${x(from + index)},${y(value)}`).join('')
  // Both start at the last week that is known.
  const known = past.at(-1)!
  const edge = (values: number[]) =>
    [known, ...values].map((value, index) => `${x(first - 1 + index)},${y(value)}`)
  const area = `M${edge(highs).join('L')}L${edge(lows).reverse().join('L')}Z`
  const every = Math.ceil(weeks.length / Math.max(1, Math.floor(inner / 64)))

  function move(event: KeyboardEvent) {
    if (event.key === 'Escape') setActive(null)
    const last = weeks.length - 1
    const next = {
      ArrowLeft: (active ?? first) - 1,
      ArrowRight: (active ?? first - 1) + 1,
      Home: 0,
      End: last,
    }[event.key]
    if (next === undefined) return
    event.preventDefault()
    setActive(Math.min(last, Math.max(0, next)))
  }

  function point(event: MouseEvent<SVGSVGElement>) {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left - left
    setActive(Math.min(weeks.length - 1, Math.max(0, Math.floor(at / band))))
  }

  // A new forecast can have fewer weeks than the one somebody was reading.
  const chosen = active !== null && active < weeks.length ? active : null
  const value = chosen === null ? 0 : [...past, ...ahead][chosen]!
  return (
    <div className="chart" ref={ref}>
      {width > 0 && (
        // Arrow keys move through the weeks, and the live text below reads them out.
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label="Revenue by week, sold and expected. Use the arrow keys to read each week."
          tabIndex={0}
          onKeyDown={move}
          onBlur={() => setActive(null)}
          onMouseMove={point}
          onMouseLeave={() => setActive(null)}
        >
          {marks.map((mark, index) => (
            <g key={mark}>
              <line
                x1={left}
                x2={width - EDGE.right}
                y1={y(mark)}
                y2={y(mark)}
                className={mark === 0 ? 'axis-zero' : 'axis-line'}
              />
              <text x={left - 8} y={y(mark)} dy="0.32em" textAnchor="end" className="axis-text">
                {amounts[index]}
              </text>
            </g>
          ))}
          {weeks.map(
            (week, index) =>
              (weeks.length - 1 - index) % every === 0 && (
                <text
                  key={week.start}
                  x={Math.min(x(index), width - 21)}
                  y={HEIGHT - 8}
                  textAnchor="middle"
                  className="axis-text"
                >
                  {/* Five weeks apart is always another month. */}
                  {every >= 5 ? monthYear(week.start) : shortDay(week.start)}
                </text>
              ),
          )}
          <path d={area} className="range-area" />
          <path d={line(past, 0)} className="line-sold" />
          <path d={line([known, ...ahead], first - 1)} className="line-expected" />
          {chosen !== null && (
            <>
              <line
                x1={x(chosen)}
                x2={x(chosen)}
                y1={EDGE.top}
                y2={HEIGHT - EDGE.bottom}
                className="axis-zero"
              />
              <circle cx={x(chosen)} cy={y(value)} r={5} className="chart-dot" />
            </>
          )}
        </svg>
      )}
      <div
        className="chart-tip"
        role="status"
        hidden={chosen === null}
        style={
          chosen === null
            ? undefined
            : { left: Math.min(Math.max(x(chosen), 100), Math.max(100, width - 100)) }
        }
      >
        {chosen !== null && <Week week={weeks[chosen]!} currency={currency} />}
      </div>
    </div>
  )
}

function Week({ week, currency }: { week: Sold | Expected; currency: string }) {
  return (
    <>
      {'revenue' in week ? (
        <strong>{money(week.revenue, currency)}</strong>
      ) : (
        <>
          <strong>About {roughly(week.expected, currency)}</strong>
          <span>
            Likely {roughly(week.low, currency)} to {roughly(week.high, currency)}
          </span>
        </>
      )}
      <span>{range(week.start, week.end)}</span>
    </>
  )
}

function WeekTable({ sold, expected, currency }: Props) {
  return (
    <div className="table-wrap table-tall">
      <table>
        <thead>
          <tr>
            <th scope="col">Week</th>
            <th scope="col" className="number">
              Revenue
            </th>
            <th scope="col">Basis</th>
          </tr>
        </thead>
        <tbody>
          {expected.toReversed().map((week) => (
            <tr key={week.start}>
              <th scope="row">{range(week.start, week.end)}</th>
              <td className="number">{roughly(week.expected, currency)}</td>
              <td>
                Expected, likely {roughly(week.low, currency)} to {roughly(week.high, currency)}
              </td>
            </tr>
          ))}
          {sold.toReversed().map((week) => (
            <tr key={week.start}>
              <th scope="row">{range(week.start, week.end)}</th>
              <td className="number">{money(week.revenue, currency)}</td>
              <td>Sold</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
