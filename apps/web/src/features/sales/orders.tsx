import { useEffect, useRef } from 'react'
import { useIsFetching, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation } from 'react-router'
import { companyPath, customerPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { count, longDay, money, orderName, plural } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import type { Scope } from '../../lib/scope'

const SIZE = 25

export function OrdersPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const sort = scope.params.get('sort') === 'largest' ? 'largest' : 'newest'
  const page = Math.max(1, Number(scope.params.get('page')) || 1)
  const orders = useQuery(
    metrics.orders(company.id, { ...scope.query, sort, limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = orders
  const everybody = !scope.query.customer

  // "See the orders behind it" lands here. The panels above grow as they load,
  // so wait for them before moving to this one.
  const { hash, key } = useLocation()
  const queries = useQueryClient()
  const loading = useIsFetching({ queryKey: ['metrics', company.id] })
  const arrival = useRef<string>(undefined)
  useEffect(() => {
    if (hash !== '#orders' || arrival.current === key) return
    // On the first run `loading` is still 0: it was read before any request
    // began. So ask again here; `loading` only says when to look.
    if (queries.isFetching({ queryKey: ['metrics', company.id] }) > 0) return
    arrival.current = key
    document.getElementById('orders')?.scrollIntoView()
  }, [hash, key, loading, queries, company.id])

  return (
    <Panel
      title={data ? plural(data.total, 'order', 'orders') : 'Orders'}
      anchor="orders"
      aside={
        <label className="inline-field">
          Sort by
          <select
            name="sort"
            value={sort}
            onChange={(event) => scope.change({ sort: event.target.value })}
          >
            <option value="newest">Newest</option>
            <option value="largest">Largest</option>
          </select>
        </label>
      }
    >
      {orders.isPending && <Loading shape="rows" lines={SIZE} />}
      {orders.isError && <ErrorBox error={orders.error} retry={() => void orders.refetch()} />}
      {data?.total === 0 && (
        <p className="panel-body soft">No orders match this period and these filters.</p>
      )}
      {data && data.orders.length > 0 && (
        <div className={orders.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Order</th>
                <th scope="col">Date</th>
                {everybody && <th scope="col">Customer</th>}
                <th scope="col">Region</th>
                <th scope="col">Channel</th>
                <th scope="col" className="number">
                  Lines
                </th>
                <th scope="col" className="number">
                  Revenue
                </th>
              </tr>
            </thead>
            <tbody>
              {data.orders.map((order) => (
                <tr key={order.order_id}>
                  <th scope="row">
                    <Link
                      to={companyPath(
                        company,
                        `/sales/order?id=${encodeURIComponent(order.order_id)}`,
                      )}
                    >
                      {orderName(order.order_id)}
                    </Link>
                  </th>
                  <td className="date">{longDay(order.order_date)}</td>
                  {everybody && (
                    <td>
                      {order.customer_id ? (
                        <Link to={customerPath(company, order.customer_id)}>
                          {order.customer_id}
                        </Link>
                      ) : (
                        <span className="soft">Not recorded</span>
                      )}
                    </td>
                  )}
                  <td>{order.region ?? <span className="soft">Not recorded</span>}</td>
                  <td>{order.channel ?? <span className="soft">Not recorded</span>}</td>
                  <td className="number">
                    {order.lines === null ? (
                      <span className="soft">Whole order</span>
                    ) : (
                      count(order.lines)
                    )}
                  </td>
                  <td className="number">{money(order.revenue, data.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label="Pages of orders"
          page={page}
          size={SIZE}
          total={data.total}
          turn={(next) => scope.change({ page: String(next) })}
        />
      )}
    </Panel>
  )
}
