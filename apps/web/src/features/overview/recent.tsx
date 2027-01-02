import { useQuery } from '@tanstack/react-query'
import { ChartLine, CircleAlert, FileCheck, FileClock, FileText, Undo2 } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { analyses } from '../../lib/analyses'
import type { Schemas, Upload } from '../../lib/api'
import { moment, plural, range } from '../../lib/format'
import { reports } from '../../lib/reports'
import { uploads } from '../../lib/uploads'

const SHOWN = 5

type Event = {
  key: string
  at: string
  icon: LucideIcon
  /** A file or a report by its name, or what happened. */
  name: string
  what: string
  to: string
}

function fromFile(file: Upload | Schemas['UploadOut']): Event {
  const event = { key: file.id, name: file.filename, to: `/data/uploads/${file.id}` }
  if (file.undone_at) {
    return { ...event, at: file.undone_at, icon: Undo2, what: 'Import undone' }
  }
  if (file.committed_at) {
    const rows = file.valid_count === null ? '' : `, ${plural(file.valid_count, 'row', 'rows')}`
    return { ...event, at: file.committed_at, icon: FileCheck, what: `Imported${rows}` }
  }
  if (file.status === 'failed') {
    return { ...event, at: file.created_at, icon: CircleAlert, what: 'Could not be imported' }
  }
  return { ...event, at: file.created_at, icon: FileClock, what: 'Added, not imported yet' }
}

const fromReport = ({ id, period, created_at, finished_at, status }: Schemas['ReportOut']): Event => ({
  key: id,
  at: finished_at ?? created_at,
  icon: FileText,
  name: `Report for ${period ? range(period.start, period.end) : 'all data'}`,
  what: { ready: 'Report made', waiting: 'Being made', failed: 'Could not be made' }[status],
  to: '/reports',
})

/** What happened last in the company: files, reports and the forecast. */
export function Recent() {
  const company = useCompany()
  const files = useQuery(uploads.list(company.id))
  const made = useQuery(reports.list(company.id, { limit: SHOWN, offset: 0 }))
  const forecast = useQuery(analyses.forecast(company.id))
  const asked = [files, made, forecast]
  const failed = asked.filter((query) => query.isError)
  const events: Event[] = [
    ...(files.data ?? []).map(fromFile),
    ...(made.data?.reports ?? []).map(fromReport),
  ]
  if (forecast.data?.total) {
    events.push({
      key: 'forecast',
      at: forecast.data.provenance.calculated_at,
      icon: ChartLine,
      name: 'Forecast of sales worked out',
      what: `For the next ${plural(forecast.data.weeks.length, 'week', 'weeks')}`,
      to: '/forecast',
    })
  }
  // Times of the API are all written the same way, so they sort as text.
  events.sort((a, b) => b.at.localeCompare(a.at))
  return (
    <Panel title="Recent activity" aside={<Link to={companyPath(company, '/data')}>All files</Link>}>
      {asked.some((query) => query.isPending) ? (
        <Loading shape="rows" lines={SHOWN} />
      ) : (
        <ul className="events">
          {events.slice(0, SHOWN).map(({ key, at, icon: Icon, name, what, to }) => (
            <li key={key}>
              <span className="event-icon" aria-hidden="true">
                <Icon size={16} />
              </span>
              <span className="event-name">
                <Link to={companyPath(company, to)}>{name}</Link>
              </span>{' '}
              <span className="soft">{what}</span>{' '}
              <time className="soft" dateTime={at}>
                {moment(at)}
              </time>
            </li>
          ))}
        </ul>
      )}
      {failed.length > 0 && (
        <ErrorBox
          error={failed[0]!.error!}
          retry={() => failed.forEach((query) => void query.refetch())}
        />
      )}
    </Panel>
  )
}
