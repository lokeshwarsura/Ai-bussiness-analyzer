import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Quantity, Reason, Share, WithoutProducts } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { useArrival } from '../../lib/arrival'
import { count, money, percent } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { DIMENSIONS, FILTER_LABELS } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

const SIZE = 10

export function BreakdownPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const by = DIMENSIONS.find((name) => name === scope.params.get('by')) ?? 'product'
  const page = Math.max(1, Number(scope.params.get('groups')) || 1)
  const breakdown = useQuery(
    metrics.breakdown(company.id, by, { ...scope.query, limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = breakdown
  useArrival('breakdown')

  return (
    <Panel
      title={`Revenue by ${FILTER_LABELS[by].toLowerCase()}`}
      anchor="breakdown"
      aside={
        <label className="inline-field">
          Group by
          <select
            name="by"
            value={by}
            onChange={(event) => scope.change({ by: event.target.value })}
          >
            {DIMENSIONS.map((name) => (
              <option key={name} value={name}>
                {FILTER_LABELS[name]}
              </option>
            ))}
          </select>
        </label>
      }
    >
      {breakdown.isPending && <Loading shape="rows" lines={SIZE} />}
      {breakdown.isError && (
        <ErrorBox error={breakdown.error} retry={() => void breakdown.refetch()} />
      )}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && data.groups.length > 0 && <WithoutProducts orders={data.whole_orders} />}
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
                    <Share value={group.share} />
                  </td>
                  <td className="number">{count(group.orders)}</td>
                  <td className="number">
                    <Quantity group={group} />
                  </td>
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
          label={`Pages of revenue by ${FILTER_LABELS[by].toLowerCase()}`}
          page={page}
          size={SIZE}
          total={data.reason ? 0 : data.total}
          turn={(next) => scope.change({ groups: String(next) })}
        />
      )}
    </Panel>
  )
}
