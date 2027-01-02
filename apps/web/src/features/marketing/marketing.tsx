import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { ErrorBox, Panel } from '../../components/basics'
import { NoData } from '../../components/no-data'
import { LoadingFigures, Page, PeriodPicker } from '../../components/page'
import { FigureStrip } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { money } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { useScope } from '../../lib/scope'
import { ChannelsPanel } from './channels'

export function Marketing() {
  const company = useCompany()
  const scope = useScope()
  const summary = useQuery(metrics.marketing(company.id, scope.period))

  if (summary.isPending) {
    return (
      <Page title="Marketing" aside={<PeriodPicker scope={scope} shown={null} />}>
        <LoadingFigures figures={4} />
      </Page>
    )
  }
  if (summary.isError) {
    return (
      <Page title="Marketing" aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={summary.error} retry={() => void summary.refetch()} />
      </Page>
    )
  }
  const { data, period, figures, sold, currency } = summary.data
  if (!data) {
    return (
      <Page title="Marketing">
        <NoData
          dataset="marketing"
          name="marketing spend"
          title="Add your marketing to see what each channel costs"
        >
          <p>
            Export your spend as Excel or CSV, with one row for each day and channel. Include the
            revenue your advertising accounts credit to each channel if you have it. Without it we
            show spend and clicks, and no return.
          </p>
        </NoData>
      </Page>
    )
  }
  const value = (key: string) => figures.find((figure) => figure.key === key)?.value
  const spent = value('spend') != null
  const credited = value('attributed_revenue') ?? null
  const revenue = credited !== null
  return (
    <Page title="Marketing" aside={<PeriodPicker scope={scope} shown={period} />}>
      <CompanyWorking>
        {spent && (
          <Panel title="Spend and return">
            <div className={summary.isPlaceholderData ? 'old' : undefined}>
              <Figures figures={figures} revenue={revenue} />
              {credited !== null && sold !== null && (
                <div className="notice notice-warn">
                  <p>
                    Your files credit {money(credited, currency)} to these channels, but all your
                    orders in this period come to {money(sold, currency)}. That is more than you
                    sold, so the real return is lower. Often two channels count the same order.
                  </p>
                </div>
              )}
            </div>
          </Panel>
        )}
        <ChannelsPanel scope={scope} revenue={revenue} />
      </CompanyWorking>
    </Page>
  )
}

type FiguresProps = { figures: Schemas['Figure'][]; revenue: boolean }

/** Without attributed revenue there is no return, so neither gets a place. */
function Figures({ figures, revenue }: FiguresProps) {
  const company = useCompany()
  if (revenue) return <FigureStrip figures={figures} className="strip-below" />
  const reason = figures.find((figure) => figure.key === 'attributed_revenue')?.reason
  return (
    <>
      <FigureStrip
        figures={figures.filter((figure) => ['spend', 'clicks'].includes(figure.key))}
        className="strip-below"
      />
      <div className="notice">
        <p>{reason}</p>
        {canImport(company) && (
          <Link to={companyPath(company, '/data/new?dataset=marketing')}>Add marketing</Link>
        )}
      </div>
    </>
  )
}
