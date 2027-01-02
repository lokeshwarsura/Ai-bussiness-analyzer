import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking, Reason, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { ChartPanel } from '../../components/chart-panel'
import { Columns } from '../../components/columns'
import { Page } from '../../components/page'
import { FigureStrip, HowItWorks } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { customers } from '../../lib/customers'
import { count, longDay, longMonth, monthYear, percent, plural } from '../../lib/format'
import { ordersIn, useScope } from '../../lib/scope'
import { LapsingPanel } from './lapsing'
import { RiskPanels } from './risk'

/** What happened first, then what may happen, and last the customers without a
 * subscription, who never say that they have left. */
export function Churn() {
  const company = useCompany()
  const scope = useScope()
  const churn = useQuery(customers.churn(company.id))
  const { data } = churn
  return (
    <Page
      title="Churn Prediction"
      lead={
        <p>
          Who cancelled, who may cancel next, and who has stopped buying. What is predicted is
          marked, and shown with how right it was in a test.
        </p>
      }
    >
      {churn.isPending && (
        <div className="panel">
          <Loading shape="rows" lines={6} />
        </div>
      )}
      {churn.isError && <ErrorBox error={churn.error} retry={() => void churn.refetch()} />}
      {data && !data.known_until && (
        <Panel title="Subscriptions">
          <Reason reason={data.figures[0]?.reason ?? null} needs="subscriptions" />
        </Panel>
      )}
      {data?.known_until && (
        <CompanyWorking>
          <Panel
            title="Subscriptions"
            aside={<p className="soft">Known up to {longDay(data.known_until)}</p>}
          >
            <FigureStrip figures={data.figures} className="strip-below" inside />
          </Panel>
          <Months data={data} />
          <RiskPanels scope={scope} />
        </CompanyWorking>
      )}
      <CompanyWorking orders={(period) => ordersIn(period)}>
        <LapsingPanel scope={scope} />
      </CompanyWorking>
    </Page>
  )
}

const MONTHS = 'Churn by month'

function Months({ data: { months, figures } }: { data: Schemas['Churn'] }) {
  const latest = figures.at(-1)
  const origin = latest && <HowItWorks label={MONTHS} provenance={latest.provenance} />
  if (months.length === 0) {
    return (
      <Panel title={MONTHS} aside={origin}>
        <Reason reason={latest?.reason ?? null} needs={null} />
      </Panel>
    )
  }
  return (
    <ChartPanel
      title={MONTHS}
      aside={origin}
      says="Of the subscribers on the first day of a month, the share who had cancelled by the first day of the next."
      chart={
        <Columns
          label="Churn by month"
          places={months.map((month) => month.month)}
          parts={[
            {
              key: 'churn',
              name: 'Churn',
              colour: '--sold',
              values: months.map((month) => Number(month.rate)),
            },
          ]}
          mark={(rate) => percent(String(rate), Math.round(rate * 1000) % 10 === 0 ? 0 : 1)}
          below={(index) => monthYear(months[index]!.month)}
          tip={(index) => {
            const { month, rate, cancelled, subscribers } = months[index]!
            return (
              <>
                <strong>{percent(rate)}</strong>
                <span>{longMonth(month)}</span>
                <span>
                  {count(cancelled)} of {plural(subscribers, 'subscriber', 'subscribers')}
                </span>
              </>
            )
          }}
        />
      }
      table={<MonthsTable months={months} />}
    />
  )
}

function MonthsTable({ months }: { months: Schemas['ChurnMonthOut'][] }) {
  // The bars compare the months with each other, so the highest fills its track.
  const highest = Math.max(...months.map((month) => Number(month.rate)))
  return (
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
  )
}
