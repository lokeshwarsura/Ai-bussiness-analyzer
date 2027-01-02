import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox } from '../../components/basics'
import { LoadingFigures, Page, PeriodPicker } from '../../components/page'
import { FigureStrip } from '../../components/working'
import { customers, SEGMENTS } from '../../lib/customers'
import type { SegmentKey } from '../../lib/customers'
import { ordersIn, useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { CohortsPanel } from './cohorts'
import { LapsingPanel } from './lapsing'
import { CustomersPanel } from './list'
import { SegmentsPanel } from './segments'
import { Subscriptions } from './subscriptions'

export function Customers() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(customers.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Customers" aside={<PeriodPicker scope={scope} shown={null} />}>
        <LoadingFigures figures={4} />
      </Page>
    )
  }
  if (summary.isError) {
    return (
      <Page title="Customers" aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
      </Page>
    )
  }
  if (!summary.data.data) {
    return (
      <Page title="Customers">
        <NoSales title="Add your sales to see who buys again and who has stopped" />
        <Subscriptions scope={scope} onlyWithData />
      </Page>
    )
  }
  const wanted = scope.params.get('segment') ?? ''
  const chosen = wanted in SEGMENTS ? (wanted as SegmentKey) : undefined
  return (
    <Page title="Customers" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      {/* Most tables here are about all orders up to a day, not only the chosen period. */}
      <CompanyWorking orders={(period) => ordersIn(period)}>
        <div className={summary.isPlaceholderData ? 'panel old' : 'panel'}>
          <FigureStrip figures={summary.data.figures} />
        </div>
        <SegmentsPanel scope={scope} chosen={chosen} />
        <CustomersPanel scope={scope} chosen={chosen} />
        <LapsingPanel scope={scope} />
        <CohortsPanel scope={scope} />
      </CompanyWorking>
      <Subscriptions scope={scope} />
    </Page>
  )
}
