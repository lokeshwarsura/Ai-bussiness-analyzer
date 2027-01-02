import { useContext } from 'react'
import type { ReactNode } from 'react'
import { CompanyContext } from '../app/company'
import type { Schemas } from '../lib/api'
import { count, longDay, range } from '../lib/format'
import { PRODUCT } from '../lib/product'
import { PRESETS } from '../lib/scope'
import type { Preset, Scope } from '../lib/scope'
import { Button, Field } from './basics'

type PageProps = {
  title: string
  /** What the screen is for, or what its figures are made of. */
  lead?: ReactNode
  aside?: ReactNode
  children: ReactNode
}

export function Page({ title, lead, aside, children }: PageProps) {
  const company = useContext(CompanyContext)
  return (
    <>
      <title>{company ? `${title}, ${company.name}` : `${title}, ${PRODUCT}`}</title>
      <div className="page-head">
        <div className="page-title">
          <h1>{title}</h1>
          {lead && <div className="page-sub">{lead}</div>}
        </div>
        {aside}
      </div>
      {children}
    </>
  )
}

type LoadingProps = { figures: number; className?: string; children?: ReactNode }

/** The place of a row of figures until they are here. */
export function LoadingFigures({ figures, className = 'strip', children }: LoadingProps) {
  return (
    <div className="panel" role="status">
      <span className="visually-hidden">Loading</span>
      <div className={className} aria-hidden="true">
        {Array.from({ length: figures }, (_, index) => (
          <div key={index} className="figure figure-loading">
            <span className="loading-line" />
            <span className="loading-line" />
          </div>
        ))}
      </div>
      {children}
    </div>
  )
}

type PeriodProps = {
  scope: Scope
  shown: Schemas['PeriodOut'] | null | undefined
  /** For a screen that counts everything up to the last day of the period. */
  upTo?: boolean
}

export function PeriodPicker({ scope, shown, upTo }: PeriodProps) {
  const { preset, start, end } = scope.period
  return (
    <div className="period">
      <Field label="Period" labelHidden>
        {(field) => (
          <select
            {...field}
            value={preset}
            onChange={(event) => {
              const next = event.target.value as Preset
              scope.change(
                next === 'custom'
                  ? { period: next, from: shown?.start ?? null, to: shown?.end ?? null }
                  : { period: next, from: null, to: null },
              )
            }}
          >
            {Object.entries(PRESETS).map(([value, label]) => (
              // Own dates start from the ones on screen, so there must be some.
              <option
                key={value}
                value={value}
                disabled={value === 'custom' && preset !== 'custom' && !shown}
              >
                {label}
              </option>
            ))}
          </select>
        )}
      </Field>
      {preset === 'custom' ? (
        <Dates key={`${start} ${end}`} scope={scope} />
      ) : (
        shown && (
          <p className="period-dates">
            {upTo ? `Everything up to ${longDay(shown.end)}` : range(shown.start, shown.end)}
          </p>
        )
      )}
    </div>
  )
}

/** Dates apply together, so half-typed ones never reach the figures. */
function Dates({ scope }: { scope: Scope }) {
  return (
    <form
      className="period-form"
      onSubmit={(event) => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        scope.change({ from: String(form.get('from')), to: String(form.get('to')) })
      }}
    >
      <Field label="From">
        {(field) => (
          <input {...field} type="date" name="from" required defaultValue={scope.period.start} />
        )}
      </Field>
      <Field label="To">
        {(field) => (
          <input {...field} type="date" name="to" required defaultValue={scope.period.end} />
        )}
      </Field>
      <Button type="submit">Show</Button>
    </form>
  )
}

type PagerProps = {
  label: string
  page: number
  size: number
  total: number
  turn: (page: number) => void
}

export function Pager({ label, page, size, total, turn }: PagerProps) {
  const last = Math.max(1, Math.ceil(total / size))
  // From an old address, or after rows were removed.
  if (page > last && total > 0) {
    return (
      <nav className="pager" aria-label={label}>
        <p>There is no page {count(page)}.</p>
        <Button onClick={() => turn(last)}>Go to the last page</Button>
      </nav>
    )
  }
  if (last === 1) return null
  const first = (page - 1) * size + 1
  return (
    <nav className="pager" aria-label={label}>
      <p>
        {count(first)} to {count(Math.min(total, page * size))} of {count(total)}
      </p>
      <Button disabled={page <= 1} onClick={() => turn(page - 1)}>
        Previous
      </Button>
      <Button disabled={page >= last} onClick={() => turn(page + 1)}>
        Next
      </Button>
    </nav>
  )
}
