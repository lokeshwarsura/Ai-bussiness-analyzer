import { useId, useState } from 'react'
import { Button, Field, Panel, Problem } from '../../components/basics'
import type { Dataset, Schemas, UploadDetail } from '../../lib/api'
import { CURRENCIES } from '../companies/company-form'

type CheckIn = Schemas['CheckIn']
type Question = Schemas['Question']
type Answers = Pick<CheckIn, 'date_format' | 'decimal_mark'> & NonNullable<CheckIn['answers']>

type Props = {
  upload: UploadDetail
  dataset: Dataset
  busy: boolean
  problem?: string
  chooseSheet: (sheet: string) => void
  check: (body: CheckIn) => void
  children?: React.ReactNode
}

/** Which column holds what. Starts from exact name matches; the person decides. */
export function Matching({ upload, dataset, busy, problem, chooseSheet, check, children }: Props) {
  const [mapping, setMapping] = useState(upload.mapping)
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

  function choose(field: string, column: string) {
    const next = { ...mapping }
    if (column) next[field] = column
    else delete next[field]
    setMapping(next)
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

  return (
    <form
      className="form"
      onSubmit={(event) => {
        event.preventDefault()
        const { date_format, decimal_mark, ...others } = answers
        check({
          mapping,
          currency,
          date_format,
          decimal_mark,
          answers: others,
          tax: hasMoney ? tax : null,
        })
      }}
    >
      {upload.status === 'needs_answer' && questions.length > 0 && (
        <Panel title="What we cannot tell from the file">
          <div className="panel-body form">
            {questions.map((question) =>
              question.field === 'statuses' ? (
                <Statuses
                  key={question.field}
                  question={question}
                  chosen={answers.statuses ?? {}}
                  choose={(statuses) => setAnswers({ ...answers, statuses })}
                />
              ) : (
                <fieldset key={question.field}>
                  <legend className="legend">{question.prompt}</legend>
                  <Options
                    name={question.field}
                    options={question.options}
                    chosen={answers[question.field]}
                    choose={(value) => setAnswers({ ...answers, [question.field]: value })}
                  />
                </fieldset>
              ),
            )}
            <div className="form-actions">
              <Button type="submit" look="main" busy={busy}>
                Check the file with these answers
              </Button>
            </div>
          </div>
        </Panel>
      )}

      <Panel title="Match your columns">
        <div className="panel-body">
          <div className="short-fields">
            {upload.sheets.length > 1 && (
              <Field label="Sheet">
                {(field) => (
                  <select
                    {...field}
                    value={upload.sheet ?? ''}
                    disabled={busy}
                    onChange={(event) => chooseSheet(event.target.value)}
                  >
                    {upload.sheets.map((sheet) => (
                      <option key={sheet}>{sheet}</option>
                    ))}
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
          <div className="matches">
            {dataset.fields.map((field) => {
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
                  choose={(column) => choose(field.key, column)}
                />
              )
            })}
          </div>
          {unused.length > 0 && (
            <p className="soft">Columns we will not import: {unused.join(', ')}.</p>
          )}
        </div>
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

type OptionsProps = {
  name: string
  options: Question['options']
  chosen: string | null | undefined
  choose: (value: string) => void
}

/** Nothing is chosen beforehand, so no answer is given by accident. */
function Options({ name, options, chosen, choose }: OptionsProps) {
  return options.map((option) => (
    <label key={option.value} className="choice">
      <input
        type="radio"
        name={name}
        required
        checked={chosen === option.value}
        onChange={() => choose(option.value)}
      />
      <span>{option.label}</span>
    </label>
  ))
}

type StatusesProps = {
  question: Question
  chosen: Record<string, boolean>
  choose: (statuses: Record<string, boolean>) => void
}

function Statuses({ question, chosen, choose }: StatusesProps) {
  const written = (status: string) => {
    if (!(status in chosen)) return null
    return chosen[status] ? 'yes' : 'no'
  }
  return (
    <fieldset>
      <legend className="legend">{question.prompt}</legend>
      {question.items.map((item) => (
        <fieldset key={item.value} className="status-choice">
          <legend>{item.label}</legend>
          <Options
            name={`status ${item.value}`}
            options={question.options}
            chosen={written(item.value)}
            choose={(value) => choose({ ...chosen, [item.value]: value === 'yes' })}
          />
        </fieldset>
      ))}
    </fieldset>
  )
}

type MatchProps = {
  field: Schemas['FieldOut']
  required: boolean
  note: string | false
  upload: UploadDetail
  column: string
  choose: (column: string) => void
}

function Match({ field, required, note, upload, column, choose }: MatchProps) {
  const id = useId()
  const position = upload.columns.indexOf(column)
  const samples = upload.sample.map((row) => row[position]).filter(Boolean)
  return (
    <div className="match">
      <div>
        <label htmlFor={id}>
          {field.label}
          {note && <span className="field-optional"> ({note})</span>}
        </label>
        {field.help && (
          <p className="field-hint" id={`${id}-help`}>
            {field.help}
          </p>
        )}
      </div>
      <select
        id={id}
        value={column}
        required={required}
        aria-describedby={field.help ? `${id}-help` : undefined}
        onChange={(event) => choose(event.target.value)}
      >
        <option value="">Not in this file</option>
        {upload.columns.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      <p className="match-sample">
        {column && (samples.length > 0 ? `Such as ${samples.slice(0, 3).join(', ')}` : 'Empty in the first rows')}
      </p>
    </div>
  )
}
