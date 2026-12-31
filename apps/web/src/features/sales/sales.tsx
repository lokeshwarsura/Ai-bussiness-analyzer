import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { TrendPanel } from '../../components/trend'
import { FigureStrip } from '../../components/working'
import { metrics } from '../../lib/metrics'
import { useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { BreakdownPanel } from './breakdown'
import { Filters } from './filters'
import { OrdersPanel } from './orders'

export function Sales() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.summary(company.id, scope.query))

  if (summary.isPending) {
    return (
      <Page title="Sales">
        <Loading lines={6} />
      </Page>
    )
  }
  if (summary.isError) {
    return (
      <Page title="Sales" aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
      </Page>
    )
  }
  if (!summary.data.data) {
    return (
      <Page title="Sales">
        <NoSales />
      </Page>
    )
  }
  return (
    <Page title="Sales" aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      <Filters scope={scope} />
      <CompanyWorking orders={() => `/sales?${scope.params.toString()}#orders`}>
        <div className={summary.isPlaceholderData ? 'panel old' : 'panel'}>
          <FigureStrip figures={summary.data.figures} />
        </div>
      </CompanyWorking>
      <Panel title="Revenue over time">
        <div className="panel-body">
          <TrendPanel company={company.id} query={scope.query} />
        </div>
      </Panel>
      <BreakdownPanel scope={scope} />
      <OrdersPanel scope={scope} />
    </Page>
  )
}
