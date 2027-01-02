import { useId, useState } from 'react'
import { Share } from '../../components/analysis'
import { Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { HowItWorks } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { count, longDay, plural } from '../../lib/format'
import type { Scope } from '../../lib/scope'

type Themes = Schemas['ReviewThemes']

const TITLE = 'What reviews say'

/** How the moods were found, and the words that go with them. */
export function Read({ data }: { data: Themes }) {
  return (
    <Panel title={TITLE} aside={<HowItWorks label={TITLE} provenance={data.provenance} />}>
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
      <div className="split">
        <ThemeList mood="unhappy" total={data.unhappy} themes={data.unhappy_themes} />
        <ThemeList mood="happy" total={data.happy} themes={data.happy_themes} />
      </div>
    </Panel>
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

type ProductsProps = { data: Themes; scope: Scope }

export function ReviewedProducts({ data, scope }: ProductsProps) {
  const [page, setPage] = useState(1)
  const { products: rows, reviewed_products: all, rating_scale: scale } = data
  const chosen = scope.params.get('product')
  return (
    <Panel title="Reviews by product">
      {all > rows.length && (
        <p className="panel-body soft">
          The {count(rows.length)} products with the most unhappy reviews, of {count(all)}.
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
                  <button
                    type="button"
                    className="link-button"
                    title="Show only its reviews in the list below"
                    aria-pressed={chosen === row.product}
                    onClick={() =>
                      scope.change({ product: chosen === row.product ? null : row.product })
                    }
                  >
                    {row.name ?? row.product}
                  </button>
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
    </Panel>
  )
}
