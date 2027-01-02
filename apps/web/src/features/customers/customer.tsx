import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import type { Schemas } from '../../lib/api'
import { customers, SEGMENTS } from '../../lib/customers'
import { count, longDay, money, percent, plural } from '../../lib/format'
import { useScope } from '../../lib/scope'
import { OrdersPanel } from '../sales/orders'
import { segmentRule } from '../segments/compared'

type Detail = Schemas['CustomerDetail']

/** Everything known about one customer, up to the latest order in the data. */
export function CustomerPage() {
  const company = useCompany()
  const scope = useScope()
  const id = scope.params.get('id') ?? ''
  const customer = useQuery(customers.one(company.id, id))
  const { data } = customer
  return (
    <Page
      title={`Customer ${id}`}
      aside={<Link to={companyPath(company, '/customers')}>All customers</Link>}
    >
      {customer.isPending && <Loading />}
      {customer.isError && (
        <ErrorBox error={customer.error} retry={() => void customer.refetch()} />
      )}
      {data && (
        <>
          <Facts data={data} />
          {data.suggestion && (
            <Panel title="Suggestion">
              <div className="panel-body">
                <strong>{data.suggestion.title}</strong>
                <ul className="reasons soft">
                  {data.suggestion.because.map((fact) => (
                    <li key={fact}>{fact}</li>
                  ))}
                </ul>
              </div>
            </Panel>
          )}
          {data.subscriptions.length > 0 && <Plans rows={data.subscriptions} />}
          {data.orders > 0 && (
            <OrdersPanel scope={{ ...scope, query: { preset: 'all', customer: id } }} />
          )}
        </>
      )}
    </Page>
  )
}

function Facts({ data }: { data: Detail }) {
  const company = useCompany()
  const { scores, gap, risk } = data
  const sales = `/sales?period=all&customer=${encodeURIComponent(data.customer_id)}`
  const foreign = data.orders_in_other_currencies
  const none = foreign > 0 ? `None in ${data.currency}` : 'None'
  const facts: [string, ReactNode, ReactNode?][] = [
    [
      'Segment',
      scores ? SEGMENTS[scores.segment] : 'Not available',
      scores ? segmentRule(scores.segment, scores.limits, data.currency) : data.no_scores_reason,
    ],
    [
      'Revenue so far',
      data.revenue === null ? (
        none
      ) : (
        <Link to={companyPath(company, sales)}>{money(data.revenue, data.currency)}</Link>
      ),
      [
        data.orders > 0 && `From ${plural(data.orders, 'order', 'orders')}, after returns`,
        foreign > 0 && `${plural(foreign, 'order in another currency is', 'orders in another currency are')} left out`,
      ]
        .filter(Boolean)
        .join('. '),
    ],
    ['Purchases', count(data.purchases)],
    [
      'Last purchase',
      data.last_purchase ? longDay(data.last_purchase) : none,
      gap &&
        `${plural(gap.quiet_days, 'day', 'days')} before your latest order. Usual gap: ${plural(gap.usual_gap, 'day', 'days')}`,
    ],
    ['First purchase', data.first_purchase ? longDay(data.first_purchase) : none],
    ['Region', data.region ?? 'Not recorded'],
    ['Signed up', data.signup_date ? longDay(data.signup_date) : 'Not recorded'],
    ['Segment in your file', data.segment_in_file ?? 'Not recorded'],
  ]
  if (risk) {
    facts.splice(1, 0, [
      'May cancel',
      percent(risk.chance, 0),
      `Estimated chance within ${risk.horizon_days} days`,
    ])
  }
  return (
    <dl className="panel facts">
      {facts.map(([label, value, note]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>
            {value}
            {note && <span className="cell-note">{note}</span>}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function Plans({ rows }: { rows: Detail['subscriptions'] }) {
  return (
    <Panel title="Subscriptions">
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Plan</th>
              <th scope="col">Started</th>
              <th scope="col">Ends</th>
              <th scope="col" className="number">
                Price
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.start_date} ${row.end_date} ${row.plan}`}>
                <th scope="row">{row.plan ?? 'Not recorded'}</th>
                <td className="date">{longDay(row.start_date)}</td>
                <td className="date">{row.end_date ? longDay(row.end_date) : 'No end date'}</td>
                <td className="number">
                  {row.price === null ? 'Not recorded' : money(row.price, row.currency)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}
