import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import { Check, Minus } from 'lucide-react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { screenName } from '../../app/screens'
import { CompanyWorking, RunState, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import { HowItWorks } from '../../components/working'
import { analyses } from '../../lib/analyses'
import type { AnalysisKind } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { count, moment, plural, range, shareOf } from '../../lib/format'

/** How right each prediction was when it was tested on the company's own data. */
export function Models() {
  const company = useCompany()
  const forecast = useQuery(analyses.forecast(company.id))
  const risk = useQuery(analyses.churnRisk(company.id, { limit: 1, offset: 0 }))
  const reviews = useQuery(analyses.reviews(company.id))
  return (
    <Page
      title="Model Performance"
      lead={
        <p>
          Three models work on your data. Each is tested on your own past, against something
          simpler. They run by themselves after every import.
        </p>
      }
    >
      <CompanyWorking>
        <Model
          title="Sales forecast"
          kind="forecast"
          path="/forecast"
          predicts="What you will sell in each of the next weeks."
          query={forecast}
          result={forecast.data && forecastTest(forecast.data)}
        />
        <Model
          title="Risk of cancelling"
          kind="churn_risk"
          path="/churn"
          predicts="Which subscribers may cancel, with a chance for each."
          query={risk}
          result={risk.data && riskTest(risk.data)}
        />
        <Model
          title="Mood of reviews"
          kind="review_themes"
          path="/sentiment"
          predicts="Whether a review without a rating is happy, mixed or unhappy."
          query={reviews}
          result={reviews.data && moodTest(reviews.data)}
        />
      </CompanyWorking>
    </Page>
  )
}

type Result = {
  method: string
  tested: string
  /** Whether it did better than what it is compared with, in words. */
  verdict: { good: boolean; text: string }
  /** What the bars measure, and which way is better. */
  measure: string
  bars: { name: string; value: string | null; note?: string }[]
}

function forecastTest({ test, better, method, weeks }: Schemas['Forecast']): Result | null {
  if (!test) return null
  const find = (key: string | null) => test.methods.find((item) => item.key === key)
  const simple = find(test.simple)
  const used = find(method)
  const rest = test.methods.filter((item) => item !== simple && item !== used)
  const closest = rest.toSorted((a, b) => Number(a.error) - Number(b.error))[0]
  const shown = better ? [used, simple] : [simple, closest]
  return {
    method: used?.name ?? 'Not available',
    tested: `${plural(test.rounds.length, 'forecast', 'forecasts')} of ${plural(weeks.length, 'week', 'weeks')}, each from an earlier week of your sales`,
    verdict: better
      ? { good: true, text: 'Closer than the best simple rule, so it is used.' }
      : {
          good: false,
          text: 'No method was clearly closer than the best simple rule, so the simple rule is used.',
        },
    measure: 'How far single weeks were off, as a share of what was sold. Less is better.',
    bars: shown.flatMap((item) =>
      item
        ? [
            {
              name: item.name,
              value: item.error,
              note: item === used ? 'Used' : item === simple ? 'Best simple rule' : undefined,
            },
          ]
        : [],
    ),
  }
}

function riskTest({ test, horizon_days }: Schemas['ChurnRisk']): Result | null {
  if (!test) return null
  const { picked, found, cancelled, subscribers, better_than_random } = test
  return {
    method: 'Logistic regression on subscriptions and purchases',
    tested: `${plural(subscribers, 'subscriber', 'subscribers')} from ${range(test.start, test.end)}, days it had not seen`,
    verdict: better_than_random
      ? { good: true, text: 'Better than picking at random, so it is used.' }
      : {
          good: false,
          text: 'Not clearly better than picking at random, so nobody is called likely to cancel.',
        },
    measure: `Of those picked, the share that cancelled within ${plural(horizon_days ?? 90, 'day', 'days')}. More is better.`,
    bars: [
      {
        name: 'The model (precision)',
        value: shareOf(found, picked),
        note: `${count(found)} of ${count(picked)}`,
      },
      {
        name: 'Picking at random',
        value: shareOf(cancelled, subscribers),
        note: `${count(cancelled)} of ${count(subscribers)}`,
      },
      {
        name: 'Found of all who cancelled (recall)',
        value: shareOf(found, cancelled),
        note: `${count(found)} of ${count(cancelled)}`,
      },
    ],
  }
}

function moodTest({ compared, agreed, estimated, rated }: Schemas['ReviewThemes']): Result | null {
  if (compared === 0) return null
  return {
    method: 'VADER, a fixed list of English words and their mood. It does not learn from your data',
    tested: `${plural(compared, 'review', 'reviews')} that have words and a rating`,
    verdict: {
      good: estimated === 0,
      text:
        estimated === 0
          ? `Not needed: all ${plural(rated, 'judged review', 'judged reviews')} have a rating, and the rating decides.`
          : `Used for the ${plural(estimated, 'review', 'reviews')} without a rating. Where there is a rating, the rating decides.`,
    },
    measure: 'How often the words lead to the same mood as the rating. More is better.',
    bars: [
      {
        name: 'Same mood as the rating',
        value: shareOf(agreed, compared),
        note: `${count(agreed)} of ${count(compared)}`,
      },
    ],
  }
}

type Answer = Pick<Schemas['Forecast'], 'state' | 'reason' | 'needs_upload' | 'provenance'>

type ModelProps = {
  title: string
  kind: AnalysisKind
  path: string
  predicts: string
  query: UseQueryResult<Answer>
  result: Result | null | undefined
}

function Model({ title, kind, path, predicts, query, result }: ModelProps) {
  const company = useCompany()
  const { data } = query
  return (
    <Panel
      title={title}
      aside={
        data && (
          <div className="panel-tools">
            <HowItWorks label={title} provenance={data.provenance} />
            <Link to={companyPath(company, path)}>Open {screenName(path)}</Link>
          </div>
        )
      }
    >
      {query.isPending && <Loading shape="rows" lines={4} />}
      {query.isError && <ErrorBox error={query.error} retry={() => void query.refetch()} />}
      {data && <RunState kind={kind} data={data} />}
      {data && result && (
        <div className="model">
          <div className="model-test">
            <p className={result.verdict.good ? 'status status-good' : 'status'}>
              {result.verdict.good ? (
                <Check size={16} aria-hidden="true" />
              ) : (
                <Minus size={16} aria-hidden="true" />
              )}
              {result.verdict.text}
            </p>
            <Bars measure={result.measure} bars={result.bars} />
          </div>
          <dl className="listing">
            <Fact name="Predicts">{predicts}</Fact>
            <Fact name="Method">{result.method}</Fact>
            <Fact name="Tested on">{result.tested}</Fact>
            <Fact name="Learned from">
              {count(data.provenance.records_used)} {data.provenance.record_name}
            </Fact>
            <Fact name="Worked out">{moment(data.provenance.calculated_at)}</Fact>
          </dl>
        </div>
      )}
      {data && !result && !data.reason && (
        <p className="panel-body soft">
          There is nothing to test it on yet. {predicts}
        </p>
      )}
    </Panel>
  )
}

const Fact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div>
    <dt>{name}</dt>
    <dd>{children}</dd>
  </div>
)

function Bars({ measure, bars }: Pick<Result, 'measure' | 'bars'>) {
  return (
    <figure className="model-bars">
      <figcaption className="soft">{measure}</figcaption>
      <ul>
        {bars.map((bar) => (
          <li key={bar.name}>
            <p>
              {bar.name} {bar.note && <span className="soft">{bar.note}</span>}
            </p>
            <Share value={bar.value} />
          </li>
        ))}
      </ul>
    </figure>
  )
}
