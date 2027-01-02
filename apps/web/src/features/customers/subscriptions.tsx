import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { customerPath, useCompany } from '../../app/company'
import { CompanyWorking, Reason, RunState, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { FigureStrip, HowItWorks } from '../../components/working'
import { analyses } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { customers } from '../../lib/customers'
import { count, longDay, longMonth, percent, plural, range } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const SIZE = 10
const NEXT = 'Who may cancel next'

/** Subscriptions have their own last day, so the chosen period does not apply.
 * `onlyWithData` leaves the section out instead of asking for a file. */
export function Subscriptions({ scope, onlyWithData }: { scope: Scope; onlyWithData?: boolean }) {
  const company = useCompany()
  const churn = useQuery(customers.churn(company.id))
  const { data } = churn
  if (churn.isPending) return onlyWithData ? null : <Loading />
  if (churn.isError) return <ErrorBox error={churn.error} retry={() => void churn.refetch()} />
  if (!data?.known_until) {
    if (onlyWithData) return null
    return (
      <Panel title="Subscriptions">
        <Reason reason={data?.figures[0]?.reason ?? null} needs="subscriptions" />
      </Panel>
    )
  }
  const latest = data.figures.at(-1)
  return (
    <CompanyWorking>
      <Panel
        title="Subscriptions"
        aside={<p className="soft">Known up to {longDay(data.known_until)}</p>}
      >
        <FigureStrip figures={data.figures} className="strip-below" />
      </Panel>
      <Panel
        title="Churn by month"
        aside={latest && <HowItWorks label="Churn by month" provenance={latest.provenance} />}
      >
        {data.months.length === 0 ? (
          <Reason reason={latest?.reason ?? null} needs={null} />
        ) : (
          <ChurnTable months={data.months} />
        )}
      </Panel>
      <RiskPanel scope={scope} />
    </CompanyWorking>
  )
}

function ChurnTable({ months }: { months: Schemas['ChurnMonthOut'][] }) {
  // The bars compare the months with each other, so the highest fills its track.
  const highest = Math.max(...months.map((month) => Number(month.rate)))
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Month</th>
            <th scope="col" className="number">
              Subscribers
            </th>
            <th scope="col" className="number">
              Cancelled
            </th>
            <th scope="col">Churn</th>
          </tr>
        </thead>
        <tbody>
          {months.toReversed().map((month) => (
            <tr key={month.month}>
              <th scope="row">{longMonth(month.month)}</th>
              <td className="number">{count(month.subscribers)}</td>
              <td className="number">{count(month.cancelled)}</td>
              <td className="share">
                <Share value={month.rate} of={highest} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The prediction next to how it did, also when it did badly. */
function Test({ test, days }: { test: Schemas['RiskTest']; days: number }) {
  return (
    <p className="panel-body soft">
      Tested on {range(test.start, test.end)}, which it had not seen: {count(test.found)} of the{' '}
      {plural(test.picked, 'subscriber', 'subscribers')} it picked cancelled within {days} days.
      Picking the same number at random finds {count(test.found_at_random)} on average.
    </p>
  )
}

function RiskPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const page = Math.max(1, Number(scope.params.get('risk')) || 1)
  const risk = useQuery(
    analyses.churnRisk(company.id, { limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = risk
  return (
    <Panel title={NEXT} aside={data && <HowItWorks label={NEXT} provenance={data.provenance} />}>
      {risk.isPending && <Loading shape="rows" lines={6} />}
      {risk.isError && <ErrorBox error={risk.error} retry={() => void risk.refetch()} />}
      {data && <RunState kind="churn_risk" data={data} />}
      {data?.test && <Test test={data.test} days={data.horizon_days ?? 90} />}
      {data && data.customers.length > 0 && (
        <div className={risk.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Customer</th>
                <th scope="col" className="number">
                  Estimated chance
                </th>
                <th scope="col">Why</th>
              </tr>
            </thead>
            <tbody>
              {data.customers.map((row) => (
                <tr key={row.customer_id}>
                  <th scope="row">
                    <Link to={customerPath(company, row.customer_id)}>{row.customer_id}</Link>
                  </th>
                  <td className="number">{percent(row.chance, 0)}</td>
                  <td>
                    {row.reasons.length === 0 ? (
                      <span className="soft">No single fact stands out</span>
                    ) : (
                      <ul className="reasons">
                        {row.reasons.map((reason) => (
                          <li key={reason}>{reason}</li>
                        ))}
                      </ul>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.already_ending > 0 && (
        <p className="panel-body soft">
          {plural(data.already_ending, 'subscriber has', 'subscribers have')} an end date already, so
          they are not listed.
        </p>
      )}
      {data && (
        <Pager
          label="Pages of who may cancel next"
          page={page}
          size={SIZE}
          total={data.total}
          turn={(next) => scope.change({ risk: String(next) })}
        />
      )}
    </Panel>
  )
}
