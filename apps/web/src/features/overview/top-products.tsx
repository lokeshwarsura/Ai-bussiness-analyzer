import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Reason, Share, WithoutProducts } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { count, money, percent } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

const SHOWN = 5

export function TopProducts({ scope }: { scope: Scope }) {
  const company = useCompany()
  // As in the lists above, a chosen product keeps the others beside it.
  const { product: chosen, ...query } = scope.query
  const top = useQuery(metrics.breakdown(company.id, 'product', { ...query, limit: SHOWN }))
  const all = companyPath(company, `/products${keepPeriod(scope.params)}`)
  const { data } = top
  // The figures above already say that no cost is known.
  const most = Math.max(...(data?.groups ?? []).map((group) => Number(group.share ?? 0)))
  const costed = data?.groups.some((group) => group.gross_profit !== null)
  return (
    <Panel title="Top products" aside={<Link to={all}>All products</Link>}>
      {top.isPending && <Loading shape="rows" lines={SHOWN + 1} />}
      {top.isError && <ErrorBox error={top.error} retry={() => void top.refetch()} />}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && data.groups.length > 0 && <WithoutProducts orders={data.whole_orders} />}
      {data && data.groups.length > 0 && (
        <div className={top.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Product</th>
                <th scope="col" className="number">
                  Revenue
                </th>
                <th scope="col">Share of revenue</th>
                <th scope="col" className="number">
                  Orders
                </th>
                {costed && (
                  <>
                    <th scope="col" className="number">
                      Gross profit
                    </th>
                    <th scope="col" className="number">
                      Gross margin
                    </th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {data.groups.map((group) => {
                const key = group.key ?? ''
                return (
                  <tr key={key} className={chosen === key ? 'row-chosen' : undefined}>
                    <th scope="row">
                      <button
                        type="button"
                        className="link-button"
                        aria-pressed={chosen === key}
                        onClick={() => scope.change({ product: chosen === key ? null : key })}
                      >
                        {group.name ?? group.key ?? 'Not recorded'}
                      </button>
                    </th>
                    <td className="number">{money(group.revenue, data.currency)}</td>
                    <td className="share">
                      <Share value={group.share} of={most} />
                    </td>
                    <td className="number">{count(group.orders)}</td>
                    {costed && (
                      <>
                        <td className="number">
                          {group.gross_profit
                            ? money(group.gross_profit, data.currency)
                            : 'Not available'}
                          {group.gross_profit && !group.fully_costed && (
                            <span className="cell-note">Some lines have no cost</span>
                          )}
                        </td>
                        <td className="number">
                          {group.gross_margin ? percent(group.gross_margin) : 'Not available'}
                        </td>
                      </>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
