import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox } from '../../components/basics'
import { LoadingFigures, Page, PeriodPicker } from '../../components/page'
import { TrendPanel } from '../../components/trend'
import { FigureHead } from '../../components/working'
import { metrics } from '../../lib/metrics'
import { keepPeriod, useScope } from '../../lib/scope'
import { Attention } from './attention'
import { Chosen } from './chosen'
import { FirstSales } from './no-sales'
import { Sources } from './sources'
import { TopProducts } from './top-products'

export function Overview() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.query))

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
        <LoadingFigures figures={5} className="statement-head">
          <div className="statement-body" aria-hidden="true">
            <div className="statement-loading">
              <div className="loading-line" />
            </div>
            <div className="attention" />
          </div>
        </LoadingFigures>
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
  return (
    <Page title="Overview" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      <Chosen scope={scope} />
      <div className="panel">
        <CompanyWorking orders={() => `/sales${keepPeriod(scope.params, scope.filters)}#orders`}>
          <div className={summary.isPlaceholderData ? 'old' : undefined}>
            <FigureHead figures={summary.data.figures} />
          </div>
        </CompanyWorking>
        <div className="statement-body">
          <TrendPanel scope={scope} />
          <Attention scope={scope} />
        </div>
      </div>
      <Sources scope={scope} />
      <TopProducts scope={scope} />
    </Page>
  )
}
