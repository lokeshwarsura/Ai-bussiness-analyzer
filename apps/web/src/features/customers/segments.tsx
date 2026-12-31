import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Reason, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { HowItWorks } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { customers, SEGMENTS } from '../../lib/customers'
import type { SegmentKey } from '../../lib/customers'
import { count, longDay, money, plural } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const days = (number: number) => plural(number, 'day', 'days')
const purchases = (number: number) => plural(number, 'purchase', 'purchases')

/** Each segment's rule in words, with the limits this company's data gave. */
export function segmentRule(key: SegmentKey, limits: Schemas['LimitsOut'], currency: string) {
  const { recent_days, quiet_days, purchases_low, purchases_high } = limits
  const high = money(limits.revenue_high, currency)
  switch (key) {
    case 'new':
      return `First purchase in the last ${days(recent_days)}`
    case 'best':
      return `Bought in the last ${days(recent_days)}, more than ${purchases(purchases_high)} and over ${high}`
    case 'slipping':
      return `Nothing for over ${days(quiet_days)}, but more than ${purchases(purchases_low)} or over ${high}`
    case 'quiet':
      return `Nothing for over ${days(quiet_days)}, at most ${purchases(purchases_low)} and ${high}`
    case 'regular':
      return `Bought in the last ${days(quiet_days)}, more than ${purchases(purchases_low)}`
    case 'occasional':
      return `Bought in the last ${days(quiet_days)}, at most ${purchases(purchases_low)}`
  }
}

type Props = { scope: Scope; chosen: SegmentKey | undefined }

export function SegmentsPanel({ scope, chosen }: Props) {
  const company = useCompany()
  const segments = useQuery(customers.segments(company.id, scope.period))
  const { data } = segments
  return (
    <Panel
      title="Segments"
      aside={data && <HowItWorks label="Segments" provenance={data.provenance} />}
    >
      {segments.isPending && <Loading shape="rows" lines={6} />}
      {segments.isError && (
        <ErrorBox error={segments.error} retry={() => void segments.refetch()} />
      )}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data?.limits && (
        <div className={segments.isPlaceholderData ? 'old' : undefined}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Segment</th>
                  <th scope="col" className="number">
                    Customers
                  </th>
                  <th scope="col">Share of customers</th>
                  <th scope="col">Share of revenue</th>
                  <th scope="col" className="number">
                    Revenue
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.segments.map((row) => (
                  <tr key={row.key}>
                    <th scope="row" className="long-name">
                      <button
                        type="button"
                        className="link-button"
                        title="Show only these customers in the list below"
                        aria-pressed={chosen === row.key}
                        onClick={() =>
                          scope.change({ segment: chosen === row.key ? null : row.key })
                        }
                      >
                        {SEGMENTS[row.key]}
                      </button>
                      <span className="cell-note">
                        {segmentRule(row.key, data.limits!, data.currency)}
                      </span>
                    </th>
                    <td className="number">{count(row.customers)}</td>
                    <td className="share">
                      <Share value={row.share} />
                    </td>
                    <td className="share">
                      <Share value={row.revenue_share} />
                    </td>
                    <td className="number">{money(row.revenue, data.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="panel-body soft">
            {data.provenance.period && `Days count back from ${longDay(data.provenance.period.end)}. `}
            A customer is in the first segment that fits, checked in this order: New, Best, Slipping
            away, Quiet, Regular, Occasional.
          </p>
        </div>
      )}
    </Panel>
  )
}
