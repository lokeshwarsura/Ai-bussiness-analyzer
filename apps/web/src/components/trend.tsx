import { useId, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../app/company'
import type { Schemas } from '../lib/api'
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
import { filterName, FILTERS } from '../lib/scope'
import type { Scope } from '../lib/scope'
import { ticks } from '../lib/ticks'
import { useWidth } from '../lib/width'
import { Button, ErrorBox, Loading } from './basics'

type OverTime = Schemas['OverTime']
type Bucket = OverTime['buckets'][number]
type Grain = NonNullable<OverTime['grain']>

const HEIGHT = 260
const EDGE = { top: 12, right: 0, bottom: 28 }
const LABEL = 42 // room for the widest date under a bar
const LETTER = 7.2 // and for a letter beside the lines

function name(bucket: Bucket, grain: Grain) {
  if (grain === 'day') return longDay(bucket.start)
  if (grain === 'month' && !bucket.partial) return monthYear(bucket.start)
  return range(bucket.start, bucket.end)
}

/** Revenue over time. While only some sales are shown, all sales stand behind them. */
export function TrendPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const { period, filters, query } = scope
  const chosen = FILTERS.flatMap((name) => filters[name] ?? [])
  const trend = useQuery(metrics.overTime(company.id, query))
  const all = useQuery({
    ...metrics.overTime(company.id, period),
    enabled: chosen.length > 0,
  })
  const id = useId()
  const [asTable, setAsTable] = useState(false)
  const { data } = trend
  const drawn = data && data.buckets.length > 0
  return (
    <section className="trend" aria-labelledby={id}>
      <header className="panel-head">
        <h2 id={id}>Revenue {drawn ? `by ${data.grain}` : 'over time'}</h2>
        {drawn && (
          <Button look="quiet" onClick={() => setAsTable(!asTable)}>
            {asTable ? 'Show as chart' : 'Show as table'}
          </Button>
        )}
      </header>
      <div className={trend.isPlaceholderData ? 'panel-body old' : 'panel-body'}>
        {trend.isPending && <Loading shape="chart" />}
        {trend.isError && <ErrorBox error={trend.error} retry={() => void trend.refetch()} />}
        {data && !drawn && <p className="soft">There are no orders in this period to draw.</p>}
        {drawn && (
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

/** Bars, because each one is a total for its own days. */
function Trend({ data, asTable, part, all }: TrendProps) {
  const grain = data.grain ?? 'month'
  const hasPartial = data.buckets.some((bucket) => bucket.partial)
  const found = extremes(data.buckets)
  const long = (bucket: Bucket) => (grain === 'month' ? longMonth(bucket.start) : name(bucket, grain))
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
          {hasPartial && `Striped bars cover only part of their ${grain}. `}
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
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const { buckets, currency } = data

  // Positions on screen are the only place a figure becomes a float.
  const values = buckets.map((bucket) => Number(bucket.revenue))
  const behind = buckets.map((bucket) => Number(allOf(all, bucket)?.revenue ?? 0))
  const marks = ticks(Math.min(...values, ...behind), Math.max(...values, ...behind))
  const low = marks[0]!
  const high = marks.at(-1)!
  const amounts = marks.map((mark) => shortMoney(mark, currency))
  const left = Math.max(...amounts.map((amount) => amount.length)) * LETTER + 10
  const inner = Math.max(0, width - left - EDGE.right)
  const band = inner / buckets.length
  const bar = Math.min(44, Math.max(1.5, band - Math.max(2, band * 0.28)))
  const y = (value: number) =>
    EDGE.top + ((high - value) / (high - low)) * (HEIGHT - EDGE.top - EDGE.bottom)
  const every = Math.ceil(buckets.length / Math.max(1, Math.floor(inner / 64)))

  function move(event: KeyboardEvent) {
    if (event.key === 'Escape') setActive(null)
    const last = buckets.length - 1
    const now = active ?? last
    const next = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: 0, End: last }[event.key]
    if (next === undefined) return
    event.preventDefault()
    setActive(Math.min(last, Math.max(0, next)))
  }

  const current = active === null ? undefined : buckets[active]
  const whole = current && allOf(all, current)
  return (
    <div className="chart" ref={ref}>
      {width > 0 && (
        // Arrow keys move through the bars, and the live text below reads them out.
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={`Revenue by ${grain}. Use the arrow keys to read each one.`}
          tabIndex={0}
          onKeyDown={move}
          onBlur={() => setActive(null)}
          onMouseLeave={() => setActive(null)}
        >
          <defs>
            <pattern
              id="partial"
              width="6"
              height="6"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <rect width="6" height="6" className="bar-partial-ground" />
              <rect width="2.5" height="6" className="bar-partial-line" />
            </pattern>
          </defs>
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
          {buckets.map((bucket, index) => {
            const value = values[index]!
            const x = left + index * band
            const shape = (amount: number) => {
              const height = Math.abs(y(amount) - y(0))
              const top = Math.min(y(amount), y(0))
              const round = Math.min(3, height, bar / 2)
              return barPath(x + (band - bar) / 2, top, bar, height, round, amount < 0)
            }
            return (
              <g key={bucket.start} onMouseEnter={() => setActive(index)}>
                <rect
                  x={x}
                  y={EDGE.top}
                  width={band}
                  height={HEIGHT - EDGE.top - EDGE.bottom}
                  className={index === active ? 'band band-on' : 'band'}
                />
                {behind[index] !== 0 && <path d={shape(behind[index]!)} className="bar-all" />}
                {value !== 0 && (
                  <path
                    d={shape(value)}
                    className={bucket.partial ? 'bar bar-partial' : 'bar'}
                  />
                )}
                {(buckets.length - 1 - index) % every === 0 && (
                  <text
                    x={Math.min(x + band / 2, width - LABEL / 2)}
                    y={HEIGHT - 8}
                    textAnchor="middle"
                    className="axis-text"
                  >
                    {grain === 'month' ? monthYear(bucket.start) : shortDay(bucket.start)}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      )}
      <div
        className="chart-tip"
        role="status"
        hidden={!current}
        style={
          active === null
            ? undefined
            : { left: Math.min(Math.max(left + (active + 0.5) * band, 100), width - 100) }
        }
      >
        {current && (
          <>
            <strong>{money(current.revenue, currency)}</strong>
            {whole && <span>of {money(whole.revenue, currency)}</span>}
            <span>{name(current, grain)}</span>
            <span>
              {plural(current.orders, 'order', 'orders')}
              {current.partial && `, only ${plural(days(current.start, current.end), 'day', 'days')}`}
            </span>
          </>
        )}
      </div>
    </div>
  )
}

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
