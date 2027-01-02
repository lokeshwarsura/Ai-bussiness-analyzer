import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox } from '../../components/basics'
import { LoadingFigures, Page, PeriodPicker } from '../../components/page'
import { FigureStrip } from '../../components/working'
import { customers, SEGMENTS } from '../../lib/customers'
import type { SegmentKey } from '../../lib/customers'
import { ordersIn, useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { SegmentShare } from '../segments/share'
import { CohortsPanel } from './cohorts'
import { CustomersPanel } from './list'
import { NewCustomers } from './new-customers'

const TITLE = 'Customer Analytics'

export function Customers() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(customers.summary(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title={TITLE} aside={<PeriodPicker scope={scope} shown={null} />}>
        <LoadingFigures figures={4} />
      </Page>
    )
  }
  if (summary.isError) {
    return (
      <Page title={TITLE} aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
      </Page>
    )
  }
  if (!summary.data.data) {
    return (
      <Page title={TITLE}>
        <NoSales title="Add your sales to see who buys again and who has stopped" />
        <SubscriptionsOnly />
      </Page>
    )
  }
  const wanted = scope.params.get('segment') ?? ''
  const chosen = wanted in SEGMENTS ? (wanted as SegmentKey) : undefined
  return (
    <Page title={TITLE} aside={<PeriodPicker scope={scope} shown={summary.data.period} />}>
      {/* Most tables here are about all orders up to a day, not only the chosen period. */}
      <CompanyWorking orders={(period) => ordersIn(period)}>
        <div className={summary.isPlaceholderData ? 'panel old' : 'panel'}>
          <FigureStrip figures={summary.data.figures} />
        </div>
        <div className="pair pair-even">
          <NewCustomers scope={scope} />
          <SegmentShare scope={scope} />
        </div>
        <CohortsPanel scope={scope} />
        <CustomersPanel scope={scope} chosen={chosen} />
      </CompanyWorking>
    </Page>
  )
}

/** Subscriptions can be there before any sales are. */
function SubscriptionsOnly() {
  const company = useCompany()
  const churn = useQuery(customers.churn(company.id))
  if (!churn.data?.known_until) return null
  return (
    <div className="notice">
      <p>Your subscriptions are here already, with who cancelled and who may cancel next.</p>
      <Link to={companyPath(company, '/churn')}>See your subscriptions</Link>
    </div>
  )
}
