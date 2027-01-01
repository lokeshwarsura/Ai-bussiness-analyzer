import { createContext, useContext, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { TrendingDown, TrendingUp } from 'lucide-react'
import type { Figure, Schemas } from '../lib/api'
import { count, figure as written, moment, percent, points, range } from '../lib/format'
import { Dialog } from './basics'

type Comparison = NonNullable<Figure['comparisons']>[number]

/** For a full year both comparisons cover the same days, so one is enough. */
function distinct(comparisons: Figure['comparisons'] = []) {
  const [previous, lastYear] = comparisons
  const same = previous && lastYear && previous.period.start === lastYear.period.start
  return same ? [lastYear] : comparisons
}

const BASIS = { previous_period: 'the period before', last_year: 'last year' } as const

const LOWER_IS_BETTER = new Set(['churn'])
// Spending less can be a saving or a lost chance.
const NEITHER_IS_BETTER = new Set(['spend'])

type ChangeProps = {
  change: string | null | undefined
  unit?: Comparison['change_unit']
  /** Which figure changed: less churn is good news, less revenue is not. */
  of?: string
}

/** The sign and the arrow say which way it went, the colour whether that is good. */
export function Change({ change, unit, of = '' }: ChangeProps) {
  if (change == null) return null
  const number = Number(change)
  const size = unit === 'points' ? points(change) : percent(change)
  const Icon = number < 0 ? TrendingDown : TrendingUp
  const better = number > 0 !== LOWER_IS_BETTER.has(of)
  const neutral = number === 0 || NEITHER_IS_BETTER.has(of)
  const look = neutral ? 'change' : better ? 'change change-better' : 'change change-worse'
  return (
    <span className={look}>
      {number !== 0 && <Icon size={16} aria-hidden="true" />}
      {number > 0 ? `+${size}` : size}
    </span>
  )
}

type Links = {
  /** Where the orders behind a figure or table are listed, given its dates. Left
   * out when the figures do not come from orders. */
  ordersLink?: (period: Schemas['PeriodOut'], figure?: Figure) => string
  uploadLink: (id: string) => string
  /** Where to add a missing kind of file. Left out for people who cannot. */
  addLink?: (dataset: string) => string
}

/** A figure, a table whose rows all come from the same place, or a figure that is
 * already written out. */
type Explained = {
  label: string
  provenance: Schemas['Provenance']
  figure?: Figure
  text?: string
}
type Show = { open: (shown: Explained) => void; addLink?: Links['addLink'] }

export const WorkingContext = createContext<Show>({ open: () => {} })

export function WorkingProvider({ children, ...links }: Links & { children: ReactNode }) {
  const { key } = useLocation()
  // Tied to the place it was opened in, so following a link closes the panel.
  const [shown, setShown] = useState<(Explained & { at: string }) | null>(null)
  return (
    <WorkingContext
      value={{ open: (item) => setShown({ ...item, at: key }), addLink: links.addLink }}
    >
      {children}
      {shown?.at === key && (
        <Dialog side title="How this was worked out" close={() => setShown(null)}>
          <Working {...shown} {...links} />
        </Dialog>
      )}
    </WorkingContext>
  )
}

/** For a table: the same explanation that a single figure gives when clicked. */
export function HowItWorks({ label, provenance }: Explained) {
  const { open } = useContext(WorkingContext)
  return (
    <button type="button" className="trace" onClick={() => open({ label, provenance })}>
      How this was worked out<span className="visually-hidden">: {label}</span>
    </button>
  )
}

const shownValue = ({ value, unit, currency }: Figure) =>
  value === null ? 'Not available' : written(value, unit, currency)

/** Money in two parts. The one after the point is smaller, so that a long amount
 * can be read at a glance and still be exact. */
function parts(figure: Figure) {
  const text = shownValue(figure)
  const point = figure.unit === 'money' ? text.search(/\.\d+$/) : -1
  return point < 0 ? [text, ''] : [text.slice(0, point), text.slice(point)]
}

const FRACTION = 0.7
/** About how wide digits are, measured in their own font size. */
export const ems = (text: string) =>
  [...text].reduce((sum, letter) => sum + (/[.,]/.test(letter) ? 0.22 : 0.57), 0)

function widthOf(figure: Figure) {
  const [whole = '', fraction = ''] = parts(figure)
  return ems(whole) + ems(fraction) * FRACTION
}

type SeveralProps = { figures: Figure[]; className?: string }

/** Figures side by side, all in the size that fits the longest one. */
export function FigureStrip({ figures, className }: SeveralProps) {
  const widest = Math.max(...figures.map(widthOf))
  return (
    <div className={className ? `strip ${className}` : 'strip'}>
      {figures.map((figure) => (
        <FigureView key={figure.key} figure={figure} width={widest} />
      ))}
    </div>
  )
}

/** Figures below each other, like the lines of an account. */
export function FigureLedger({ figures }: { figures: Figure[] }) {
  const widest = Math.max(...figures.map(widthOf))
  return (
    <div className="ledger">
      {figures.map((figure) => (
        <FigureView key={figure.key} figure={figure} width={widest} />
      ))}
    </div>
  )
}

const withoutEarlier = ({ value, comparisons = [] }: Figure) =>
  value !== null && comparisons.length > 0 && comparisons.every((item) => item.value == null)

/** The leading figure with the others beside it, as the head of a statement. That
 * there is no earlier period is said once, because it is true for all of them. */
export function FigureHead({ figures }: { figures: Figure[] }) {
  const [first, ...others] = figures
  const widest = Math.max(...others.map(widthOf))
  if (!first) return null
  return (
    <div className="statement-head">
      <FigureView figure={first} lead />
      {others.map((figure) => (
        <FigureView key={figure.key} figure={figure} width={widest} said={withoutEarlier(first)} />
      ))}
    </div>
  )
}

type FigureProps = {
  figure: Figure
  lead?: boolean
  width?: number
  /** The figure beside it already says that there is no earlier period. */
  said?: boolean
}

/** Every headline number in the product is shown by this component. */
export function FigureView({ figure, lead, width, said }: FigureProps) {
  const { open, addLink } = useContext(WorkingContext)
  const comparisons = distinct(figure.comparisons)
  const shown = comparisons.filter((item) => item.value != null)
  const missing = figure.value === null
  const [whole, fraction] = parts(figure)
  return (
    <div className={lead ? 'figure figure-lead' : 'figure'}>
      <h2 className="figure-label">{figure.label}</h2>
      <button
        type="button"
        className={missing ? 'figure-value figure-missing' : 'figure-value'}
        onClick={() => open({ label: figure.label, provenance: figure.provenance, figure })}
        title="See how this was worked out"
        // Long amounts get smaller instead of breaking over two lines.
        style={{ '--ems': width ?? widthOf(figure) } as CSSProperties}
      >
        {whole}
        {fraction && <span className="fraction">{fraction}</span>}
        <span className="visually-hidden">, see how this was worked out</span>
      </button>
      {missing && <p className="figure-note">{figure.reason}</p>}
      {missing && figure.needs_upload && addLink && (
        <Link className="figure-note" to={addLink(figure.needs_upload)}>
          Add {figure.needs_upload}
        </Link>
      )}
      {figure.coverage && (
        <p className="figure-note">
          Covers {percent(figure.coverage)} of {figure.coverage_of}
        </p>
      )}
      {shown.map((item) => (
        <p className="figure-note" key={item.basis}>
          {item.change == null ? (
            `Was ${written(item.value ?? '', figure.unit, figure.currency)} ${BASIS[item.basis]}`
          ) : (
            <>
              <Change change={item.change} unit={item.change_unit} of={figure.key} /> on{' '}
              {BASIS[item.basis]}
            </>
          )}
        </p>
      ))}
      {!said && withoutEarlier(figure) && (
        <p className="figure-note">No earlier period to compare</p>
      )}
    </div>
  )
}

const TAX: Record<string, string> = {
  included: ', amounts with tax',
  excluded: ', amounts before tax',
}

function Working({ label, provenance, figure, text, ordersLink, uploadLink }: Explained & Links) {
  const value = figure ? shownValue(figure) : text
  return (
    <div className="working">
      <p className="working-label">{label}</p>
      {value && <p className="working-value">{value}</p>}
      {figure?.reason && <p>{figure.reason}</p>}
      <dl>
        <dt>What it means</dt>
        <dd>{provenance.definition}</dd>

        {figure && figure.value !== null && (
          <>
            <dt>Exact value</dt>
            <dd>
              {figure.value}
              {figure.currency && ` ${figure.currency}`}
            </dd>
          </>
        )}

        {provenance.period && (
          <>
            <dt>Dates</dt>
            <dd>{range(provenance.period.start, provenance.period.end)}</dd>
          </>
        )}

        <dt>Rows used</dt>
        <dd>
          {count(provenance.records_used)} {provenance.record_name}
        </dd>

        <dt>Rows left out</dt>
        <dd>
          {provenance.excluded.length === 0 ? (
            'None'
          ) : (
            <ul>
              {provenance.excluded.map((item) => (
                <li key={item.reason}>
                  {item.reason}: {count(item.count)}
                </li>
              ))}
            </ul>
          )}
        </dd>

        <dt>Files</dt>
        <dd>
          {provenance.uploads.length === 0 ? (
            'None yet'
          ) : (
            <ul>
              {provenance.uploads.map((upload) => (
                <li key={upload.id}>
                  <Link to={uploadLink(upload.id)}>{upload.filename}</Link>, import{' '}
                  {upload.version}
                  {upload.tax && TAX[upload.tax]}
                  {Object.entries(upload.typed).map(([field, value]) => (
                    <span key={field} className="cell-note">
                      {field} typed by hand for this file: {value}
                    </span>
                  ))}
                </li>
              ))}
            </ul>
          )}
        </dd>

        {figure &&
          distinct(figure.comparisons).map((item) => (
            <ComparisonRow key={item.basis} item={item} figure={figure} />
          ))}

        <dt>Calculated</dt>
        <dd>{moment(provenance.calculated_at)}</dd>
      </dl>
      {ordersLink && provenance.period && provenance.records_used > 0 && (
        <Link className="button button-main" to={ordersLink(provenance.period, figure)}>
          See the orders behind it
        </Link>
      )}
    </div>
  )
}

function ComparisonRow({ item, figure }: { item: Comparison; figure: Figure }) {
  return (
    <>
      <dt>Compared with {BASIS[item.basis]}</dt>
      <dd>
        {item.value == null ? (
          item.reason
        ) : (
          <>
            {written(item.value, figure.unit, figure.currency)}{' '}
            <Change change={item.change} unit={item.change_unit} of={figure.key} />
          </>
        )}
        <br />
        <span className="soft">{range(item.period.start, item.period.end)}</span>
        {item.value != null && item.reason && <span className="cell-note">{item.reason}</span>}
      </dd>
    </>
  )
}
