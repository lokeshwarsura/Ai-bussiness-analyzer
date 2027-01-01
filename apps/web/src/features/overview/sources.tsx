import { useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { money, percent, plural } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { FILTER_LABELS, filterName, keepPeriod } from '../../lib/scope'
import type { Dimension, Scope } from '../../lib/scope'

const NAMED: Record<Dimension, string> = {
  product: 'a product',
  category: 'a category',
  region: 'a region',
  channel: 'a channel',
  salesperson: 'a salesperson',
  payment_method: 'a payment method',
  customer_type: 'a type of customer',
  campaign: 'a campaign',
}
const either = new Intl.ListFormat('en-GB', { type: 'disjunction' })

/** Where the revenue came from: lists that each add up to it. */
export function Sources({ scope }: { scope: Scope }) {
  const company = useCompany()
  const found = useQuery(metrics.splits(company.id, scope.query))
  const { data } = found
  return (
    <Panel
      title="Where the revenue came from"
      aside={
        data &&
        data.splits.length > 0 && <p className="soft">Press a line to see only those sales</p>
      }
    >
      {found.isPending && <Loading shape="rows" lines={5} />}
      {found.isError && <ErrorBox error={found.error} retry={() => void found.refetch()} />}
      {data && data.splits.length > 0 && (
        <div className={found.isPlaceholderData ? 'accounts-room old' : 'accounts-room'}>
          <div className="accounts" data-lists={data.splits.length}>
            {data.splits.map((split) => (
              <Account key={split.dimension} split={split} currency={data.currency} scope={scope} />
            ))}
          </div>
        </div>
      )}
      {data && (
        <NotRecorded names={data.not_recorded} nothing={data.splits.length === 0} />
      )}
    </Panel>
  )
}

/** What could be here, because a file without these columns is not wrong. */
function NotRecorded({ names, nothing }: { names: Dimension[]; nothing: boolean }) {
  const company = useCompany()
  if (names.length === 0 && !nothing) return null
  const wanted = either.format(names.map((name) => NAMED[name]))
  return (
    <p className="panel-body soft">
      {nothing && 'There is nothing to compare yet. '}
      {names.length > 0 &&
        `Your sales files do not name ${wanted}. A file with such a column adds a list here.`}{' '}
      {nothing && canImport(company) && (
        <Link to={companyPath(company, '/data/new?dataset=sales')}>Add sales</Link>
      )}
    </p>
  )
}

type AccountProps = { split: Schemas['SplitOut']; currency: string; scope: Scope }

/** One list, closed with its total. */
function Account({ split, currency, scope }: AccountProps) {
  const company = useCompany()
  const id = useId()
  const { dimension, groups, others, without_products: whole, total } = split
  const chosen = scope.filters[dimension]
  const label = FILTER_LABELS[dimension]
  const most = Math.max(...[...groups, others, whole].map((part) => Number(part?.share ?? 0)))
  const line = (part: { revenue: string; share: string | null }) => (
    <Amounts revenue={money(part.revenue, currency)} share={part.share} most={most} />
  )
  const rest = { ...scope.filters }
  delete rest[dimension]
  return (
    <section className="account" aria-labelledby={id}>
      <h3 id={id}>{label}</h3>
      <ul>
        {groups.map((group) => {
          const key = group.key ?? ''
          return (
            <li key={key}>
              <button
                type="button"
                className="account-line"
                aria-pressed={chosen === key}
                onClick={() => scope.change({ [dimension]: chosen === key ? null : key })}
              >
                <span className="account-name">{filterName(key)}</span> {line(group)}
              </button>
            </li>
          )
        })}
        {others && (
          <li className="account-line account-rest">
            <Link
              to={companyPath(
                company,
                `/sales${keepPeriod(scope.params, { ...rest, by: dimension })}#breakdown`,
              )}
            >
              {plural(others.groups, 'other', 'others')}
            </Link>{' '}
            {line(others)}
          </li>
        )}
        {whole && (
          <li className="account-line account-rest">
            <span>{plural(whole.orders, 'order', 'orders')} without products</span> {line(whole)}
          </li>
        )}
      </ul>
      <p className="account-total">
        <span>Total</span> <span>{money(total, currency)}</span>
      </p>
    </section>
  )
}

type AmountsProps = { revenue: string; share: string | null; most: number }

/** The longest bar of a list is full, so that small shares can be compared too. */
function Amounts({ revenue, share, most }: AmountsProps) {
  const width = most > 0 ? Math.max(0, (Number(share ?? 0) / most) * 100) : 0
  return (
    <>
      <span className="account-amount">{revenue}</span>{' '}
      {share !== null && (
        <>
          <span className="account-bar">
            <span style={{ width: `${width}%` }} />
          </span>
          <span className="account-share">{percent(share)}</span>
        </>
      )}
    </>
  )
}
