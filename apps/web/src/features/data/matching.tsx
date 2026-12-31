import { useId, useState } from 'react'
import { Button, Field, Panel, Problem } from '../../components/basics'
import type { Dataset, Schemas, UploadDetail } from '../../lib/api'
import { CURRENCIES } from '../companies/company-form'

type CheckIn = Schemas['CheckIn']
type Answers = Pick<CheckIn, 'date_format' | 'decimal_mark'>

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
  const [answers, setAnswers] = useState<Answers>({
    date_format: upload.date_format as Answers['date_format'],
    decimal_mark: upload.decimal_mark as Answers['decimal_mark'],
  })
  const unused = upload.columns.filter((column) => !Object.values(mapping).includes(column))

  function choose(field: string, column: string) {
    const next = { ...mapping }
    if (column) next[field] = column
    else delete next[field]
    setMapping(next)
    // The answers were about the old columns.
    setAnswers({ date_format: null, decimal_mark: null })
  }

  return (
    <form
      className="form"
      onSubmit={(event) => {
        event.preventDefault()
        check({ mapping, currency, ...answers })
      }}
    >
      {upload.status === 'needs_answer' && (
        <Panel title="One thing we cannot tell from the file">
          <div className="panel-body form">
            {upload.questions.map((question) => (
              <fieldset key={question.field}>
                <legend className="legend">{question.prompt}</legend>
                {question.options.map((option) => (
                  <label key={option.value} className="choice">
                    <input
                      type="radio"
                      name={question.field}
                      required
                      checked={answers[question.field] === option.value}
                      onChange={() => setAnswers({ ...answers, [question.field]: option.value })}
                    />
                    <span>{option.label}</span>
                  </label>
                ))}
              </fieldset>
            ))}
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
              <Field label="Currency of the amounts">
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
          </div>
          <div className="matches">
            {dataset.fields.map((field) => (
              <Match
                key={field.key}
                field={field}
                upload={upload}
                column={mapping[field.key] ?? ''}
                choose={(column) => choose(field.key, column)}
              />
            ))}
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

type MatchProps = {
  field: Schemas['FieldOut']
  upload: UploadDetail
  column: string
  choose: (column: string) => void
}

function Match({ field, upload, column, choose }: MatchProps) {
  const id = useId()
  const position = upload.columns.indexOf(column)
  const samples = upload.sample.map((row) => row[position]).filter(Boolean)
  return (
    <div className="match">
      <div>
        <label htmlFor={id}>
          {field.label}
          {!field.required && <span className="field-optional"> (optional)</span>}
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
        required={field.required}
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
