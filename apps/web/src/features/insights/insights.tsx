import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Button, Empty, ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { useScope } from '../../lib/scope'
import { AnalysisPanel } from '../assistant/analysis'
import { NoSales } from '../overview/no-sales'
import { PRIORITIES, WATCHES } from './find'
import type { Priority } from './find'
import { InsightItem, PriorityMark } from './item'
import { Sift, sift, SiftedOut } from './sift'
import { useInsights } from './use-insights'

export function InsightsPage() {
  const company = useCompany()
  const scope = useScope()
  const { insights, waiting, old, error, retry, period, empty } = useInsights(scope, { wide: true })
  const shown = sift(scope, insights)
  const page = (children: ReactNode) => (
    <Page
      title="AI Insights"
      lead={
        <p>
          An analysis in words, and below it what fixed rules find in your figures, the most urgent
          first. For questions in your own words there is the{' '}
          <Link to={companyPath(company, '/assistant')}>AI Assistant</Link>.
        </p>
      }
      aside={<PeriodPicker scope={scope} shown={period} />}
    >
      {children}
    </Page>
  )
  if (waiting) {
    return page(
      <div className="panel">
        <Loading shape="rows" lines={9} />
      </div>,
    )
  }
  if (insights.length === 0 && error) return page(<ErrorBox error={error} retry={retry} />)
  if (insights.length === 0 && empty) {
    return page(<NoSales title="Add your sales to see what stands out" />)
  }
  return page(
    <>
      {period && <AnalysisPanel period={period} />}
      {error && (
        <div className="notice notice-warn">
          <p>Some figures did not load, so there may be more insights than these.</p>
          <Button onClick={retry}>Try again</Button>
        </div>
      )}
      {insights.length === 0 && !error && (
        <Empty title="Nothing stands out">
          <p>No rule found anything in this period. Below is what was looked at.</p>
        </Empty>
      )}
      {insights.length > 0 && <Sift scope={scope} items={insights} />}
      {insights.length > 0 && shown.length === 0 && <SiftedOut scope={scope} />}
      {shown.length > 0 && (
        <Panel title="What stands out">
          <ul className={old ? 'insights old' : 'insights'}>
            {shown.map((insight) => (
              <InsightItem key={insight.key} insight={insight} full />
            ))}
          </ul>
        </Panel>
      )}
      <LookedAt />
    </>,
  )
}

function LookedAt() {
  return (
    <Panel title="What is looked at">
      <p className="panel-body soft">
        The same figures always give the same insights. Each rule speaks up only from this size on.
      </p>
      <dl className="listing listing-wide">
        {WATCHES.map(({ what, when }) => (
          <div key={what}>
            <dt>{what}</dt>
            <dd>{when}</dd>
          </div>
        ))}
      </dl>
      <h3 className="panel-sub">What the priorities mean</h3>
      <ul className="rows">
        {(Object.keys(PRIORITIES) as Priority[]).map((key) => (
          <li key={key}>
            <p>{PRIORITIES[key].means}</p>
            <PriorityMark value={key} />
          </li>
        ))}
      </ul>
    </Panel>
  )
}
