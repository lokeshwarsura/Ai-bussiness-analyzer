import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { CompanyWorking, WithoutProducts } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { TrendPanel } from '../../components/trend'
import { FigureLedger, FigureView } from '../../components/working'
import { money, percent } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { keepPeriod, useScope } from '../../lib/scope'
import type { Scope } from '../../lib/scope'
import { Attention } from './attention'
import { FirstSales } from './no-sales'

export function Overview() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Overview" aside={<PeriodPicker scope={scope} shown={null} />}>
        <div className="panel">
          <Loading shape="chart" />
        </div>
      </Page>
    )
  }
  if (summary.isError) {
    return (
      <Page title="Overview" aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
      </Page>
    )
  }
  if (!summary.data.data) {
    return (
      <Page title="Overview">
        <FirstSales />
      </Page>
    )
  }
  const [revenue, ...others] = summary.data.figures
  return (
    <Page title="Overview" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      <CompanyWorking orders={() => `/sales${keepPeriod(scope.params)}#orders`}>
        <div className={summary.isPlaceholderData ? 'panel old' : 'panel'}>
          <div className="statement">
            <div className="statement-main">
              {revenue && <FigureView figure={revenue} lead />}
              <TrendPanel company={company.id} query={scope.period} />
            </div>
            <FigureLedger figures={others} />
          </div>
        </div>
      </CompanyWorking>
      <div className="pair">
        <Attention scope={scope} />
        <TopProducts scope={scope} />
      </div>
    </Page>
  )
}

function TopProducts({ scope }: { scope: Scope }) {
  const company = useCompany()
  const top = useQuery(metrics.breakdown(company.id, 'product', { ...scope.period, limit: 5 }))
  const all = companyPath(company, `/products${keepPeriod(scope.params)}`)
  return (
    <Panel title="Top products by revenue" aside={<Link to={all}>All products</Link>}>
      {top.isPending && <Loading shape="rows" lines={6} />}
      {top.isError && <ErrorBox error={top.error} retry={() => void top.refetch()} />}
      {top.data?.reason && <p className="panel-body soft">{top.data.reason}</p>}
      {top.data && top.data.groups.length > 0 && (
        <WithoutProducts orders={top.data.whole_orders} />
      )}
      {top.data && top.data.groups.length > 0 && (
        <div className={top.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Product</th>
                <th scope="col" className="number">
                  Revenue
                </th>
                <th scope="col" className="number">
                  Share
                </th>
              </tr>
            </thead>
            <tbody>
              {top.data.groups.map((group) => (
                <tr key={group.key ?? ''}>
                  <th scope="row">
                    <Link
                      to={companyPath(
                        company,
                        `/sales${keepPeriod(scope.params, { product: group.key ?? '' })}`,
                      )}
                    >
                      {group.name ?? group.key ?? 'Not recorded'}
                    </Link>
                  </th>
                  <td className="number">{money(group.revenue, top.data.currency)}</td>
                  <td className="number">{group.share ? percent(group.share) : 'Not available'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
