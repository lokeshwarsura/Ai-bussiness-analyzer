import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { count, money, percent } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { FILTER_LABELS } from '../../lib/scope'
import type { FilterName, Scope } from '../../lib/scope'

const SIZE = 10
const ORDER: FilterName[] = ['product', 'category', 'region', 'channel', 'campaign']

export function BreakdownPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const by = ORDER.find((name) => name === scope.params.get('by')) ?? 'product'
  const page = Math.max(1, Number(scope.params.get('groups')) || 1)
  const breakdown = useQuery(
    metrics.breakdown(company.id, by, { ...scope.query, limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = breakdown
  const missing = data?.needs_upload

  return (
    <Panel
      title={`Revenue by ${by}`}
      aside={
        <label className="inline-field">
          Group by
          <select value={by} onChange={(event) => scope.change({ by: event.target.value })}>
            {ORDER.map((name) => (
              <option key={name} value={name}>
                {FILTER_LABELS[name]}
              </option>
            ))}
          </select>
        </label>
      }
    >
      {breakdown.isPending && <Loading lines={5} />}
      {breakdown.isError && (
        <ErrorBox error={breakdown.error} retry={() => void breakdown.refetch()} />
      )}
      {data?.reason && (
        <p className="panel-body soft">
          {data.reason}{' '}
          {missing && canImport(company) && (
            <Link to={companyPath(company, `/data/new?dataset=${missing}`)}>Add {missing}</Link>
          )}
        </p>
      )}
      {data && data.groups.length > 0 && (
        <div className={breakdown.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">{FILTER_LABELS[data.dimension]}</th>
                <th scope="col" className="number">
                  Revenue
                </th>
                <th scope="col">Share of revenue</th>
                <th scope="col" className="number">
                  Orders
                </th>
                <th scope="col" className="number">
                  Quantity
                </th>
                <th scope="col" className="number">
                  Gross profit
                </th>
                <th scope="col" className="number">
                  Gross margin
                </th>
              </tr>
            </thead>
            <tbody>
              {data.groups.map((group) => (
                <tr key={group.key ?? ''}>
                  <th scope="row">
                    <button
                      type="button"
                      className="link-button"
                      title="Show only these sales"
                      onClick={() => scope.change({ [data.dimension]: group.key ?? '' })}
                    >
                      {group.name ?? group.key ?? 'Not recorded'}
                    </button>
                    {group.name && group.name !== group.key && (
                      <span className="cell-note">{group.key}</span>
                    )}
                  </th>
                  <td className="number">{money(group.revenue, data.currency)}</td>
                  <td className="share">
                    {group.share ? percent(group.share) : 'Not available'}
                    <span className="share-track">
                      <span
                        className="share-bar"
                        style={{
                          width: `${Math.min(100, Math.max(0, Number(group.share) * 100))}%`,
                        }}
                      />
                    </span>
                  </td>
                  <td className="number">{count(group.orders)}</td>
                  <td className="number">{count(group.quantity)}</td>
                  <td className="number">
                    {group.gross_profit ? money(group.gross_profit, data.currency) : 'Not available'}
                    {group.gross_profit && !group.fully_costed && (
                      <span className="cell-note">Some lines have no cost</span>
                    )}
                  </td>
                  <td className="number">
                    {group.gross_margin ? percent(group.gross_margin) : 'Not available'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label={`Pages of revenue by ${by}`}
          page={page}
          size={SIZE}
          total={data.groups.length > 0 ? data.total : 0}
          turn={(next) => scope.change({ groups: String(next) })}
        />
      )}
    </Panel>
  )
}
