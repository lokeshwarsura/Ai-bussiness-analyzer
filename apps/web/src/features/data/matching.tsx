import { useId, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Button, Field, Panel, Problem } from '../../components/basics'
import type { Dataset, Schemas, UploadDetail } from '../../lib/api'
import { count, listed, moment } from '../../lib/format'
import { CURRENCIES } from '../companies/company-form'
import { Contents } from './contents'
import { Match } from './match'
import { Questions, said } from './questions'
import type { Answers } from './questions'

type CheckIn = Schemas['CheckIn']

type Props = {
  upload: UploadDetail
  dataset: Dataset
  kinds: Dataset[]
  busy: boolean
  problem?: string
  change: (layout: Schemas['LayoutIn']) => void
  check: (body: CheckIn) => void
  children?: ReactNode
}

const without = (key: string, from: Record<string, string>) =>
  Object.fromEntries(Object.entries(from).filter(([name]) => name !== key))

type Fields = Pick<Dataset, 'fields' | 'one_of'>

/**
 * The fields in the order that needs attention. It is about the file as it was
 * read, not about what is chosen now, so that nothing moves while a person chooses.
 */
function sorted(upload: UploadDetail, { fields, one_of }: Fields) {
  const known = (key: string) => key in upload.mapping || key in upload.fixed_values
  const needed = ({ key, required }: Schemas['FieldOut']) =>
    required ||
    key in upload.unclear ||
    one_of.some((keys) => keys.includes(key) && !keys.some(known))
  const open = fields.filter((field) => !known(field.key))
  return {
    choose: open.filter(needed),
    found: fields.filter((field) => known(field.key)),
    missing: open.filter((field) => !needed(field)),
  }
}

type RowIs = NonNullable<Answers['row_is']>

/** What the columns say about a row, if they do. With a product it is a line of an
 * order, or a sale of its own when no column can be the order number. A category
 * says the same. A quantity does not: it can be how many items the whole order has. */
function rowShown({ mapping, unclear }: UploadDetail): RowIs | undefined {
  const shows = (key: string) => key in mapping || key in unclear
  if (shows('line_number')) return 'line'
  if (shows('product') || shows('category')) return shows('order_id') ? 'line' : 'sale'
}

const ROW_HINTS: Record<RowIs, string> = {
  line: 'A line has one product and its quantity. An order can have several lines.',
  order: 'Quantities, profit and product figures will leave these orders out.',
  sale:
    'Each row counts as one order. If a column holds order numbers, choose “One line of an order”.',
}

/** The fields that a file has when its rows are this. Until the person says it,
 * only those that every kind has. */
function fieldsOf(dataset: Dataset, row_is: Answers['row_is']): Fields {
  const { order_fields, sale_fields } = dataset
  if (!order_fields || row_is === 'line') return dataset
  const fields = (row_is === 'sale' && sale_fields) || order_fields
  const has = (key: string) => fields.some((field) => field.key === key)
  const one_of = dataset.one_of.map((keys) => keys.filter(has)).filter((keys) => keys.length > 0)
  return { fields, one_of }
}

/** Which column holds what. Starts from what the app found; the person decides. */
export function Matching(props: Props) {
  const { upload, dataset, kinds, busy, problem, change, check, children } = props
  const [mapping, setMapping] = useState(upload.mapping)
  const [typed, setTyped] = useState(upload.fixed_values)
  const [currency, setCurrency] = useState(upload.currency)
  const [tax, setTax] = useState(upload.tax)
  const [answers, setAnswers] = useState<Answers>({
    ...upload.answers,
    ...(dataset.order_fields && {
      row_is: upload.answers.row_is ?? rowShown(upload),
    }),
    date_format: upload.date_format as Answers['date_format'],
    decimal_mark: upload.decimal_mark as Answers['decimal_mark'],
  })
  const [questions, setQuestions] = useState(upload.questions)
  const shown = fieldsOf(dataset, answers.row_is)
  const used = Object.fromEntries(
    Object.entries(mapping).filter(([key]) => shown.fields.some((field) => field.key === key)),
  )
  const hasMoney = shown.fields.some((field) => field.money && used[field.key])
  const unused = upload.columns.filter((column) => !Object.values(used).includes(column))
  const { choose: open, found, missing } = sorted(upload, shown)

  /** The questions and answers were about the old choices, and the check asks again. */
  function askAgain(row_is: Answers['row_is'], keepStatuses: boolean) {
    setQuestions(questions.filter(({ field }) => keepStatuses && field === 'statuses'))
    setAnswers({ row_is, ...(keepStatuses && { statuses: answers.statuses }) })
  }

  function choose(field: string, column: string) {
    setMapping(column ? { ...mapping, [field]: column } : without(field, mapping))
    setTyped(without(field, typed))
    // Which statuses are sales is long to answer, and only depends on two columns.
    askAgain(answers.row_is, !['status', 'order_id'].includes(field))
  }

  /** The other columns that would do instead of this one, if there are any. */
  function insteadOf(key: string) {
    const group = shown.one_of.find((keys) => keys.length > 1 && keys.includes(key))
    return group && { open: !group.some((item) => mapping[item]), keys: group }
  }

  function match(field: Schemas['FieldOut']) {
    const group = insteadOf(field.key)
    const others = shown.fields.filter(
      ({ key }) => key !== field.key && group?.keys.includes(key),
    )
    return (
      <Match
        key={field.key}
        field={field}
        required={field.required || !!group?.open}
        note={
          others.length > 0
            ? `or ${others.map(({ label }) => label).join(' or ')}`
            : !field.required && 'optional'
        }
        upload={upload}
        column={mapping[field.key] ?? ''}
        typed={typed[field.key]}
        choose={(column) => choose(field.key, column)}
        type={(value) => {
          setMapping(without(field.key, mapping))
          setTyped({ ...typed, [field.key]: value })
        }}
      />
    )
  }

  return (
    <form
      className="form"
      onSubmit={(event) => {
        event.preventDefault()
        const { date_format, decimal_mark, ...others } = answers
        check({
          dataset: dataset.key,
          sheet: upload.sheet,
          heading_row: upload.heading_row,
          mapping: used,
          fixed_values: typed,
          currency,
          date_format,
          decimal_mark,
          answers: others,
          tax: hasMoney ? tax : null,
        })
      }}
    >
      {upload.status === 'needs_answer' && questions.length > 0 && (
        <Questions questions={questions} answers={answers} busy={busy} answer={setAnswers} />
      )}
      {upload.status === 'draft' &&
        (upload.started_from ? (
          <Earlier from={upload.started_from} answers={answers} ask={() => setAnswers({})} />
        ) : (
          <Recognised
            upload={upload}
            dataset={dataset}
            kinds={kinds}
            used={upload.columns.length - unused.length}
          />
        ))}

      <Panel title="Your file">
        <div className="panel-body short-fields">
          <Contents upload={upload} kinds={kinds} busy={busy} change={change} />
          {dataset.order_fields && (
            <Field
              label="What is one row of this file?"
              hint={ROW_HINTS[answers.row_is ?? 'line']}
            >
              {(field) => (
                <select
                  {...field}
                  required
                  value={answers.row_is ?? ''}
                  onChange={(event) =>
                    askAgain((event.target.value || undefined) as Answers['row_is'], true)
                  }
                >
                  <option value="">Choose</option>
                  <option value="line">One line of an order</option>
                  <option value="order">One whole order</option>
                  <option value="sale">One sale, no order number</option>
                </select>
              )}
            </Field>
          )}
          {dataset.uses_currency && (
            <Field
              label="Currency of the amounts"
              hint={mapping.currency && `Only for rows where ${mapping.currency} is empty.`}
            >
              {(field) => (
                <select
                  {...field}
                  value={currency}
                  onChange={(event) => setCurrency(event.target.value)}
                >
                  {CURRENCIES.map(({ code, name }) => (
                    <option key={code} value={code}>
                      {code}, {name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          )}
          {hasMoney && (
            <Field
              label="Do the amounts include tax?"
              hint="Such as GST or VAT. Files with tax and files without it do not add up."
            >
              {(field) => (
                <select
                  {...field}
                  required
                  value={tax ?? ''}
                  onChange={(event) => setTax((event.target.value || null) as typeof tax)}
                >
                  <option value="">Choose</option>
                  <option value="included">Yes, tax is included</option>
                  <option value="excluded">No, they are before tax</option>
                  <option value="unknown">I do not know</option>
                </select>
              )}
            </Field>
          )}
        </div>
      </Panel>

      <Panel title="Match your columns">
        <Matches title="Please choose">{open.map(match)}</Matches>
        <Matches title="Found in your file">{found.map(match)}</Matches>
        <Matches
          title="Not found in your file"
          hint="Leave these empty, or choose the column that holds them."
        >
          {missing.map(match)}
        </Matches>
        {unused.length > 0 && (
          <p className="matches-rest">Columns we will not import: {unused.join(', ')}.</p>
        )}
      </Panel>

      {problem && <Problem>{problem}</Problem>}
      <div className="form-actions">
        <Button type="submit" look="main" busy={busy}>
          Check the file
        </Button>
        {children}
      </div>
    </form>
  )
}

type MatchesProps = { title: string; hint?: string; children: ReactNode[] }

function Matches({ title, hint, children }: MatchesProps) {
  const id = useId()
  if (children.length === 0) return null
  return (
    <div className="matches" role="group" aria-labelledby={id}>
      <h3 id={id}>{title}</h3>
      {hint && <p className="soft">{hint}</p>}
      {children}
    </div>
  )
}

type RecognisedProps = Pick<Props, 'upload' | 'dataset' | 'kinds'> & { used: number }

function Recognised({ upload, dataset, kinds, used }: RecognisedProps) {
  const best = upload.guesses.find((guess) => guess.fits)
  const name = dataset.label.toLowerCase()
  const all = upload.columns.length
  const other = kinds.find((kind) => kind.key === best?.dataset)?.label.toLowerCase()
  const lacks = upload.guesses.some(
    (guess) => guess.dataset === dataset.key && guess.missing.length > 0,
  )
  if (upload.guesses.some((guess) => guess.fits && guess.dataset === dataset.key)) {
    return (
      <div className="notice">
        <p>
          This looks like {name}. We can use{' '}
          {used === all ? `all ${count(all)}` : `${count(used)} of its ${count(all)}`} columns. See
          if they are right, then check the file. Nothing is imported yet.
        </p>
      </div>
    )
  }
  return (
    <div className="notice notice-warn">
      <p>
        {other && `This looks more like ${other} than ${name}. `}
        {!other && lacks && `We did not find every column that ${name} needs. `}
        {!other && !lacks && `We cannot tell whether this file holds ${name}. `}
        Please choose the columns below, or change what the file contains.
      </p>
    </div>
  )
}

type EarlierProps = {
  from: Schemas['StartedFrom']
  answers: Answers
  ask: () => void
}

/** The choices of the last import with the same columns, for the person to check. */
function Earlier({ from, answers, ask }: EarlierProps) {
  const company = useCompany()
  const lines = said(answers)
  return (
    <div className="notice">
      <div className="notice-text">
        <p>
          This file has the same columns as{' '}
          <Link to={companyPath(company, `/data/uploads/${from.id}`)}>{from.filename}</Link>,
          imported {moment(from.committed_at)}, so we start from the same choices.
        </p>
        {lines.length > 0 && (
          <ul className="bullets">
            {lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
        {from.new_fields.length > 0 && (
          <p>The app can use more of it now: {listed(from.new_fields)}.</p>
        )}
      </div>
      {lines.length > 0 && <Button onClick={ask}>Ask me again</Button>}
    </div>
  )
}
