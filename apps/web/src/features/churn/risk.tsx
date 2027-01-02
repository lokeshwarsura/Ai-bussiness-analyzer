import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { customerPath, useCompany } from '../../app/company'
import { RunState } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { ChartPanel } from '../../components/chart-panel'
import { Columns } from '../../components/columns'
import { Measures } from '../../components/measures'
import { Pager } from '../../components/page'
import { PredictionMark } from '../../components/prediction'
import { HowItWorks } from '../../components/working'
import { analyses } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { count, longDay, percent, plural, range, shareOf } from '../../lib/format'
import type { Scope } from '../../lib/scope'
import { chances, LevelMark, levelOf, LEVELS } from './level'
import type { Level } from './level'

type Risk = Schemas['ChurnRisk']

const SIZE = 10
const NEXT = 'Who may cancel next'
const SHOW = { '': 'Most likely', ...LEVELS, all: 'Everybody' }

/** Everything about one prediction: whom it picks, how the chances are spread, and
 * how right it was. Only the last stays when it was no better than chance. */
export function RiskPanels({ scope }: { scope: Scope }) {
  const company = useCompany()
  const wanted = scope.params.get('level') ?? ''
  const level = wanted in LEVELS || wanted === 'all' ? (wanted as Level | 'all') : undefined
  const page = Math.max(1, Number(scope.params.get('risk')) || 1)
  const risk = useQuery(
    analyses.churnRisk(company.id, {
      ...(level && { level }),
      limit: SIZE,
      offset: (page - 1) * SIZE,
    }),
  )
  const { data } = risk
  const useful = data?.test?.better_than_random && data.predicted > 0
  return (
    <>
      {useful && (
        <div className="pair pair-even">
          <Levels data={data} />
          <Spread data={data} />
        </div>
      )}
      <Panel
        title={NEXT}
        aside={
          <div className="panel-tools">
            <PredictionMark />
            {data && <HowItWorks label={NEXT} provenance={data.provenance} />}
          </div>
        }
      >
        {risk.isPending && <Loading shape="rows" lines={6} />}
        {risk.isError && <ErrorBox error={risk.error} retry={() => void risk.refetch()} />}
        {data && <RunState kind="churn_risk" data={data} />}
        {useful && (
          <div className="panel-body">
            <div className="choices" role="group" aria-label="Show">
              {Object.entries(SHOW).map(([key, name]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={key === (level ?? '')}
                  onClick={() => scope.change({ level: key || null })}
                >
                  {name}
                </button>
              ))}
            </div>
            <p className="soft">
              {level
                ? plural(data.total, 'subscriber', 'subscribers')
                : 'The tenth of your subscribers with the highest chance.'}
            </p>
          </div>
        )}
        {useful && data.total === 0 && <p className="panel-body">No subscriber has such a chance.</p>}
        {data && data.customers.length > 0 && <List data={data} old={risk.isPlaceholderData} />}
        {data && data.already_ending > 0 && (
          <p className="panel-body soft">
            {plural(data.already_ending, 'subscriber has', 'subscribers have')} an end date already,
            so they are not listed.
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
      {data?.test && <Test data={data} test={data.test} />}
    </>
  )
}

function List({ data, old }: { data: Risk; old: boolean }) {
  const company = useCompany()
  return (
    <div className={old ? 'table-wrap old' : 'table-wrap'}>
      <table>
        <thead>
          <tr>
            <th scope="col">Customer</th>
            <th scope="col">Risk</th>
            <th scope="col" className="number">
              Estimated chance
            </th>
            <th scope="col">Plan</th>
            <th scope="col">Since</th>
            <th scope="col">Why</th>
          </tr>
        </thead>
        <tbody>
          {data.customers.map((row) => {
            const level = levelOf(row.chance, data.levels)
            return (
              <tr key={row.customer_id}>
                <th scope="row">
                  <Link to={customerPath(company, row.customer_id)}>{row.customer_id}</Link>
                </th>
                <td>{level && <LevelMark level={level} />}</td>
                <td className="number">{percent(row.chance, 0)}</td>
                <td>{row.plan ?? <span className="soft">Not recorded</span>}</td>
                <td className="date">{longDay(row.since)}</td>
                <td className="long-text">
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
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Levels({ data }: { data: Risk }) {
  const most = Math.max(...data.levels.map((item) => item.subscribers))
  return (
    <Panel title="Subscribers by risk" aside={<PredictionMark />}>
      <p className="panel-body soft">
        {plural(data.predicted, 'subscriber', 'subscribers')} by their estimated chance of cancelling
        within {data.horizon_days} days
        {data.as_of && `, as of ${longDay(data.as_of)}`}.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Risk</th>
              <th scope="col">Now</th>
              <th scope="col">In the test</th>
            </tr>
          </thead>
          <tbody>
            {data.levels.map((item, index) => (
              <tr key={item.level}>
                <th scope="row">
                  <LevelMark level={item.level} />
                  <span className="cell-note">{chances(data.levels, index)}</span>
                </th>
                <td className="share">
                  <span className="share-line">
                    <span>{count(item.subscribers)}</span>
                    <span className="share-track">
                      <span
                        className="share-bar"
                        style={{
                          width: `${most > 0 ? (item.subscribers / most) * 100 : 0}%`,
                          background: `var(--level-${item.level})`,
                        }}
                      />
                    </span>
                  </span>
                </td>
                <td>
                  {item.tested > 0 ? (
                    `${count(item.cancelled)} of ${count(item.tested)} cancelled`
                  ) : (
                    <span className="soft">Nobody had such a chance</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  )
}

const step = ({ start, end }: Schemas['RiskBar']) => `${percent(start, 0)} to ${percent(end, 0)}`

function Spread({ data: { spread, levels } }: { data: Risk }) {
  return (
    <ChartPanel
      title="How the chances are spread"
      aside={<PredictionMark />}
      says="Subscribers by estimated chance."
      chart={
        <Columns
          label="Subscribers by estimated chance of cancelling"
          least={220}
          places={spread.map((bar) => bar.start)}
          // A part for each level, so the columns have the colours of the table beside them.
          parts={levels.toReversed().map(({ level }) => ({
            key: level,
            name: LEVELS[level],
            colour: `--level-${level}`,
            values: spread.map((bar) => (levelOf(bar.start, levels) === level ? bar.subscribers : 0)),
          }))}
          below={(index) => percent(spread[index]!.start, 0)}
          tip={(index) => (
            <>
              <strong>{plural(spread[index]!.subscribers, 'subscriber', 'subscribers')}</strong>
              <span>{step(spread[index]!)}</span>
            </>
          )}
        />
      }
      table={
        <table>
          <thead>
            <tr>
              <th scope="col">Estimated chance</th>
              <th scope="col" className="number">
                Subscribers
              </th>
            </tr>
          </thead>
          <tbody>
            {spread.map((bar) => (
              <tr key={bar.start}>
                <th scope="row">{step(bar)}</th>
                <td className="number">{count(bar.subscribers)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}

/** The prediction next to how it did, also when it did badly. */
function Test({ data, test }: { data: Risk; test: Schemas['RiskTest'] }) {
  const { found, picked, cancelled, subscribers, found_at_random } = test
  return (
    <Panel title="How good the prediction is">
      <p className="panel-body soft">
        Tested on {range(test.start, test.end)}, which it had not seen. It picked the{' '}
        {plural(picked, 'subscriber', 'subscribers')} with the highest chance, and we counted who
        cancelled within {data.horizon_days ?? 90} days.
      </p>
      <Measures
        provenance={data.provenance}
        className="strip-below"
        measures={[
          {
            key: 'precision',
            label: 'Right about those it picked',
            value: shareOf(found, picked),
            note: `${count(found)} of the ${count(picked)} it picked cancelled`,
          },
          {
            key: 'chance',
            label: 'Picking at random',
            value: shareOf(cancelled, subscribers),
            note: `Finds ${count(found_at_random)} of ${count(picked)} on average`,
          },
          {
            key: 'recall',
            label: 'Found of all who cancelled',
            value: shareOf(found, cancelled),
            note: `${count(found)} of the ${count(cancelled)} who cancelled`,
            reason: 'Nobody cancelled in the test.',
          },
        ]}
      />
    </Panel>
  )
}
