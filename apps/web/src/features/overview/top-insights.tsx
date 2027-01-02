import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Button, Loading, Panel } from '../../components/basics'
import { plural } from '../../lib/format'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'
import { InsightItem } from '../insights/item'
import type { Insights } from '../insights/use-insights'

const SHOWN = 3

/** About all sales of the period, also while only some of them are shown. */
export function TopInsights({ scope, found }: { scope: Scope; found: Insights }) {
  const company = useCompany()
  const { insights, waiting, old, error, retry } = found
  const all = companyPath(company, `/insights${keepPeriod(scope.params)}`)
  return (
    <Panel
      title="AI Insights"
      aside={
        !waiting && (
          <Link to={all}>
            {insights.length > SHOWN
              ? `See all ${plural(insights.length, 'insight', 'insights')}`
              : 'See how they are found'}
          </Link>
        )
      }
    >
      {waiting && <Loading shape="rows" lines={SHOWN * 2} />}
      {!waiting && insights.length > 0 && (
        <ul className={old ? 'insights old' : 'insights'}>
          {insights.slice(0, SHOWN).map((insight) => (
            <InsightItem key={insight.key} insight={insight} />
          ))}
        </ul>
      )}
      {!waiting && insights.length === 0 && !error && (
        <p className="panel-body">
          Nothing stands out in this period. Large changes, losses and customers who leave would
          appear here.
        </p>
      )}
      {!waiting && error && (
        <div className="panel-body">
          <p>Some figures did not load, so there may be more.</p>
          <Button onClick={retry}>Try again</Button>
        </div>
      )}
      <p className="panel-foot soft">
        Found by fixed rules over your own figures. The page of insights also has an analysis in
        words.
      </p>
    </Panel>
  )
}
