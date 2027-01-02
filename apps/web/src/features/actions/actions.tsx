import { useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { screenName } from '../../app/screens'
import { CompanyWorking, StartAnalysis } from '../../components/analysis'
import { Empty, ErrorBox, Loading, Panel } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import { FigureLedger } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { plural } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { inDates, keepPeriod, ordersIn, useScope } from '../../lib/scope'
import type { Scope } from '../../lib/scope'
import { CATEGORIES, PRIORITIES } from '../insights/find'
import { PriorityMark } from '../insights/item'
import { Sift, sift, SiftedOut } from '../insights/sift'
import { NoSales } from '../overview/no-sales'
import { KINDS } from './kinds'

const TITLE = 'Business Recommendations'
const ORDER = Object.keys(PRIORITIES)

export function Actions() {
  const company = useCompany()
  const scope = useScope()
  const found = useQuery(metrics.actions(company.id, scope.period))

  if (found.isPending) {
    return (
      <Page title={TITLE} aside={<PeriodPicker scope={scope} shown={null} />}>
        <div className="panel">
          <Loading shape="rows" lines={6} />
        </div>
      </Page>
    )
  }
  if (found.isError) {
    return (
      <Page title={TITLE} aside={<PeriodPicker scope={scope} shown={null} />}>
        <ErrorBox error={found.error} retry={() => void found.refetch()} />
      </Page>
    )
  }
  const { actions, rules, period } = found.data
  if (!period && rules.every((rule) => rule.needs_upload)) {
    return (
      <Page title={TITLE}>
        <NoSales title="Add your sales to see what to do next" />
      </Page>
    )
  }
  const old = found.isPlaceholderData ? 'old' : undefined
  // Within one priority they keep the order of the API, the largest amount first.
  const sorted = actions
    .map((action) => ({ ...action, ...KINDS[action.rule] }))
    .sort((a, b) => ORDER.indexOf(a.priority) - ORDER.indexOf(b.priority))
  const shown = sift(scope, sorted)
  return (
    <Page
      title={TITLE}
      lead={
        <p>
          What you could do next, with the figures that speak for it. Each comes from a fixed rule.
          What it will bring cannot be known from your data, so no amount is promised.
        </p>
      }
      aside={<PeriodPicker scope={scope} shown={period} />}
    >
      {actions.length === 0 && (
        <Empty title="Nothing stands out">
          <p>
            No rule found anything to suggest in this period. Below is what was checked, and what
            is missing for a check that could not run.
          </p>
        </Empty>
      )}
      {sorted.length > 0 && <Sift scope={scope} items={sorted} />}
      {sorted.length > 0 && shown.length === 0 && <SiftedOut scope={scope} />}
      {shown.map((action) => (
        <div key={`${action.rule} ${action.title}`} className={old}>
          <Suggestion
            action={action}
            rule={rules.find((rule) => rule.key === action.rule)}
            period={period}
            scope={scope}
          />
        </div>
      ))}
      <div className={old}>
        <Checked rules={rules} />
      </div>
    </Page>
  )
}

type SuggestionProps = {
  action: Schemas['Action']
  rule: Schemas['Rule'] | undefined
  period: Schemas['PeriodOut'] | null
  scope: Scope
}

function Suggestion({ action, rule, period, scope }: SuggestionProps) {
  const company = useCompany()
  const title = useId()
  const { category: about, priority, opens } = KINDS[action.rule]
  const { screen, product, category } = action.link
  const only: Record<string, string> = {}
  if (product != null) only.product = product
  if (category != null) only.category = category
  const path = opens?.path ?? `/${screen}`
  // Marketing counts "last 90 days" from its own last day, so it gets the dates.
  const search =
    path === '/marketing' && period
      ? inDates(period)
      : keepPeriod(scope.params, { ...only, ...opens?.only })
  const forPlan = keepPeriod(scope.params, { write: 'plan', for: action.title })
  return (
    <CompanyWorking
      orders={
        screen === 'sales'
          ? (dates, figure) => ordersIn(dates, figure?.key === 'discount_rate_all' ? {} : only)
          : undefined
      }
    >
      <section className="panel action" aria-labelledby={title}>
        <div className="action-what">
          <p className="insight-marks">
            <PriorityMark value={priority} />
            <span className="soft">{CATEGORIES[about]}</span>
          </p>
          <h2 id={title}>{action.title}</h2>
          {rule && (
            <p className="soft">
              Found by: {rule.looks_for.charAt(0).toLowerCase() + rule.looks_for.slice(1)}
            </p>
          )}
          <p className="form-actions">
            <Link className="button" to={companyPath(company, `${path}${search}`)}>
              Open in {screenName(path)}
            </Link>
            <Link to={companyPath(company, `/drafts${forPlan}`)}>
              Draft a plan<span className="visually-hidden">: {action.title}</span>
            </Link>
          </p>
        </div>
        <FigureLedger figures={action.evidence} />
      </section>
    </CompanyWorking>
  )
}

function Checked({ rules }: { rules: Schemas['Rule'][] }) {
  const company = useCompany()
  return (
    <Panel title="What was checked">
      <p className="panel-body soft">
        Every suggestion comes from one of these rules and the figures shown with it. Each rule
        gives at most three.
      </p>
      <ul className="rows">
        {rules.map((rule) => (
          <li key={rule.key}>
            <div>
              <p className="insight-marks">
                <strong>{rule.looks_for}</strong> <PriorityMark value={KINDS[rule.key].priority} />
              </p>
              <p className="soft" role={rule.waiting ? 'status' : undefined}>
                {rule.found > 0
                  ? plural(rule.found, 'suggestion', 'suggestions')
                  : (rule.reason ?? 'Nothing matches in this period.')}
              </p>
            </div>
            {rule.needs_upload && canImport(company) && (
              <Link to={companyPath(company, `/data/new?dataset=${rule.needs_upload}`)}>
                Add {rule.needs_upload}
              </Link>
            )}
            {rule.can_start && canImport(company) && <StartAnalysis kind={rule.can_start} />}
          </li>
        ))}
      </ul>
    </Panel>
  )
}
