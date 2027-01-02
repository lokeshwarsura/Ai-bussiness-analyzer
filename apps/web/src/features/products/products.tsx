import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox, Loading } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { metrics } from '../../lib/metrics'
import { keepPeriod, useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { PairsPanel } from './pairs'
import { PerformancePanel } from './performance'
import { ReviewsPanel } from './reviews'

export function Products() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Products">
        <Loading lines={6} />
      </Page>
    )
  }
  if (summary.isError) {
    return (
      <Page title="Products" aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
      </Page>
    )
  }
  if (!summary.data.data) {
    return (
      <Page title="Products">
        <NoSales />
        <CompanyWorking>
          <ReviewsPanel onlyWithData />
        </CompanyWorking>
      </Page>
    )
  }
  const revenue = summary.data.figures.find(({ key }) => key === 'revenue')
  return (
    <Page title="Products" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      <CompanyWorking orders={() => `/sales${keepPeriod(scope.params)}#orders`}>
        <PerformancePanel scope={scope} provenance={revenue?.provenance} />
        <PairsPanel scope={scope} />
      </CompanyWorking>
      <CompanyWorking>
        <ReviewsPanel />
      </CompanyWorking>
    </Page>
  )
}
