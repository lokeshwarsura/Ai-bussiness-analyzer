import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { CompanyWorking, RunState } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { ChartPanel } from '../../components/chart-panel'
import { Columns } from '../../components/columns'
import { Measures } from '../../components/measures'
import { Page } from '../../components/page'
import { HowItWorks } from '../../components/working'
import { analyses, MOODS } from '../../lib/analyses'
import type { Mood } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { count, longMonth, monthYear, plural } from '../../lib/format'
import { useScope } from '../../lib/scope'
import { LOOKS } from './moods'
import { Read, ReviewedProducts } from './read'
import { SingleReviews } from './single'

type Themes = Schemas['ReviewThemes']

const ALL = 'Mood of your reviews'
const MONTHS = 'Mood by month'

/** All reviews, whatever the period: most companies have few of them. */
export function Sentiment() {
  const company = useCompany()
  const scope = useScope()
  const reviews = useQuery(analyses.reviews(company.id))
  const { data } = reviews
  const ready = data?.state === 'ready' && !data.reason
  return (
    <Page
      title="Sentiment Analysis"
      lead={<p>What people say in their reviews, read from their ratings and their words.</p>}
    >
      <CompanyWorking>
        <Panel
          title={ALL}
          aside={data && <HowItWorks label={ALL} provenance={data.provenance} />}
        >
          {reviews.isPending && <Loading lines={6} />}
          {reviews.isError && (
            <ErrorBox error={reviews.error} retry={() => void reviews.refetch()} />
          )}
          {data && <RunState kind="review_themes" data={data} />}
          {ready && <Totals data={data} />}
        </Panel>
        {ready && (
          <>
            <Months months={data.months} />
            <Read data={data} />
            <ReviewedProducts data={data} scope={scope} />
            <SingleReviews scope={scope} products={data.products} />
          </>
        )}
      </CompanyWorking>
    </Page>
  )
}

function Totals({ data }: { data: Themes }) {
  const mood = (key: 'happy' | 'mixed' | 'unhappy', value: string | null) => ({
    key,
    label: MOODS[key],
    value,
    note: plural(data[key], 'review', 'reviews'),
    reason: 'No review could be judged.',
  })
  return (
    <Measures
      provenance={data.provenance}
      className="strip-below"
      measures={[
        {
          key: 'reviews',
          label: 'Reviews',
          unit: 'count',
          value: String(data.reviews),
          note: data.not_judged > 0 ? `${count(data.not_judged)} could not be judged` : undefined,
        },
        mood('happy', data.happy_share),
        mood('mixed', data.mixed_share),
        mood('unhappy', data.unhappy_share),
      ]}
    />
  )
}

function Months({ months }: { months: Themes['months'] }) {
  if (months.length === 0) {
    return (
      <Panel title={MONTHS}>
        <p className="panel-body soft">
          No review has a date, so they cannot be put in order. Add a column with dates to your
          reviews to see how the mood changes.
        </p>
      </Panel>
    )
  }
  const shown = (Object.keys(MOODS) as Mood[]).filter(
    (mood) => mood !== 'not_judged' || months.some((month) => month.not_judged > 0),
  )
  return (
    <ChartPanel
      title={MONTHS}
      chart={
        <Columns
          label="Reviews by month and mood"
          places={months.map((month) => month.month)}
          parts={shown.map((mood) => ({
            key: mood,
            name: MOODS[mood],
            colour: LOOKS[mood].colour,
            values: months.map((month) => month[mood]),
          }))}
          below={(index) => monthYear(months[index]!.month)}
          heading={(index) => longMonth(months[index]!.month)}
        />
      }
      table={
        <table>
          <thead>
            <tr>
              <th scope="col">Month</th>
              {shown.map((mood) => (
                <th key={mood} scope="col" className="number">
                  {MOODS[mood]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {months.toReversed().map((month) => (
              <tr key={month.month}>
                <th scope="row">{longMonth(month.month)}</th>
                {shown.map((mood) => (
                  <td key={mood} className="number">
                    {count(month[mood])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}
