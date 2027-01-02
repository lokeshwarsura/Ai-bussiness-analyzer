import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useCompany } from '../../app/company'
import { Search } from '../../components/analysis'
import { Button, ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { analyses, MOODS } from '../../lib/analyses'
import type { Mood } from '../../lib/analyses'
import type { Schemas } from '../../lib/api'
import { count, longDay, plural } from '../../lib/format'
import type { Scope } from '../../lib/scope'
import { MoodMark } from './moods'

const SIZE = 10

type Props = { scope: Scope; products: Schemas['ReviewedProduct'][] }

/** The reviews themselves, so that every count above can be looked into. */
export function SingleReviews({ scope: { params, change }, products }: Props) {
  const company = useCompany()
  const wanted = params.get('mood') ?? ''
  const mood = wanted in MOODS ? (wanted as Mood) : undefined
  const product = params.get('product') ?? undefined
  const search = params.get('q') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)
  const list = useQuery(
    analyses.singleReviews(company.id, {
      ...(mood && { mood }),
      ...(product && { product }),
      ...(search && { search }),
      limit: SIZE,
      offset: (page - 1) * SIZE,
    }),
  )
  const { data } = list
  const rows = data?.reviews ?? []
  const name = products.find((item) => item.product === product)?.name ?? product
  return (
    <Panel
      title="Single reviews"
      anchor="reviews"
      aside={
        <div className="panel-tools">
          {product && (
            <button
              type="button"
              className="chosen-item"
              aria-label={`Remove ${name}`}
              onClick={() => change({ product: null })}
            >
              {name}
              <X size={16} aria-hidden="true" />
            </button>
          )}
          <label className="inline-field">
            Mood
            <select
              name="mood"
              value={mood ?? ''}
              onChange={(event) => change({ mood: event.target.value || null })}
            >
              <option value="">All</option>
              {Object.entries(MOODS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
      }
    >
      <Search label="Find in the reviews" value={search} search={(q) => change({ q })} />
      {list.isPending && <Loading shape="rows" lines={SIZE} />}
      {list.isError && <ErrorBox error={list.error} retry={() => void list.refetch()} />}
      {data && data.total === 0 && (
        <div className="panel-body">
          <p>No review matches.</p>
          <Button onClick={() => change({ mood: null, product: null, q: null })}>
            Show all reviews
          </Button>
        </div>
      )}
      {data && data.total > 0 && (
        <p className="panel-body soft" role="status">
          {plural(data.total, 'review', 'reviews')}
        </p>
      )}
      {rows.length > 0 && (
        <div className={list.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Review</th>
                <th scope="col">Mood</th>
                <th scope="col">Rating</th>
                <th scope="col">Product</th>
                <th scope="col">Date</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                // A review has no number of its own, and two can say the same.
                <tr key={`${row.product} ${row.day} ${index}`}>
                  <th scope="row" className="long-text">
                    {row.text}
                    {row.cut && '…'}
                  </th>
                  <td>
                    <MoodMark mood={row.mood ?? 'not_judged'} />
                    {row.from_words && <span className="cell-note">Estimated from its words</span>}
                  </td>
                  <td>
                    {row.rating === null ? (
                      <span className="soft">None</span>
                    ) : (
                      `${count(row.rating)}${row.scale ? ` out of ${row.scale}` : ''}`
                    )}
                  </td>
                  <td>{row.name ?? row.product}</td>
                  <td className="date">
                    {row.day ? longDay(row.day) : <span className="soft">Not recorded</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label="Pages of reviews"
          page={page}
          size={SIZE}
          total={data.total}
          turn={(next) => change({ page: String(next) })}
        />
      )}
    </Panel>
  )
}
