import { useEffect } from 'react'
import { usePrefetchQuery, useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox, Loading } from '../../components/basics'
import { LoadingFigures, Page, PeriodPicker } from '../../components/page'
import { TrendPanel, trendOf } from '../../components/trend'
import { FigureStrip, withoutEarlier } from '../../components/working'
import { analyses } from '../../lib/analyses'
import { metrics } from '../../lib/metrics'
import { keepPeriod, useScope } from '../../lib/scope'
import { useInsights } from '../insights/use-insights'
import { Chosen } from './chosen'
import { KeyFigures } from './key-figures'
import { FirstSales } from './no-sales'
import { Recent } from './recent'
import { SegmentShare } from '../segments/share'
import { Sources } from './sources'
import { TopInsights } from './top-insights'
import { TopProducts } from './top-products'
import { Welcome } from './welcome'

export function Overview() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.query))
  const forecast = useQuery(analyses.forecast(company.id))
  // Asked for now and not only once the summary is here.
  const insights = useInsights(scope, { wide: false })
  usePrefetchQuery(trendOf(company.id, scope))

  // The button that undid the last choice leaves the page with it. Without this, the
  // keyboard would start again from the top of the page.
  useEffect(() => {
    if (document.activeElement === document.body) {
      document.getElementById('content')?.focus({ preventScroll: true })
    }
  }, [scope.params])

  if (summary.isPending) {
    return (
      <Page title="Overview" aside={<PeriodPicker scope={scope} shown={null} />}>
        <LoadingFigures figures={4} />
        <div className="overview-row">
          <div className="panel">
            <Loading shape="chart" />
          </div>
          <div className="panel">
            <Loading shape="rows" lines={8} />
          </div>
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
  const { figures, period } = summary.data
  const first = figures.find((figure) => figure.key === 'revenue')
  const others = figures.filter((figure) => figure !== first)
  const old = summary.isPlaceholderData
  return (
    <Page
      title="Overview"
      lead={<Welcome summary={summary.data} />}
      aside={<PeriodPicker scope={scope} shown={period} />}
    >
      <Chosen scope={scope} />
      <KeyFigures scope={scope} summary={summary.data} old={old} />
      {others.length > 0 && (
        <CompanyWorking orders={() => `/sales${keepPeriod(scope.params, scope.filters)}#orders`}>
          <div className={old ? 'panel old' : 'panel'}>
            <FigureStrip figures={others} said={first && withoutEarlier(first)} />
          </div>
        </CompanyWorking>
      )}
      <div className="overview-row">
        <TrendPanel scope={scope} forecast={forecast.data} />
        <TopInsights scope={scope} found={insights} />
      </div>
      <div className="pair pair-even">
        <SegmentShare scope={scope} />
        <Recent />
      </div>
      <Sources scope={scope} />
      <TopProducts scope={scope} />
    </Page>
  )
}
