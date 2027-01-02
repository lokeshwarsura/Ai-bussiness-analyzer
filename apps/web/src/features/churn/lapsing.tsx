import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { customerPath, useCompany } from '../../app/company'
import { Reason } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager, PeriodPicker } from '../../components/page'
import { HowItWorks } from '../../components/working'
import { customers } from '../../lib/customers'
import { count, longDay, money, plural } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const SIZE = 10
const TITLE = 'Away longer than usual'

export function LapsingPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const page = Math.max(1, Number(scope.params.get('late')) || 1)
  const lapsing = useQuery(
    customers.lapsing(company.id, { ...scope.period, limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = lapsing
  const left = data?.subscribers_left_out ?? 0
  return (
    <Panel
      title={TITLE}
      aside={
        <div className="panel-tools">
          {data && <HowItWorks label={TITLE} provenance={data.provenance} />}
          <PeriodPicker scope={scope} shown={data?.provenance.period} upTo />
        </div>
      }
    >
      {lapsing.isPending && <Loading shape="rows" lines={SIZE} />}
      {lapsing.isError && <ErrorBox error={lapsing.error} retry={() => void lapsing.refetch()} />}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && !data.reason && (
        <p className="panel-body soft">
          {data.total > 0 &&
            `${plural(data.total, 'customer has', 'customers have')} not bought for longer than their usual gap. So far they brought in ${money(data.revenue ?? '0', data.currency)}.`}
          {data.total > 0 &&
            left > 0 &&
            ` ${count(left)} more have a running subscription, so they are not listed.`}
          {data.total === 0 &&
            (left > 0
              ? `${plural(left, 'customer has', 'customers have')} not bought for longer than their usual gap, but they have a running subscription, so nobody is listed.`
              : 'Every customer is within their usual gap.')}
        </p>
      )}
      {data && data.customers.length > 0 && (
        <div className={lapsing.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Customer</th>
                <th scope="col">Why</th>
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
                  <td className="long-text">{row.why}</td>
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
          label={`Pages of ${TITLE.toLowerCase()}`}
          page={page}
          size={SIZE}
          total={data.total}
          turn={(next) => scope.change({ late: String(next) })}
        />
      )}
    </Panel>
  )
}
