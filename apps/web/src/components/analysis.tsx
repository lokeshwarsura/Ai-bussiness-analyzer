import { useState } from 'react'
import type { ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../app/company'
import { analyses } from '../lib/analyses'
import type { AnalysisKind } from '../lib/analyses'
import type { Figure, Schemas } from '../lib/api'
import { count, percent, plural } from '../lib/format'
import { Button, Field, Problem } from './basics'
import { WorkingProvider } from './working'

type WorkingProps = {
  orders?: (period: Schemas['PeriodOut'], figure?: Figure) => string
  children: ReactNode
}

/** Figures inside explain themselves with links into this company. `orders` is
 * left out when they do not come from orders. */
export function CompanyWorking({ orders, children }: WorkingProps) {
  const company = useCompany()
  return (
    <WorkingProvider
      ordersLink={orders && ((period, figure) => companyPath(company, orders(period, figure)))}
      uploadLink={(id) => companyPath(company, `/data/uploads/${id}`)}
      addLink={
        canImport(company)
          ? (dataset) => companyPath(company, `/data/new?dataset=${dataset}`)
          : undefined
      }
    >
      {children}
    </WorkingProvider>
  )
}

type ReasonProps = { reason: string | null; needs: string | null }

/** Why there is no result, and the file that would give one. */
export function Reason({ reason, needs }: ReasonProps) {
  const company = useCompany()
  if (!reason) return null
  return (
    <p className="panel-body soft">
      {reason}{' '}
      {needs && canImport(company) && (
        <Link to={companyPath(company, `/data/new?dataset=${needs}`)}>Add {needs}</Link>
      )}
    </p>
  )
}

/** How much a group sold. An order that came without products has no quantity. */
export function Quantity({ group }: { group: Schemas['GroupOut'] }) {
  if (group.quantity === null) return <span className="soft">Not available</span>
  return (
    <>
      {count(group.quantity)}
      {!group.quantity_complete && <span className="cell-note">Some orders have no quantity</span>}
    </>
  )
}

/** Above a table of products or categories, which cannot show such orders. */
export function WithoutProducts({ orders }: { orders: number }) {
  if (orders === 0) return null
  return (
    <p className="panel-body soft">
      {plural(orders, 'order was', 'orders were')} uploaded without products. They are not in this
      table, and the shares are of the other sales.
    </p>
  )
}

type StateProps = {
  kind: AnalysisKind
  data: { state: Schemas['Started']['state']; reason: string | null; needs_upload: string | null }
}

/** The same for an analysis that runs after an import: it can also be waiting,
 * have failed, or never have run for data from before it existed. */
export function RunState({ kind, data }: StateProps) {
  const company = useCompany()
  const idle = data.state === 'failed' || data.state === 'not_started'
  if (!data.reason) return null
  return (
    <div role={data.state === 'waiting' ? 'status' : undefined}>
      <Reason reason={data.reason} needs={data.needs_upload} />
      {idle && canImport(company) && (
        <div className="panel-body">
          <StartAnalysis kind={kind} again={data.state === 'failed'} />
        </div>
      )}
    </div>
  )
}

export function StartAnalysis({ kind, again }: { kind: AnalysisKind; again?: boolean }) {
  const company = useCompany()
  const queries = useQueryClient()
  const start = useMutation({
    mutationFn: () => analyses.start(company.id, kind),
    // Suggestions use the results too, so everything asks again.
    onSettled: () => queries.invalidateQueries({ queryKey: ['metrics', company.id] }),
  })
  return (
    <>
      <Button busy={start.isPending} onClick={() => start.mutate()}>
        {again ? 'Try again' : 'Work it out'}
      </Button>
      {start.isError && <Problem>{start.error.message}</Problem>}
    </>
  )
}

/** A share as a number, with a bar for comparing rows at a glance. The bar is
 * full at `of`, for shares that are all small. */
export function Share({ value, of = 1 }: { value: string | null; of?: number }) {
  const width = of > 0 ? Math.min(100, Math.max(0, (Number(value) / of) * 100)) : 0
  if (value === null) return 'Not available'
  return (
    <span className="share-line">
      <span>{percent(value)}</span>
      <span className="share-track">
        <span className="share-bar" style={{ width: `${width}%` }} />
      </span>
    </span>
  )
}

type SearchProps = { label: string; value: string; search: (text: string | null) => void }

/** Searches on Enter or the button, so half-typed text asks nothing. */
export function Search({ label, value, search }: SearchProps) {
  const [text, setText] = useState(value)
  // A cleared or shared address must also change what the field says. The form
  // stays the same one, so that whoever searches keeps their place in it.
  const [searched, setSearched] = useState(value)
  if (searched !== value) {
    setSearched(value)
    setText(value)
  }
  return (
    <form
      className="search"
      role="search"
      onSubmit={(event) => {
        event.preventDefault()
        search(text.trim() || null)
      }}
    >
      <Field label={label}>
        {(field) => (
          <input
            {...field}
            type="search"
            name="text"
            maxLength={200}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        )}
      </Field>
      <Button type="submit">Search</Button>
    </form>
  )
}
