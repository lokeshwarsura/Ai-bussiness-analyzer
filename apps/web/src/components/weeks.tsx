import { useState } from 'react'
import type { Schemas } from '../lib/api'
import { curve } from '../lib/curve'
import { longDay, money, monthYear, plural, range, roughly, shortDay, shortMoney } from '../lib/format'
import { Button } from './basics'
import { Plot } from './plot'

type Sold = Schemas['SoldWeek']
type Expected = Schemas['ExpectedWeek']
type Props = { sold: Sold[]; expected: Expected[]; currency: string }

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

type Point = [x: number, y: number]

const path = (points: Point[]) => `M${points[0]!.join(',')}${curve(points).join('')}`

function WeekChart({ sold, expected, currency }: Props) {
  const weeks = [...sold, ...expected]
  const first = sold.length // the first week that is not known yet

  // Positions on screen are the only place an amount becomes a float.
  const past = sold.map((week) => Number(week.revenue))
  const ahead = expected.map((week) => Number(week.expected))
  const lows = expected.map((week) => Number(week.low))
  const highs = expected.map((week) => Number(week.high))
  // Both start at the last week that is known.
  const known = past.at(-1)!
  const all = [...past, ...ahead]
  return (
    <Plot
      label="Revenue by week, sold and expected. Use the arrow keys to read each week."
      least={300}
      values={[...past, ...lows, ...highs]}
      mark={(value) => shortMoney(value, currency)}
      places={weeks.map((week) => week.start)}
      // Five weeks apart is always another month.
      below={(index, every) =>
        every >= 5 ? monthYear(weeks[index]!.start) : shortDay(weeks[index]!.start)
      }
      start={first}
      pointer="line"
      tip={(index) => <Week week={weeks[index]!} currency={currency} />}
    >
      {({ x, y, active }) => {
        const from = (start: number, values: number[]) =>
          values.map((value, index): Point => [x(start + index), y(value)])
        const edge = (values: number[]) => from(first - 1, [known, ...values])
        return (
          <g className="plot-reveal">
            <path
              d={`M${edge(highs).join('L')}L${edge(lows).reverse().join('L')}Z`}
              className="range-area"
            />
            <path d={path(from(0, past))} className="line-sold" />
            <path d={path(edge(ahead))} className="line-expected" />
            {active !== null && (
              <circle
                cx={x(active)}
                cy={y(all[active]!)}
                r={5}
                className={active < first ? 'chart-dot' : 'chart-dot chart-dot-expected'}
              />
            )}
          </g>
        )
      }}
    </Plot>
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
