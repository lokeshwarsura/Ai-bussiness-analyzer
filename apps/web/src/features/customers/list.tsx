import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { customerPath, useCompany } from '../../app/company'
import { Reason, Search } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { CUSTOMER_SORTS, customers, SEGMENTS } from '../../lib/customers'
import type { CustomerSort, SegmentKey } from '../../lib/customers'
import { count, longDay, money } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const SIZE = 10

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
                <th scope="col">Segment</th>
                <th scope="col">First purchase</th>
                <th scope="col">Last purchase</th>
                <th scope="col" className="number">
                  Purchases
                </th>
                <th scope="col" className="number">
                  Revenue
                </th>
              </tr>
            </thead>
            <tbody>
              {data.customers.map((row) => (
                <tr key={row.customer_id}>
                  <th scope="row">
                    <Link to={customerPath(company, row.customer_id)}>{row.customer_id}</Link>
                  </th>
                  <td>
                    {row.segment ? (
                      SEGMENTS[row.segment]
                    ) : (
                      <span className="soft">Not available</span>
                    )}
                  </td>
                  <td className="date">{longDay(row.first_purchase)}</td>
                  <td className="date">{longDay(row.last_purchase)}</td>
                  <td className="number">{count(row.purchases)}</td>
                  <td className="number">{money(row.revenue, data.currency)}</td>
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
