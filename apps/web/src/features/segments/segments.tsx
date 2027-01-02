import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking, Reason } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import type { Schemas } from '../../lib/api'
import { customers, SEGMENTS } from '../../lib/customers'
import { percent } from '../../lib/format'
import { ordersIn, useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { SegmentsCompared } from './compared'
import { SegmentShare } from './share'

const TITLE = 'Customer Segmentation'

export function Segments() {
  const company = useCompany()
  const scope = useScope()
  const segments = useQuery(customers.segments(company.id, scope.period))
  const { data } = segments

  if (data?.needs_upload === 'sales') {
    return (
      <Page title={TITLE}>
        <NoSales title="Add your sales to see how your customers differ" />
      </Page>
    )
  }
  return (
    <Page
      title={TITLE}
      lead={
        <p>
          Everybody who has bought, divided by how recently, how often and for how much. The limits
          come from your own sales.
        </p>
      }
      aside={<PeriodPicker scope={scope} shown={data?.provenance.period} upTo />}
    >
      {segments.isPending && (
        <div className="panel">
          <Loading shape="rows" lines={8} />
        </div>
      )}
      {segments.isError && (
        <ErrorBox error={segments.error} retry={() => void segments.refetch()} />
      )}
      {data && !data.limits && (
        <Panel title="Customer segments">
          <Reason reason={data.reason} needs={data.needs_upload} />
        </Panel>
      )}
      {data?.limits && (
        // The tables are about all orders up to a day, not only the chosen period.
        <CompanyWorking orders={(period) => ordersIn(period)}>
          <div className="pair pair-even">
            <SegmentShare scope={scope} compared />
            <Worth data={data} old={segments.isPlaceholderData} />
          </div>
          <SegmentsCompared
            data={data}
            limits={data.limits}
            scope={scope}
            old={segments.isPlaceholderData}
          />
        </CompanyWorking>
      )}
    </Page>
  )
}

/** Few customers can bring in most of the revenue. Two bars for each segment show it. */
function Worth({ data, old }: { data: Schemas['Segments']; old: boolean }) {
  const shares = data.segments.flatMap((row) => [Number(row.share), Number(row.revenue_share)])
  const most = Math.max(...shares)
  const width = (share: string | null) => `${most > 0 ? (Math.max(0, Number(share)) / most) * 100 : 0}%`
  return (
    <Panel title="Customers and revenue">
      <div className={old ? 'panel-body old' : 'panel-body'}>
        <ul className="legend-row" aria-hidden="true">
          <li>
            <span className="key-bar key-customers" /> Share of customers
          </li>
          <li>
            <span className="key-bar" /> Share of revenue
          </li>
        </ul>
        <ul className="worth">
          {data.segments.map((row) => (
            <li key={row.key}>
              <span className="worth-name">{SEGMENTS[row.key]}</span>{' '}
              <span className="worth-line">
                <span className="worth-bar worth-customers" style={{ width: width(row.share) }} />
                <span>
                  {percent(row.share)}
                  <span className="visually-hidden"> of customers</span>
                </span>
              </span>{' '}
              <span className="worth-line">
                <span className="worth-bar" style={{ width: width(row.revenue_share) }} />
                <span>
                  {row.revenue_share === null ? 'Not available' : percent(row.revenue_share)}
                  <span className="visually-hidden"> of revenue</span>
                </span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </Panel>
  )
}
