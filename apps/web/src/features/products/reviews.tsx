import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { RunState, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { HowItWorks } from '../../components/working'
import { analyses } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { count, longDay, plural } from '../../lib/format'

type Themes = Schemas['ReviewThemes']

const TITLE = 'What reviews say'

/** All reviews, whatever the period: most companies have few of them.
 * `onlyWithData` leaves the panel out instead of asking for a file. */
export function ReviewsPanel({ onlyWithData }: { onlyWithData?: boolean }) {
  const company = useCompany()
  const reviews = useQuery(analyses.reviews(company.id))
  const { data } = reviews
  if (onlyWithData && (reviews.isPending || data?.state === 'no_data')) return null
  return (
    <Panel title={TITLE} aside={data && <HowItWorks label={TITLE} provenance={data.provenance} />}>
      {reviews.isPending && <Loading lines={6} />}
      {reviews.isError && <ErrorBox error={reviews.error} retry={() => void reviews.refetch()} />}
      {data && <RunState kind="review_themes" data={data} />}
      {data && data.state === 'ready' && !data.reason && <Read data={data} />}
    </Panel>
  )
}

function Read({ data }: { data: Themes }) {
  const moods = [
    ['Happy', data.happy, data.happy_share],
    ['Mixed', data.mixed, data.mixed_share],
    ['Unhappy', data.unhappy, data.unhappy_share],
  ] as const
  return (
    <>
      <p className="panel-body soft">
        {data.rated === data.reviews
          ? `All ${plural(data.reviews, 'review', 'reviews')} in your files have a rating`
          : `${count(data.rated)} of the ${plural(data.reviews, 'review', 'reviews')} in your files have a rating${data.unclear_ratings > 0 ? ' that can be used' : ''}`}
        , which decides whether they are happy, mixed or unhappy.
        {data.unclear_ratings > 0 &&
          ` ${plural(data.unclear_ratings, 'rating', 'ratings')} could not be used, because they are above 10 or it is not clear whether they are out of 5 or out of 10.`}
        {data.estimated > 0 &&
          ` ${count(data.estimated)} without a ${data.unclear_ratings > 0 ? 'usable ' : ''}rating were judged by their words, which is an estimate.`}
        {data.estimated > 0 &&
          data.compared > 0 &&
          ` On reviews with both, the words and the rating agreed ${count(data.agreed)} of ${count(data.compared)} times.`}
        {data.not_judged > 0 && ` ${count(data.not_judged)} could not be judged.`}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Mood</th>
              <th scope="col" className="number">
                Reviews
              </th>
              <th scope="col">Share</th>
            </tr>
          </thead>
          <tbody>
            {moods.map(([mood, number, share]) => (
              <tr key={mood}>
                <th scope="row">{mood}</th>
                <td className="number">{count(number)}</td>
                <td className="share">
                  <Share value={share} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="split">
        <ThemeList mood="unhappy" total={data.unhappy} themes={data.unhappy_themes} />
        <ThemeList mood="happy" total={data.happy} themes={data.happy_themes} />
      </div>
      <ByProduct rows={data.products} of={data.reviewed_products} scale={data.rating_scale} />
    </>
  )
}

type ListProps = { mood: 'happy' | 'unhappy'; total: number; themes: Themes['unhappy_themes'] }

function ThemeList({ mood, total, themes }: ListProps) {
  const id = useId()
  return (
    <section aria-labelledby={id}>
      <h3 className="panel-sub" id={id}>
        In {mood} reviews more than in others
      </h3>
      {themes.length === 0 && <p className="panel-body soft">No words stand out.</p>}
      <ul className="themes">
        {themes.map((theme) => (
          <li key={theme.term}>
            <strong>{theme.term}</strong>{' '}
            <span className="soft">
              in {count(theme.reviews)} of {plural(total, `${mood} review`, `${mood} reviews`)}
            </span>
            {theme.quotes.slice(0, 1).map((quote) => (
              <blockquote key={quote.text}>
                {quote.text}
                {quote.cut && '…'}
                <span className="cell-note">
                  {[
                    quote.product,
                    quote.rating && quote.scale && `${count(quote.rating)} out of ${quote.scale}`,
                    quote.day && longDay(quote.day),
                  ]
                    .filter(Boolean)
                    .join(', ')}
                </span>
              </blockquote>
            ))}
          </li>
        ))}
      </ul>
    </section>
  )
}

const SIZE = 10

type ByProductProps = { rows: Themes['products']; of: number; scale: number | null }

function ByProduct({ rows, of, scale }: ByProductProps) {
  const [page, setPage] = useState(1)
  return (
    <>
      <h3 className="panel-sub by-product">Reviews by product</h3>
      {of > rows.length && (
        <p className="panel-body soft">
          The {count(rows.length)} products with the most unhappy reviews, of {count(of)}.
        </p>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Product</th>
              <th scope="col" className="number">
                Reviews
              </th>
              <th scope="col" className="number">
                Average rating{scale && ` out of ${scale}`}
              </th>
              <th scope="col" className="number">
                Unhappy
              </th>
              <th scope="col">Share unhappy</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice((page - 1) * SIZE, page * SIZE).map((row) => (
              <tr key={row.product}>
                <th scope="row">
                  {row.name ?? row.product}
                  {row.name && <span className="cell-note">{row.product}</span>}
                </th>
                <td className="number">{count(row.reviews)}</td>
                <td className="number">
                  {row.average_rating ?? <span className="soft">Not available</span>}
                </td>
                <td className="number">{count(row.unhappy)}</td>
                <td className="share">
                  <Share value={row.unhappy_share} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager
        label="Pages of reviewed products"
        page={page}
        size={SIZE}
        total={rows.length}
        turn={setPage}
      />
    </>
  )
}
