import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { TrendPanel } from '../../components/trend'
import { FigureStrip, FigureView, WorkingProvider } from '../../components/working'
import { money, percent } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { keepPeriod, useScope } from '../../lib/scope'
import type { Scope } from '../../lib/scope'
import { Attention } from './attention'
import { NoSales } from './no-sales'

export function Overview() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Overview">
        <Loading lines={6} />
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
        <NoSales />
      </Page>
    )
  }
  const [revenue, ...others] = summary.data.figures
  return (
    <Page title="Overview" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      <WorkingProvider
        ordersLink={companyPath(company, `/sales${keepPeriod(scope.params)}#orders`)}
        uploadLink={(id) => companyPath(company, `/data/uploads/${id}`)}
        addLink={
          canImport(company)
            ? (dataset) => companyPath(company, `/data/new?dataset=${dataset}`)
            : undefined
        }
      >
        <div className={summary.isPlaceholderData ? 'panel old' : 'panel'}>
          <div className="lead">
            {revenue && <FigureView figure={revenue} lead />}
            <TrendPanel company={company.id} query={scope.period} />
          </div>
          <FigureStrip figures={others} className="strip-below" />
        </div>
      </WorkingProvider>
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
  const all = companyPath(company, `/sales${keepPeriod(scope.params)}`)
  return (
    <Panel title="Top products by revenue" aside={<Link to={all}>All products</Link>}>
      {top.isPending && <Loading />}
      {top.isError && <ErrorBox error={top.error} retry={() => void top.refetch()} />}
      {top.data?.reason && <p className="panel-body soft">{top.data.reason}</p>}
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
