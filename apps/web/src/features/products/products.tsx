import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox, Loading } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { metrics } from '../../lib/metrics'
import { keepPeriod, useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { PairsPanel } from './pairs'
import { PerformancePanel } from './performance'

export function Products() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Products" aside={<PeriodPicker scope={scope} shown={null} />}>
        <div className="panel">
          <Loading shape="rows" lines={10} />
        </div>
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
        <NoSales title="Add your sales to see what sells and what it earns" />
      </Page>
    )
  }
  const revenue = summary.data.figures.find(({ key }) => key === 'revenue')
  return (
    <Page
      title="Products"
      lead={
        <p>
          What sells and what it earns. <Link to={companyPath(company, '/sentiment')}>What reviews say</Link>{' '}
          has a screen of its own.
        </p>
      }
      aside={<PeriodPicker scope={scope} shown={summary.data.period} />}
    >
      <CompanyWorking orders={() => `/sales${keepPeriod(scope.params)}#orders`}>
        <PerformancePanel scope={scope} provenance={revenue?.provenance} />
        <PairsPanel scope={scope} />
      </CompanyWorking>
    </Page>
  )
}
