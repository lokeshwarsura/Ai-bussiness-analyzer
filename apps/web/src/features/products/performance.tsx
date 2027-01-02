import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Quantity, Reason, Search, Share, WithoutProducts } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { Change, HowItWorks } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { money, percent } from '../../lib/format'
import { metrics, PRODUCT_SORTS } from '../../lib/metrics'
import type { ProductSort } from '../../lib/metrics'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

const SIZE = 10
const MISSING = <span className="soft">Not available</span>

type Props = { scope: Scope; provenance: Schemas['Provenance'] | undefined }

export function PerformancePanel({ scope, provenance }: Props) {
  const company = useCompany()
  const { params, change } = scope
  const search = params.get('q') ?? ''
  const wanted = params.get('sort') ?? ''
  const sort = wanted in PRODUCT_SORTS ? (wanted as ProductSort) : 'revenue'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const products = useQuery(
    metrics.breakdown(company.id, 'product', {
      ...scope.period,
      ...(search && { search }),
      sort,
      limit: SIZE,
      offset: (page - 1) * SIZE,
    }),
  )
  const { data } = products
  const source = data?.provenance ?? provenance
  return (
    <Panel
      title="Performance"
      aside={
        <div className="panel-tools">
          <label className="inline-field">
            Sort by
            <select
              name="sort"
              value={sort}
              onChange={(event) => change({ sort: event.target.value })}
            >
              {Object.entries(PRODUCT_SORTS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {source && <HowItWorks label="Performance" provenance={source} />}
        </div>
      }
    >
      <Search label="Find a product" value={search} search={(q) => change({ q })} />
      {products.isPending && <Loading shape="rows" lines={10} />}
      {products.isError && (
        <ErrorBox error={products.error} retry={() => void products.refetch()} />
      )}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && !data.reason && data.total === 0 && (
        <p className="panel-body soft">
          {search
            ? `No product matches "${search}" in this period.`
            : 'Nothing was sold in this period.'}
        </p>
      )}
      {data && data.groups.length > 0 && <WithoutProducts orders={data.whole_orders} />}
      {data && data.groups.length > 0 && (
        <div className={products.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <p className="panel-body soft">
            {data.not_comparable ??
              'Under each revenue is its change on the equal period before. “No change known” means that your data does not cover that period, or that nothing was sold in it.'}
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">Product</th>
                <th scope="col" className="number">
                  Revenue
                </th>
                <th scope="col">Share of revenue</th>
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
                  <th scope="row" className="long-name">
                    <Link
                      to={companyPath(
                        company,
                        `/sales${keepPeriod(params, { product: group.key ?? '' })}`,
                      )}
                    >
                      {group.name ?? group.key ?? 'Not recorded'}
                    </Link>
                    {group.name && group.name !== group.key && (
                      <span className="cell-note">{group.key}</span>
                    )}
                  </th>
                  <td className="number">
                    {money(group.revenue, data.currency)}
                    <span className="cell-note">
                      {group.change === null ? 'No change known' : <Change change={group.change} />}
                    </span>
                  </td>
                  <td className="share">
                    <Share value={group.share} />
                  </td>
                  <td className="number">
                    <Quantity group={group} />
                  </td>
                  <td className="number">
                    {group.gross_profit === null
                      ? MISSING
                      : money(group.gross_profit, data.currency)}
                    {group.gross_profit !== null && !group.fully_costed && (
                      <span className="cell-note">Some lines have no cost</span>
                    )}
                  </td>
                  <td className="number">
                    {group.gross_margin === null ? MISSING : percent(group.gross_margin)}
                    {Number(group.gross_margin) < 0 && (
                      <span className="cell-note bad">Sold below cost</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label="Pages of products"
          page={page}
          size={SIZE}
          total={data.reason ? 0 : data.total}
          turn={(next) => change({ page: String(next) })}
        />
      )}
    </Panel>
  )
}
