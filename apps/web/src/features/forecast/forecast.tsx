import type { CSSProperties } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Check } from 'lucide-react'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { CompanyWorking, RunState, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import { PredictionMark } from '../../components/prediction'
import { ems, HowItWorks } from '../../components/working'
import { analyses } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { addUp, count, money, percent, plural, range, roughly } from '../../lib/format'
import { ordersIn, useScope } from '../../lib/scope'
import { NoSales } from '../overview/no-sales'
import { WeekByWeek } from '../../components/weeks'

type Data = Schemas['Forecast']
type Test = Schemas['ForecastTest']
type Gap = Schemas['SalesGap']

export function Forecast() {
  const company = useCompany()
  const forecast = useQuery(analyses.forecast(company.id))
  const { data } = forecast
  // Without a week to show, the sales are missing or all in another currency.
  const empty = data?.state === 'ready' && !data.gap && !data.partial_weeks && !data.history.length
  const noSales = data?.state === 'no_data' || empty
  return (
    <Page
      title="Sales Forecasting"
      lead={<p>What your own sales lead to expect, and how close earlier forecasts were.</p>}
    >
      {forecast.isPending && (
        <div className="panel">
          <Loading shape="chart" />
        </div>
      )}
      {forecast.isError && (
        <ErrorBox error={forecast.error} retry={() => void forecast.refetch()} />
      )}
      {noSales && <NoSales title="Add your sales to see what to expect next" />}
      {data && !noSales && (
        <CompanyWorking orders={(period) => ordersIn(period)}>
          {data.gap && data.gap.weeks_before > 0 && <GapNotice gap={data.gap} />}
          {data.total && data.test ? (
            <Result data={data} total={data.total} test={data.test} />
          ) : (
            <Panel
              title="Expected revenue"
              aside={<HowItWorks label="Expected revenue" provenance={data.provenance} />}
            >
              <RunState kind="forecast" data={data} />
            </Panel>
          )}
        </CompanyWorking>
      )}
    </Page>
  )
}

function GapNotice({ gap }: { gap: Gap }) {
  const company = useCompany()
  return (
    <div className="notice notice-warn">
      <p>
        There are no orders from {range(gap.start, gap.end)}.{' '}
        {gap.weeks_before === 1
          ? 'The week before is not used'
          : `The ${count(gap.weeks_before)} weeks before are not used`}
        , because a gap that long often means that a file is missing.
      </p>
      {canImport(company) && (
        <Link to={companyPath(company, '/data/new?dataset=sales')}>Add sales</Link>
      )}
    </div>
  )
}

type ResultProps = { data: Data; total: Schemas['Expected']; test: Test }

/** How far somebody can look, besides all the weeks there are. */
const AHEAD = [1, 4, 8, 13, 26]

/** What a part of the weeks adds up to. Only single weeks and all of them together were
 * tested, so only those have a range. */
function expectedIn(weeks: Schemas['ExpectedWeek'][], data: Data, total: Schemas['Expected']) {
  if (weeks.length === data.weeks.length) return total
  if (weeks.length === 1) return weeks[0]!
  return { expected: addUp(weeks.map((week) => week.expected)), low: null, high: null }
}

function Result({ data, total, test }: ResultProps) {
  const { params, change } = useScope()
  const { currency } = data
  const all = data.weeks.length
  const choices = [...AHEAD.filter((number) => number < all), all]
  const wanted = Number(params.get('weeks'))
  const ahead = choices.includes(wanted) ? wanted : all
  const weeks = data.weeks.slice(0, ahead)
  const title = `Revenue expected in the next ${plural(ahead, 'week', 'weeks')}`
  const { expected, low, high } = expectedIn(weeks, data, total)
  const amount = roughly(expected, currency)
  return (
    <>
      <Panel
        title={title}
        aside={
          <div className="panel-tools">
            <PredictionMark />
            <HowItWorks label={title} provenance={data.provenance} />
          </div>
        }
      >
        <div className="panel-body">
          <div className="choices" role="group" aria-label="How far ahead">
            {choices.map((number) => (
              <button
                key={number}
                type="button"
                aria-pressed={number === ahead}
                onClick={() => change({ weeks: number === all ? null : String(number) })}
              >
                {number === all && 'All '}
                {plural(number, 'week', 'weeks')}
              </button>
            ))}
          </div>
        </div>
        <div className="statement">
          <div className="statement-main">
            <div className="figure figure-lead">
              <p
                className="figure-value figure-estimate"
                style={{ '--ems': ems(amount) } as CSSProperties}
              >
                {amount}
              </p>
              {low && high ? (
                <p>
                  Likely between {roughly(low, currency)} and {roughly(high, currency)}
                </p>
              ) : (
                <p className="soft">
                  There is no range for {plural(ahead, 'week', 'weeks')} together. Only single weeks
                  and all {count(all)} together were tested.
                </p>
              )}
              <p className="soft">{range(weeks[0]!.start, weeks.at(-1)!.end)}</p>
            </div>
            <WeekByWeek sold={data.history} expected={weeks} currency={currency} />
          </div>
          <Accuracy data={data} test={test} />
        </div>
      </Panel>
      <TestsPanel test={test} weeks={all} currency={currency} />
      <MethodsPanel test={test} used={data.method} currency={currency} />
    </>
  )
}

/** Forecasts that are always wrong in the same direction say what to expect. */
function direction({ too_low, too_high, rounds }: Test) {
  const all = rounds.length
  if (too_low === all) return 'The total was too low in every test, so expect more than this.'
  if (too_high === all) return 'The total was too high in every test, so expect less than this.'
  const tests = (number: number) => plural(number, 'test', 'tests')
  return `The total was too low in ${tests(too_low)} and too high in ${tests(too_high)}.`
}

/** How far off it was before, whether or not that is good news. */
function Accuracy({ data, test }: { data: Data; test: Test }) {
  const name = (key: string | null) => test.methods.find((method) => method.key === key)?.name
  const tests = plural(test.rounds.length, 'test', 'tests')
  return (
    <div className="accuracy">
      <h3>How close it has been</h3>
      {data.better ? (
        <p>
          Worked out with <strong>{name(data.method)}</strong>. In {tests} on earlier weeks, its
          forecasts of single weeks were off by {percent(test.error)} of what was sold. The best
          simple rule, “{name(test.simple)}”, was off by {percent(test.simple_error)}.
        </p>
      ) : (
        <p>
          No method was clearly better than a simple rule in {tests} on earlier weeks, so this uses
          the simple rule <strong>{name(data.method)}</strong>. Its forecasts of single weeks were
          off by {percent(test.error)} of what was sold.
        </p>
      )}
      <p>{direction(test)}</p>
      <p className="soft">
        The range is as wide as 8 in 10 of those errors. Ranges made this way held {count(test.inside)}{' '}
        of the {plural(test.weeks, 'week', 'weeks')} tested.
      </p>
    </div>
  )
}

function difference(share: string | null) {
  if (share === null) return 'Nothing sold'
  if (Number(share) === 0) return 'Exactly right'
  const size = percent(share.replace('-', ''))
  return share.startsWith('-') ? `${size} too low` : `${size} too high`
}

function TestsPanel({ test, weeks, currency }: { test: Test; weeks: number; currency: string }) {
  return (
    <Panel title="Tests on earlier weeks">
      <p className="panel-body soft">
        Each test stood at an earlier week and forecast the {plural(weeks, 'week', 'weeks')} after it
        with only the weeks before it. These are the totals. They are usually closer than single
        weeks, because weeks that are too high and too low cancel out.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Weeks</th>
              <th scope="col" className="number">
                Forecast
              </th>
              <th scope="col" className="number">
                Sold
              </th>
            </tr>
          </thead>
          <tbody>
            {test.rounds.toReversed().map((round) => (
              <tr key={round.start}>
                <th scope="row">{range(round.start, round.end)}</th>
                <td className="number">
                  {roughly(round.expected, currency)}
                  <span className="cell-note">{difference(round.difference)}</span>
                </td>
                <td className="number">{money(round.actual, currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}

type MethodsProps = { test: Test; used: string | null; currency: string }

function MethodsPanel({ test, used, currency }: MethodsProps) {
  // The bars compare the methods with each other, so the worst fills its track.
  const worst = Math.max(...test.methods.map((method) => Number(method.error)))
  return (
    <Panel title="Methods compared">
      <p className="panel-body soft">
        A method replaces the best simple rule only when it was closer than that rule in at least 9
        of 10 tests and saved at least a tenth of the error. Where the methods expect very different
        totals, the future is less certain than one of them alone suggests.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Method</th>
              <th scope="col" className="number">
                Expects
              </th>
              <th scope="col">Off by</th>
              <th scope="col">Closer in</th>
            </tr>
          </thead>
          <tbody>
            {test.methods.map((method) => (
              <tr key={method.key}>
                <th scope="row" className="long-name">
                  {method.name}
                  <span className="cell-note">{method.how}</span>
                  {method.key === used && (
                    <span className="status status-good">
                      <Check size={16} aria-hidden="true" />
                      Used here
                    </span>
                  )}
                </th>
                <td className="number">
                  {method.expects === null ? 'Not available' : roughly(method.expects, currency)}
                </td>
                <td className="share">
                  <Share value={method.error} of={worst} />
                </td>
                <td>
                  {method.key === test.simple
                    ? 'Best simple rule'
                    : `${count(method.closer)} of ${plural(test.rounds.length, 'test', 'tests')}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}
