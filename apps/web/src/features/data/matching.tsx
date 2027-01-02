import { useId, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Button, Field, Panel, Problem } from '../../components/basics'
import type { Dataset, Schemas, UploadDetail } from '../../lib/api'
import { moment } from '../../lib/format'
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

/**
 * The fields in the order that needs attention. It is about the file as it was
 * read, not about what is chosen now, so that nothing moves while a person chooses.
 */
function sorted(upload: UploadDetail, dataset: Dataset) {
  const known = (key: string) => key in upload.mapping || key in upload.fixed_values
  const needed = ({ key, required }: Schemas['FieldOut']) =>
    required ||
    key in upload.unclear ||
    dataset.one_of.some((keys) => keys.includes(key) && !keys.some(known))
  const open = dataset.fields.filter((field) => !known(field.key))
  return {
    choose: open.filter(needed),
    found: dataset.fields.filter((field) => known(field.key)),
    missing: open.filter((field) => !needed(field)),
  }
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
    date_format: upload.date_format as Answers['date_format'],
    decimal_mark: upload.decimal_mark as Answers['decimal_mark'],
  })
  const [questions, setQuestions] = useState(upload.questions)
  const hasMoney = dataset.fields.some((field) => field.money && mapping[field.key])
  const unused = upload.columns.filter((column) => !Object.values(mapping).includes(column))
  const { choose: open, found, missing } = sorted(upload, dataset)

  function choose(field: string, column: string) {
    setMapping(column ? { ...mapping, [field]: column } : without(field, mapping))
    setTyped(without(field, typed))
    // The questions and answers were about the old columns, and the check asks again.
    // Which statuses are sales is long to answer, and only depends on two columns.
    const kept = ['status', 'order_id'].includes(field) ? [] : ['statuses']
    setQuestions(questions.filter((question) => kept.includes(question.field)))
    setAnswers(kept.length > 0 ? { statuses: answers.statuses } : {})
  }

  /** The other columns that would do instead of this one, if there are any. */
  function insteadOf(key: string) {
    const group = dataset.one_of.find((keys) => keys.length > 1 && keys.includes(key))
    return group && { open: !group.some((item) => mapping[item]), keys: group }
  }

  function match(field: Schemas['FieldOut']) {
    const group = insteadOf(field.key)
    const others = dataset.fields.filter(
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
          mapping,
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
          <Recognised upload={upload} dataset={dataset} kinds={kinds} />
        ))}

      <Panel title="Your file">
        <div className="panel-body short-fields">
          <Contents upload={upload} kinds={kinds} busy={busy} change={change} />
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

type RecognisedProps = Pick<Props, 'upload' | 'dataset' | 'kinds'>

function Recognised({ upload, dataset, kinds }: RecognisedProps) {
  const best = upload.guesses.find((guess) => guess.fits)
  const name = dataset.label.toLowerCase()
  const other = kinds.find((kind) => kind.key === best?.dataset)?.label.toLowerCase()
  if (upload.guesses.some((guess) => guess.fits && guess.dataset === dataset.key)) {
    return (
      <div className="notice">
        <p>
          This looks like {name}. See if the columns below are right, then check the file. Nothing
          is imported yet.
        </p>
      </div>
    )
  }
  return (
    <div className="notice notice-warn">
      <p>
        {other
          ? `This looks more like ${other} than ${name}. `
          : `We did not find every column that ${name} needs. `}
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
      </div>
      {lines.length > 0 && <Button onClick={ask}>Ask me again</Button>}
    </div>
  )
}
