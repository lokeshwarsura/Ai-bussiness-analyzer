import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { companyPath, customerPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import { count, longDay, money, orderTitle } from '../../lib/format'
import type { Schemas } from '../../lib/api'
import { metrics } from '../../lib/metrics'

type CostProps = { line: Schemas['LineOut']; currency: string }

function Cost({ line, currency }: CostProps) {
  if (line.unit_cost) return <>{money(line.unit_cost, currency)} each</>
  if (line.total_cost) return <>{money(line.total_cost, currency)} for the line</>
  return <>Not recorded</>
}

/** One order, each line with the file and row it came from. */
export function OrderPage() {
  const company = useCompany()
  const [params] = useSearchParams()
  const id = params.get('id') ?? ''
  const order = useQuery(metrics.order(company.id, id))
  const back = <Link to={companyPath(company, '/sales')}>All sales</Link>

  if (order.isPending) {
    return (
      <Page title={orderTitle(id)} aside={back}>
        <Loading />
      </Page>
    )
  }
  if (order.isError) {
    return (
      <Page title={orderTitle(id)} aside={back}>
        <ErrorBox error={order.error} retry={() => void order.refetch()} />
      </Page>
    )
  }
  const { data } = order
  const facts = [
    ['Date', longDay(data.order_date)],
    ['Revenue', money(data.revenue, data.currency)],
    [
      'Customer',
      data.customer_id && (
        <Link to={customerPath(company, data.customer_id)}>{data.customer_id}</Link>
      ),
    ],
    ['Region', data.region],
    ['Channel', data.channel],
    ['Campaign', data.campaign],
    // Few files have these, so an order without them does not say so.
    ...([
      ['Salesperson', data.salesperson],
      ['Payment method', data.payment_method],
      ['Customer type', data.customer_type],
    ] as const).flatMap(([label, values]) =>
      values.length > 0 ? [[label, values.join(', ')] as const] : [],
    ),
    ...(data.cancelled_on ? [['Cancelled on', longDay(data.cancelled_on)] as const] : []),
  ] as const
  const left = data.lines.filter((line) => !line.counts).length
  return (
    <Page title={orderTitle(data.order_id)} aside={back}>
      <dl className="panel facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value ?? 'Not recorded'}</dd>
          </div>
        ))}
      </dl>
      {left > 0 && (
        <div className="notice notice-warn">
          <p>
            {left === data.lines.length
              ? 'This order does not count as a sale, so no figure includes it.'
              : 'Some lines do not count as sales, so no figure includes them.'}
          </p>
        </div>
      )}
      {data.whole && (
        <div className="notice">
          <p>
            This order was uploaded without its products, so its quantity and cost are not known.
          </p>
        </div>
      )}
      <Panel title={data.whole ? 'The row in your file' : 'Lines'}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {!data.whole && (
                  <>
                    <th scope="col">Product</th>
                    <th scope="col" className="number">
                      Quantity
                    </th>
                    <th scope="col" className="number">
                      Cost
                    </th>
                  </>
                )}
                <th scope="col" className="number">
                  Discount
                </th>
                <th scope="col" className="number">
                  Amount
                </th>
                <th scope="col">Where it came from</th>
              </tr>
            </thead>
            <tbody>
              {data.lines.map((line) => (
                <tr key={`${line.upload_id} ${line.row_number}`}>
                  {!data.whole && (
                    <>
                      <th scope="row">
                        {line.product_name ?? line.product ?? line.category ?? 'Not recorded'}
                        {line.product_name && <span className="cell-note">{line.product}</span>}
                        {line.category && (line.product_name ?? line.product) && (
                          <span className="cell-note">{line.category}</span>
                        )}
                      </th>
                      <td className="number">{line.quantity && count(line.quantity)}</td>
                      <td className="number">
                        <Cost line={line} currency={data.currency} />
                        {line.cost_from && (
                          <span className="cell-note">
                            From{' '}
                            <Link to={companyPath(company, `/data/uploads/${line.cost_from.id}`)}>
                              {line.cost_from.filename}
                            </Link>
                          </span>
                        )}
                      </td>
                    </>
                  )}
                  <td className="number">
                    {line.discount ? money(line.discount, data.currency) : 'Not recorded'}
                  </td>
                  <td className="number">
                    {line.amount ? money(line.amount, data.currency) : 'Not recorded'}
                    {!line.counts && (
                      <span className="cell-note">Left out: {line.status ?? 'cancelled'}</span>
                    )}
                  </td>
                  <td>
                    <Link to={companyPath(company, `/data/uploads/${line.upload_id}`)}>
                      {line.filename}
                    </Link>
                    <span className="cell-note">
                      Row {line.row_number}, import {line.version}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </Page>
  )
}
