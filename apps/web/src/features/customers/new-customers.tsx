import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Reason } from '../../components/analysis'
import { ErrorBox, Loading } from '../../components/basics'
import { ChartPanel } from '../../components/chart-panel'
import { Columns } from '../../components/columns'
import { HowItWorks } from '../../components/working'
import { customers } from '../../lib/customers'
import { count, longDay, longMonth, monthYear, plural } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const TITLE = 'New customers by month'

/** The months without a new customer are missing from the answer: they had none. */
function everyMonth(months: { month: string; customers: number }[]) {
  const known = new Map(months.map((row) => [row.month, row.customers]))
  const [first, ...later] = [...known.keys()].toSorted()
  const last = later.at(-1) ?? first
  const all: { month: string; customers: number }[] = []
  for (let at = first; at && last && at <= last; at = nextMonth(at)) {
    all.push({ month: at, customers: known.get(at) ?? 0 })
  }
  return all
}

function nextMonth(day: string) {
  const [year, month] = day.split('-').map(Number) as [number, number]
  return new Date(Date.UTC(year, month)).toISOString().slice(0, 10)
}

export function NewCustomers({ scope }: { scope: Scope }) {
  const company = useCompany()
  const cohorts = useQuery(customers.cohorts(company.id, scope.period))
  const { data } = cohorts
  if (!data || data.months.length === 0) {
    return (
      <ChartPanel title={TITLE}>
        {cohorts.isPending && <Loading shape="chart" />}
        {cohorts.isError && <ErrorBox error={cohorts.error} retry={() => void cohorts.refetch()} />}
        {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      </ChartPanel>
    )
  }
  const months = everyMonth(data.months)
  const until = data.provenance.period?.end
  return (
    <ChartPanel
      title={TITLE}
      old={cohorts.isPlaceholderData}
      aside={<HowItWorks label={TITLE} provenance={data.provenance} />}
      says={`Counted in the month of their first purchase in your data${until ? `, up to ${longDay(until)}` : ''}.`}
      chart={
        <Columns
          label={TITLE}
          places={months.map((row) => row.month)}
          parts={[
            {
              key: 'new',
              name: 'New customers',
              colour: '--sold',
              values: months.map((row) => row.customers),
            },
          ]}
          below={(index) => monthYear(months[index]!.month)}
          tip={(index) => (
            <>
              <strong>{plural(months[index]!.customers, 'new customer', 'new customers')}</strong>
              <span>{longMonth(months[index]!.month)}</span>
            </>
          )}
        />
      }
      table={
        <table>
          <thead>
            <tr>
              <th scope="col">Month</th>
              <th scope="col" className="number">
                New customers
              </th>
            </tr>
          </thead>
          <tbody>
            {months.toReversed().map((row) => (
              <tr key={row.month}>
                <th scope="row">{longMonth(row.month)}</th>
                <td className="number">{count(row.customers)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}
