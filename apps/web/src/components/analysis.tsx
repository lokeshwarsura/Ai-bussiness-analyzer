import { useState } from 'react'
import type { ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../app/company'
import { analyses } from '../lib/analyses'
import type { AnalysisKind } from '../lib/analyses'
import type { Schemas } from '../lib/api'
import { percent } from '../lib/format'
import { Button, Field, Problem } from './basics'
import { WorkingProvider } from './working'

type WorkingProps = { orders?: (period: Schemas['PeriodOut']) => string; children: ReactNode }

/** Figures inside explain themselves with links into this company. `orders` is
 * left out when they do not come from orders. */
export function CompanyWorking({ orders, children }: WorkingProps) {
  const company = useCompany()
  return (
    <WorkingProvider
      ordersLink={orders && ((period) => companyPath(company, orders(period)))}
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

type StateProps = {
  kind: AnalysisKind
  data: { state: Schemas['Started']['state']; reason: string | null; needs_upload: string | null }
}

/** The same for an analysis that runs after an import: it can also be waiting,
 * have failed, or never have run for data from before it existed. */
export function RunState({ kind, data }: StateProps) {
  const company = useCompany()
  const queries = useQueryClient()
  const start = useMutation({
    mutationFn: () => analyses.start(company.id, kind),
    onSettled: () => queries.invalidateQueries({ queryKey: ['metrics', company.id, 'analyses'] }),
  })
  const idle = data.state === 'failed' || data.state === 'not_started'
  if (!data.reason) return null
  return (
    <div role={data.state === 'waiting' ? 'status' : undefined}>
      <Reason reason={data.reason} needs={data.needs_upload} />
      {idle && canImport(company) && (
        <div className="panel-body">
          <Button busy={start.isPending} onClick={() => start.mutate()}>
            {data.state === 'failed' ? 'Try again' : 'Work it out'}
          </Button>
          {start.isError && <Problem>{start.error.message}</Problem>}
        </div>
      )}
    </div>
  )
}

/** A share as a number, with a bar for comparing rows at a glance. The bar is
 * full at `of`, for shares that are all small. */
export function Share({ value, of = 1 }: { value: string | null; of?: number }) {
  const width = of > 0 ? Math.min(100, Math.max(0, (Number(value) / of) * 100)) : 0
  return (
    <>
      {value === null ? 'Not available' : percent(value)}
      <span className="share-track">
        <span className="share-bar" style={{ width: `${width}%` }} />
      </span>
    </>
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
