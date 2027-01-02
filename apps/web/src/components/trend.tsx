import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import type { Schemas } from '../lib/api'
import {
  count,
  days,
  longDay,
  money,
  monthYear,
  plural,
  range,
  shortDay,
  shortMoney,
} from '../lib/format'
import { metrics } from '../lib/metrics'
import type { MetricQuery } from '../lib/scope'
import { ticks } from '../lib/ticks'
import { Button, ErrorBox, Loading } from './basics'

type OverTime = Schemas['OverTime']
type Bucket = OverTime['buckets'][number]
type Grain = NonNullable<OverTime['grain']>

const HEIGHT = 260
const EDGE = { top: 12, right: 4, bottom: 28, left: 64 }
const LABEL = 42 // room for the widest date under a bar

function name(bucket: Bucket, grain: Grain) {
  if (grain === 'day') return longDay(bucket.start)
  if (grain === 'month' && !bucket.partial) return monthYear(bucket.start)
  return range(bucket.start, bucket.end)
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const element = ref.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

export function TrendPanel({ company, query }: { company: string; query: MetricQuery }) {
  const trend = useQuery(metrics.overTime(company, query))
  if (trend.isPending) return <Loading lines={5} />
  if (trend.isError) {
    return <ErrorBox error={trend.error} retry={() => void trend.refetch()} />
  }
  if (trend.data.buckets.length === 0) {
    return <p className="soft">There are no orders in this period to draw.</p>
  }
  return (
    <div className={trend.isPlaceholderData ? 'old' : undefined}>
      <Trend data={trend.data} />
    </div>
  )
}

/** Revenue over time. Bars, because each one is a total for its own days. */
export function Trend({ data }: { data: OverTime }) {
  const [asTable, setAsTable] = useState(false)
  const grain = data.grain ?? 'month'
  const hasPartial = data.buckets.some((bucket) => bucket.partial)
  return (
    <div className="trend">
      {asTable ? <TrendTable data={data} grain={grain} /> : <TrendChart data={data} grain={grain} />}
      <div className="trend-foot">
        <p className="soft">
          Revenue by {grain}.{hasPartial && ` Striped bars cover only part of their ${grain}.`}
        </p>
        <Button look="quiet" onClick={() => setAsTable(!asTable)}>
          {asTable ? 'Show as chart' : 'Show as table'}
        </Button>
      </div>
    </div>
  )
}

function TrendChart({ data, grain }: { data: OverTime; grain: Grain }) {
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const { buckets, currency } = data

  // Positions on screen are the only place a figure becomes a float.
  const values = buckets.map((bucket) => Number(bucket.revenue))
  const marks = ticks(Math.min(...values), Math.max(...values))
  const low = marks[0]!
  const high = marks.at(-1)!
  const inner = Math.max(0, width - EDGE.left - EDGE.right)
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
          {marks.map((mark) => (
            <g key={mark}>
              <line
                x1={EDGE.left}
                x2={width - EDGE.right}
                y1={y(mark)}
                y2={y(mark)}
                className={mark === 0 ? 'axis-zero' : 'axis-line'}
              />
              <text x={EDGE.left - 8} y={y(mark)} dy="0.32em" textAnchor="end" className="axis-text">
                {shortMoney(mark, currency)}
              </text>
            </g>
          ))}
          {buckets.map((bucket, index) => {
            const value = values[index]!
            const x = EDGE.left + index * band
            const top = Math.min(y(value), y(0))
            const height = Math.abs(y(value) - y(0))
            const round = Math.min(3, height, bar / 2)
            return (
              <g key={bucket.start} onMouseEnter={() => setActive(index)}>
                <rect
                  x={x}
                  y={EDGE.top}
                  width={band}
                  height={HEIGHT - EDGE.top - EDGE.bottom}
                  className={index === active ? 'band band-on' : 'band'}
                />
                {height > 0 && (
                  <path
                    d={barPath(x + (band - bar) / 2, top, bar, height, round, value < 0)}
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
            : { left: Math.min(Math.max(EDGE.left + (active + 0.5) * band, 100), width - 100) }
        }
      >
        {current && (
          <>
            <strong>{money(current.revenue, currency)}</strong>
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

function TrendTable({ data, grain }: { data: OverTime; grain: Grain }) {
  return (
    <div className="table-wrap table-tall">
      <table>
        <thead>
          <tr>
            <th scope="col">Dates</th>
            <th scope="col" className="number">
              Revenue
            </th>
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
              <td className="number">{count(bucket.orders)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
