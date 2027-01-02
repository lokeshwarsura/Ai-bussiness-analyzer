import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { companyPath, customerPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import { count, longDay, money } from '../../lib/format'
import { metrics } from '../../lib/metrics'

/** One order, each line with the file and row it came from. */
export function OrderPage() {
  const company = useCompany()
  const [params] = useSearchParams()
  const id = params.get('id') ?? ''
  const order = useQuery(metrics.order(company.id, id))
  const back = <Link to={companyPath(company, '/sales')}>All sales</Link>

  if (order.isPending) {
    return (
      <Page title={`Order ${id}`} aside={back}>
        <Loading />
      </Page>
    )
  }
  if (order.isError) {
    return (
      <Page title={`Order ${id}`} aside={back}>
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
  ] as const
  return (
    <Page title={`Order ${data.order_id}`} aside={back}>
      <dl className="facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value ?? 'Not recorded'}</dd>
          </div>
        ))}
      </dl>
      <Panel title="Lines">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Product</th>
                <th scope="col" className="number">
                  Quantity
                </th>
                <th scope="col" className="number">
                  Unit cost
                </th>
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
                  <th scope="row">
                    {line.product_name ?? line.product ?? 'Not recorded'}
                    {line.product_name && <span className="cell-note">{line.product}</span>}
                  </th>
                  <td className="number">{count(line.quantity)}</td>
                  <td className="number">
                    {line.unit_cost ? money(line.unit_cost, data.currency) : 'Not recorded'}
                    {line.cost_from && (
                      <span className="cell-note">
                        From{' '}
                        <Link to={companyPath(company, `/data/uploads/${line.cost_from.id}`)}>
                          {line.cost_from.filename}
                        </Link>
                      </span>
                    )}
                  </td>
                  <td className="number">
                    {line.discount ? money(line.discount, data.currency) : 'Not recorded'}
                  </td>
                  <td className="number">{money(line.amount, data.currency)}</td>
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
