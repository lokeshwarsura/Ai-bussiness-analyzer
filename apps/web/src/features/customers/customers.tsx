import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox, Loading } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { FigureStrip } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { customers, SEGMENTS } from '../../lib/customers'
import type { SegmentKey } from '../../lib/customers'
import { useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { CohortsPanel } from './cohorts'
import { LapsingPanel } from './lapsing'
import { CustomersPanel } from './list'
import { SegmentsPanel } from './segments'
import { Subscriptions } from './subscriptions'

/** Most tables here are about all orders up to a day, not only the chosen period. */
const ordersOf = ({ start, end }: Schemas['PeriodOut']) =>
  `/sales?period=custom&from=${start}&to=${end}#orders`

export function Customers() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(customers.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Customers">
        <Loading lines={6} />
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
        <NoSales />
        <Subscriptions scope={scope} onlyWithData />
      </Page>
    )
  }
  const wanted = scope.params.get('segment') ?? ''
  const chosen = wanted in SEGMENTS ? (wanted as SegmentKey) : undefined
  return (
    <Page title="Customers" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      <CompanyWorking orders={ordersOf}>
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
