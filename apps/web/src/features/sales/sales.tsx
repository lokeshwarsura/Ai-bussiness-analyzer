import { useQuery } from '@tanstack/react-query'
import { canImport, companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { TrendPanel } from '../../components/trend'
import { FigureStrip, WorkingProvider } from '../../components/working'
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
      <WorkingProvider
        ordersLink={companyPath(company, `/sales?${scope.params.toString()}#orders`)}
        uploadLink={(id) => companyPath(company, `/data/uploads/${id}`)}
        addLink={
          canImport(company)
            ? (dataset) => companyPath(company, `/data/new?dataset=${dataset}`)
            : undefined
        }
      >
        <div className={summary.isPlaceholderData ? 'panel old' : 'panel'}>
          <FigureStrip figures={summary.data.figures} />
        </div>
      </WorkingProvider>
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
