import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { customerPath, useCompany } from '../../app/company'
import { Reason, Search } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Dropdown } from '../../components/dropdown'
import { Pager } from '../../components/page'
import type { Schemas } from '../../lib/api'
import { CUSTOMER_SORTS, customers, SEGMENTS } from '../../lib/customers'
import type { CustomerSort, SegmentKey } from '../../lib/customers'
import { count, longDay, money } from '../../lib/format'
import { preferences, usePreferences } from '../../lib/preferences'
import type { Scope } from '../../lib/scope'

const SIZE = 10

type Row = Schemas['CustomerOut']
type Column = {
  name: string
  look?: 'number' | 'date'
  cell: (row: Row, currency: string) => ReactNode
}

/** Everything beside the customer, which is always there. */
const COLUMNS: Record<string, Column> = {
  segment: {
    name: 'Segment',
    cell: ({ segment }) =>
      segment ? SEGMENTS[segment] : <span className="soft">Not available</span>,
  },
  first: { name: 'First purchase', look: 'date', cell: (row) => longDay(row.first_purchase) },
  last: { name: 'Last purchase', look: 'date', cell: (row) => longDay(row.last_purchase) },
  purchases: { name: 'Purchases', look: 'number', cell: (row) => count(row.purchases) },
  revenue: {
    name: 'Revenue',
    look: 'number',
    cell: (row, currency) => money(row.revenue, currency),
  },
}

function ColumnChoice({ hidden }: { hidden: string[] }) {
  return (
    <Dropdown label="Columns" className="button button-quiet" button="Columns">
      {() => (
        <div className="column-choice">
          {Object.entries(COLUMNS).map(([key, { name }]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={!hidden.includes(key)}
                onChange={({ target }) =>
                  preferences.set({
                    hidden: target.checked
                      ? hidden.filter((item) => item !== key)
                      : [...hidden, key],
                  })
                }
              />
              {name}
            </label>
          ))}
        </div>
      )}
    </Dropdown>
  )
}

type Props = { scope: Scope; chosen: SegmentKey | undefined }

export function CustomersPanel({ scope, chosen }: Props) {
  const company = useCompany()
  const { params, change } = scope
  const search = params.get('q') ?? ''
  const wanted = params.get('sort') ?? ''
  const sort = wanted in CUSTOMER_SORTS ? (wanted as CustomerSort) : 'revenue'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const list = useQuery(
    customers.list(company.id, {
      ...scope.period,
      ...(chosen && { segment: chosen }),
      ...(search && { search }),
      sort,
      limit: SIZE,
      offset: (page - 1) * SIZE,
    }),
  )
  // Below the minimum there are no segments to choose from.
  const segments = useQuery(customers.segments(company.id, scope.period))
  const { data } = list
  const { hidden } = usePreferences()
  const shown = Object.entries(COLUMNS).filter(([key]) => !hidden.includes(key))

  return (
    <Panel
      title={chosen ? `${SEGMENTS[chosen]} customers` : 'All customers'}
      aside={
        <div className="panel-tools">
          {(chosen || segments.data?.limits) && (
            <label className="inline-field">
              Segment
              <select
                name="segment"
                value={chosen ?? ''}
                onChange={(event) => change({ segment: event.target.value || null })}
              >
                <option value="">All</option>
                {Object.entries(SEGMENTS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="inline-field">
            Sort by
            <select
              name="sort"
              value={sort}
              onChange={(event) => change({ sort: event.target.value })}
            >
              {Object.entries(CUSTOMER_SORTS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <ColumnChoice hidden={hidden} />
        </div>
      }
    >
      <Search label="Find a customer" value={search} search={(q) => change({ q })} />
      {list.isPending && <Loading shape="rows" lines={SIZE} />}
      {list.isError && <ErrorBox error={list.error} retry={() => void list.refetch()} />}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && !data.reason && data.total === 0 && (
        <p className="panel-body soft">
          {!search && 'No customer is in this segment.'}
          {search && !chosen && `No customer ID contains "${search}".`}
          {search && chosen && (
            <>
              {`No customer ID in this segment contains "${search}". `}
              <button
                type="button"
                className="link-button"
                onClick={() => change({ segment: null })}
              >
                Search all customers
              </button>
            </>
          )}
        </p>
      )}
      {data && data.customers.length > 0 && (
        <div className={list.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Customer</th>
                {shown.map(([key, { name, look }]) => (
                  <th key={key} scope="col" className={look === 'number' ? look : undefined}>
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.customers.map((row) => (
                <tr key={row.customer_id}>
                  <th scope="row">
                    <Link to={customerPath(company, row.customer_id)}>{row.customer_id}</Link>
                  </th>
                  {shown.map(([key, { look, cell }]) => (
                    <td key={key} className={look}>
                      {cell(row, data.currency)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label="Pages of customers"
          page={page}
          size={SIZE}
          total={data.total}
          turn={(next) => change({ page: String(next) })}
        />
      )}
    </Panel>
  )
}
