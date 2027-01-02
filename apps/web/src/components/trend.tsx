import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../app/company'
import type { Schemas } from '../lib/api'
import { curve } from '../lib/curve'
import {
  count,
  days,
  longDay,
  longMonth,
  money,
  monthYear,
  plural,
  range,
  shortDay,
  shortMoney,
} from '../lib/format'
import { metrics } from '../lib/metrics'
import type { Grain } from '../lib/metrics'
import { filterName, FILTERS } from '../lib/scope'
import type { Scope } from '../lib/scope'
import { Button, ErrorBox, Loading } from './basics'
import { Plot } from './plot'
import { WeekByWeek } from './weeks'

type OverTime = Schemas['OverTime']
type Bucket = OverTime['buckets'][number]

const GRAINS: Record<Grain, string> = { day: 'Day', week: 'Week', month: 'Month' }
/** Fewer than this are bars: two totals make no line. */
const LINE = 4

function name(bucket: Bucket, grain: Grain) {
  if (grain === 'day') return longDay(bucket.start)
  if (grain === 'month' && !bucket.partial) return monthYear(bucket.start)
  return range(bucket.start, bucket.end)
}

/** What the panel asks for, so that a screen can ask for it early. */
export function trendOf(company: string, { query, params }: Pick<Scope, 'query' | 'params'>) {
  const wanted = params.get('grain') ?? ''
  const grain = wanted in GRAINS ? { grain: wanted as Grain } : {}
  return metrics.overTime(company, { ...query, ...grain })
}

type PanelProps = {
  scope: Scope
  /** What is expected next, for a screen that has it. */
  forecast?: Schemas['Forecast']
}

/** Revenue over time. While only some sales are shown, all sales stand behind them. */
export function TrendPanel({ scope, forecast }: PanelProps) {
  const company = useCompany()
  const { period, filters, params } = scope
  const chosen = FILTERS.flatMap((name) => filters[name] ?? [])
  const trend = useQuery(trendOf(company.id, scope))
  const all = useQuery({
    ...trendOf(company.id, { query: period, params }),
    enabled: chosen.length > 0,
  })
  const id = useId()
  const [asTable, setAsTable] = useState(false)
  const [ahead, setAhead] = useState(false)
  const { data } = trend
  const drawn = data && data.buckets.length > 0
  // The forecast is about all sales, by week.
  const next = drawn && chosen.length === 0 && forecast?.total ? forecast : undefined
  const showNext = ahead && next
  const title = showNext ? 'sold and expected' : drawn ? `by ${data.grain}` : 'over time'
  return (
    <section className="panel trend" aria-labelledby={id}>
      <header className="panel-head">
        <h2 id={id}>Revenue {title}</h2>
        {drawn && (
          <div className="panel-tools">
            {!showNext && data.grains && data.grains.length > 1 && (
              <div className="choices" role="group" aria-label="Group by">
                {data.grains.map((item) => (
                  <button
                    key={item}
                    type="button"
                    aria-pressed={item === data.grain}
                    onClick={() => scope.change({ grain: item })}
                  >
                    {GRAINS[item]}
                  </button>
                ))}
              </div>
            )}
            {next && (
              <label className="inline-field">
                <input
                  type="checkbox"
                  checked={ahead}
                  onChange={(event) => setAhead(event.target.checked)}
                />
                With forecast
              </label>
            )}
            {!showNext && (
              <Button look="quiet" onClick={() => setAsTable(!asTable)}>
                {asTable ? 'Show as chart' : 'Show as table'}
              </Button>
            )}
          </div>
        )}
      </header>
      <div className={trend.isPlaceholderData ? 'panel-body old' : 'panel-body'}>
        {trend.isPending && <Loading shape="chart" />}
        {trend.isError && <ErrorBox error={trend.error} retry={() => void trend.refetch()} />}
        {data && !drawn && <p className="soft">There are no orders in this period to draw.</p>}
        {showNext && (
          <WeekByWeek sold={next.history} expected={next.weeks} currency={next.currency} />
        )}
        {drawn && !showNext && (
          <Trend
            data={data}
            asTable={asTable}
            part={chosen.length === 1 ? filterName(chosen[0]!) : 'The chosen sales'}
            all={chosen.length > 0 ? all.data : undefined}
          />
        )}
      </div>
    </section>
  )
}

/** The highest and the lowest of at least three. The first and last are often not full,
 * and a part of a month is no weak month. */
function extremes(buckets: Bucket[]) {
  const full = buckets.filter((bucket) => !bucket.partial)
  const [first, ...rest] = full
  if (!first || full.length < 3) return null
  const pick = (better: (a: number, b: number) => boolean) =>
    rest.reduce((best, item) => (better(Number(item.revenue), Number(best.revenue)) ? item : best), first)
  const best = pick((a, b) => a > b)
  const weakest = pick((a, b) => a < b)
  return best === weakest ? null : { best, weakest }
}

type TrendProps = {
  data: OverTime
  asTable: boolean
  /** What `data` is about when it is only a part of `all`. */
  part: string
  all: OverTime | undefined
}

function Trend({ data, asTable, part, all }: TrendProps) {
  const grain = data.grain ?? 'month'
  const hasPartial = data.buckets.some((bucket) => bucket.partial)
  const found = extremes(data.buckets)
  const long = (bucket: Bucket) => (grain === 'month' ? longMonth(bucket.start) : name(bucket, grain))
  const line = data.buckets.length >= LINE
  const Shape = asTable ? TrendTable : TrendChart
  return (
    <>
      {found && (
        <p className="soft">
          Best {grain === 'day' ? 'day' : `full ${grain}`}: {long(found.best)},{' '}
          {money(found.best.revenue, data.currency)}. Weakest: {long(found.weakest)},{' '}
          {money(found.weakest.revenue, data.currency)}.
        </p>
      )}
      {all && !asTable && (
        <ul className="legend-row">
          <li>
            <span className="key-bar" />
            {part}
          </li>
          <li>
            <span className="key-bar key-all" />
            All sales
          </li>
        </ul>
      )}
      <Shape data={data} grain={grain} all={all} />
      {(hasPartial || data.whole_orders > 0) && (
        <p className="trend-foot soft">
          {hasPartial &&
            !asTable &&
            `${line ? 'Hollow points' : 'Striped bars'} cover only part of their ${grain}. `}
          {data.whole_orders > 0 &&
            `${plural(data.whole_orders, 'order was', 'orders were')} uploaded without products and left out.`}
        </p>
      )}
    </>
  )
}

type ShapeProps = { data: OverTime; grain: Grain; all: OverTime | undefined }

/** The same days of all sales. */
const allOf = (all: OverTime | undefined, { start }: Bucket) =>
  all?.buckets.find((bucket) => bucket.start === start)

function TrendChart({ data, grain, all }: ShapeProps) {
  const id = useId()
  const { buckets, currency } = data
  // Positions on screen are the only place a figure becomes a float.
  const values = buckets.map((bucket) => Number(bucket.revenue))
  const behind = all && buckets.map((bucket) => Number(allOf(all, bucket)?.revenue ?? 0))
  const line = buckets.length >= LINE
  return (
    <Plot
      label={`Revenue by ${grain}. Use the arrow keys to read each one.`}
      values={[...values, ...(behind ?? [])]}
      mark={(value) => shortMoney(value, currency)}
      places={buckets.map((bucket) => bucket.start)}
      below={(index) => (grain === 'month' ? monthYear : shortDay)(buckets[index]!.start)}
      start={buckets.length - 1}
      pointer={line ? 'line' : 'place'}
      tip={(index) => {
        const current = buckets[index]!
        const whole = allOf(all, current)
        return (
          <>
            <strong>{money(current.revenue, currency)}</strong>
            {whole && <span>of {money(whole.revenue, currency)}</span>}
            <span>{name(current, grain)}</span>
            <span>
              {plural(current.orders, 'order', 'orders')}
              {current.partial && `, only ${plural(days(current.start, current.end), 'day', 'days')}`}
            </span>
          </>
        )
      }}
    >
      {({ x, y, band, active }) => {
        if (!line) {
          const wide = Math.min(44, band * 0.7)
          const bar = (index: number, amount: number) => {
            const height = Math.abs(y(amount) - y(0))
            const round = Math.min(4, height, wide / 2)
            return barPath(x(index) - wide / 2, Math.min(y(amount), y(0)), wide, height, round, amount < 0)
          }
          return (
            <>
              <Stripes id={`${id}-part`} />
              {behind?.map(
                (amount, index) =>
                  amount !== 0 && (
                    <path key={index} d={bar(index, amount)} className="bar-all" />
                  ),
              )}
              {values.map(
                (amount, index) =>
                  amount !== 0 && (
                    <path
                      key={index}
                      d={bar(index, amount)}
                      className={buckets[index]!.partial ? 'bar-partial' : 'bar'}
                      fill={buckets[index]!.partial ? `url(#${id}-part)` : undefined}
                    />
                  ),
              )}
            </>
          )
        }
        const points = (amounts: number[]) =>
          amounts.map((amount, index): [number, number] => [x(index), y(amount)])
        const stroke = (amounts: number[]) => {
          const all = points(amounts)
          return `M${all[0]!.join(',')}${curve(all).join('')}`
        }
        const area = (amounts: number[]) =>
          `${stroke(amounts)}L${x(amounts.length - 1)},${y(0)}L${x(0)},${y(0)}Z`
        return (
          <g className="plot-reveal">
            <linearGradient id={`${id}-sold`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" className="sold-top" />
              <stop offset="1" className="sold-bottom" />
            </linearGradient>
            {behind && <path d={area(behind)} className="area-all" />}
            <path d={area(values)} fill={`url(#${id}-sold)`} />
            <path d={stroke(values)} className="line-sold" />
            {points(values).map(([left, top], index) => {
              const { partial, start } = buckets[index]!
              if (!partial && index !== active) return null
              return (
                <circle
                  key={start}
                  cx={left}
                  cy={top}
                  r={index === active ? 5 : 4}
                  className={partial ? 'chart-dot chart-dot-part' : 'chart-dot'}
                />
              )
            })}
          </g>
        )
      }}
    </Plot>
  )
}

const Stripes = ({ id }: { id: string }) => (
  <pattern
    id={id}
    width="6"
    height="6"
    patternUnits="userSpaceOnUse"
    patternTransform="rotate(45)"
  >
    <rect width="6" height="6" className="bar-partial-ground" />
    <rect width="2.5" height="6" className="bar-partial-line" />
  </pattern>
)

/** Rounded at the value end, square on the zero line. */
function barPath(x: number, y: number, w: number, h: number, r: number, down: boolean) {
  return down
    ? `M${x},${y}h${w}v${h - r}q0,${r} ${-r},${r}h${2 * r - w}q${-r},0 ${-r},${-r}z`
    : `M${x},${y + h}v${r - h}q0,${-r} ${r},${-r}h${w - 2 * r}q${r},0 ${r},${r}v${h - r}z`
}

function TrendTable({ data, grain, all }: ShapeProps) {
  return (
    <div className="table-wrap table-tall">
      <table>
        <thead>
          <tr>
            <th scope="col">Dates</th>
            <th scope="col" className="number">
              Revenue
            </th>
            {all && (
              <th scope="col" className="number">
                All sales
              </th>
            )}
            <th scope="col" className="number">
              Orders
            </th>
          </tr>
        </thead>
        <tbody>
          {data.buckets.map((bucket) => (
            <tr key={bucket.start}>
              <th scope="row">{name(bucket, grain)}</th>
              <td className="number">{money(bucket.revenue, data.currency)}</td>
              {all && (
                <td className="number">{money(allOf(all, bucket)?.revenue ?? '0', data.currency)}</td>
              )}
              <td className="number">{count(bucket.orders)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
