import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Reason } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Donut } from '../../components/donut'
import { customers, segmentSlices } from '../../lib/customers'
import { longDay } from '../../lib/format'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

/** `compared` when the segments are compared on the same screen. */
export function SegmentShare({ scope, compared }: { scope: Scope; compared?: boolean }) {
  const company = useCompany()
  const segments = useQuery(customers.segments(company.id, scope.period))
  const { data } = segments
  const go = (path: string, only = {}) =>
    companyPath(company, `${path}${keepPeriod(scope.params, only)}`)
  return (
    <Panel
      title="Customer segments"
      aside={!compared && <Link to={go('/segments')}>Compare them</Link>}
    >
      {segments.isPending && <Loading shape="rows" lines={6} />}
      {segments.isError && (
        <ErrorBox error={segments.error} retry={() => void segments.refetch()} />
      )}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && data.segments.length > 0 && (
        <div className={segments.isPlaceholderData ? 'panel-body old' : 'panel-body'}>
          <Donut
            of="customers"
            slices={segmentSlices(data, (segment) => go('/customers', { segment }))}
          />
        </div>
      )}
      {data && data.segments.length > 0 && data.provenance.period && (
        <p className="panel-foot soft">
          Everybody who bought up to {longDay(data.provenance.period.end)}, not only in the chosen
          dates.
        </p>
      )}
    </Panel>
  )
}
