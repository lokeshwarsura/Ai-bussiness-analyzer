import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, Download, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { Button, Dialog, ErrorBox, Loading, Panel, Problem } from '../../components/basics'
import { Page, Pager } from '../../components/page'
import { moment, range } from '../../lib/format'
import { key } from '../../lib/metrics'
import { reports } from '../../lib/reports'
import type { Format, Report } from '../../lib/reports'
import { inDates } from '../../lib/scope'
import { NewReport } from './new-report'

const datesOf = ({ period }: Report) => (period ? range(period.start, period.end) : 'All data')

/** Every report has the same buttons, so each also says which report it is for. */
const HiddenDates = ({ report }: { report: Report }) => (
  <span className="visually-hidden">, {datesOf(report)}</span>
)

export function Reports() {
  const company = useCompany()
  return (
    <Page
      title="Reports"
      lead={
        <p>
          Every figure of one period, to read or to work on. A report keeps its figures, also after
          your data changes.
        </p>
      }
    >
      {canImport(company) && <NewReport />}
      <YourReports />
    </Page>
  )
}

const SIZE = 20

function YourReports() {
  const company = useCompany()
  const [page, setPage] = useState(1)
  const list = useQuery(reports.list(company.id, { limit: SIZE, offset: (page - 1) * SIZE }))
  const [asking, setAsking] = useState<Report | null>(null)
  const can = canImport(company)
  return (
    <Panel title="Your reports">
      {list.isPending && <Loading shape="rows" />}
      {list.isError && <ErrorBox error={list.error} retry={() => void list.refetch()} />}
      {list.data?.total === 0 && (
        <p className="panel-body soft">
          No reports yet.{' '}
          {can
            ? 'Choose a period above to make the first one.'
            : 'Reports that an analyst or owner makes appear here.'}
        </p>
      )}
      {list.data && list.data.total > 0 && (
        <ul className={list.isPlaceholderData ? 'rows old' : 'rows'}>
          {list.data.reports.map((report) => (
            <li key={report.id}>
              <div>
                <strong>{datesOf(report)}</strong>
                <p className="soft">
                  Made {moment(report.created_at)}
                  {report.outdated && '. Your data has changed since.'}
                </p>
                {report.failure && <p>{report.failure}</p>}
                {report.period && (
                  <Link to={companyPath(company, inDates(report.period))}>
                    See these dates<HiddenDates report={report} />
                  </Link>
                )}
              </div>
              <Files report={report} />
              {can && (
                <Button look="quiet" onClick={() => setAsking(report)}>
                  Delete<HiddenDates report={report} />
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {list.data && (
        <Pager
          label="Pages of reports"
          page={page}
          size={SIZE}
          total={list.data.total}
          turn={setPage}
        />
      )}
      {asking && <Confirm report={asking} close={() => setAsking(null)} />}
    </Panel>
  )
}

const FORMATS: Record<Format, string> = { pdf: 'PDF', xlsx: 'Excel' }

function Files({ report }: { report: Report }) {
  const company = useCompany()
  const save = useMutation({ mutationFn: (format: Format) => reports.save(company, report, format) })
  if (report.status === 'waiting') {
    return (
      <span className="status" role="status">
        <LoaderCircle size={16} aria-hidden="true" />
        Being made
      </span>
    )
  }
  if (report.status === 'failed') {
    return (
      <span className="status status-bad">
        <CircleAlert size={16} aria-hidden="true" />
        Failed
      </span>
    )
  }
  return (
    <div className="files">
      {(Object.keys(FORMATS) as Format[]).map((format) => (
        <Button key={format} busy={save.isPending} onClick={() => save.mutate(format)}>
          <Download size={16} aria-hidden="true" />
          {FORMATS[format]}
          <HiddenDates report={report} />
        </Button>
      ))}
      {save.isError && <Problem>{save.error.message}</Problem>}
    </div>
  )
}

function Confirm({ report, close }: { report: Report; close: () => void }) {
  const company = useCompany()
  const queries = useQueryClient()
  const remove = useMutation({
    mutationFn: () => reports.remove(company.id, report.id),
    onSuccess: async () => {
      await queries.invalidateQueries({ queryKey: key(company.id, 'reports') })
      close()
    },
  })
  return (
    <Dialog title="Delete this report?" close={close}>
      <p>
        The report for {datesOf(report)} and its files are removed for everyone in the company. Your
        data stays as it is.
      </p>
      {remove.error && <Problem>{remove.error.message}</Problem>}
      <div className="form-actions">
        <Button look="danger" busy={remove.isPending} onClick={() => remove.mutate()}>
          Delete report
        </Button>
        <Button onClick={close}>Keep it</Button>
      </div>
    </Dialog>
  )
}
