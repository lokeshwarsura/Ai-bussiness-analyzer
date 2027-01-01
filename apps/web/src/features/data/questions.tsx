import { Button, Panel } from '../../components/basics'
import type { Schemas } from '../../lib/api'

type CheckIn = Schemas['CheckIn']
type Question = Schemas['Question']
export type Answers = Pick<CheckIn, 'date_format' | 'decimal_mark'> &
  NonNullable<CheckIn['answers']>

type Props = {
  questions: Question[]
  answers: Answers
  busy: boolean
  answer: (answers: Answers) => void
}

export function Questions({ questions, answers, busy, answer }: Props) {
  return (
    <Panel title="What we cannot tell from the file">
      <div className="panel-body form">
        {questions.map((question) =>
          question.field === 'statuses' ? (
            <Statuses
              key={question.field}
              question={question}
              chosen={answers.statuses ?? {}}
              choose={(statuses) => answer({ ...answers, statuses })}
            />
          ) : (
            <fieldset key={question.field}>
              <legend className="legend">{question.prompt}</legend>
              <Options
                name={question.field}
                options={question.options}
                chosen={answers[question.field]}
                choose={(value) => answer({ ...answers, [question.field]: value })}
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

const SAID: { [key in keyof Answers]?: Record<string, string> } = {
  row_is: {
    line: 'Each row is one line of an order.',
    order: 'Each row is one whole order.',
    sale: 'Each row is one sale, without an order number.',
  },
  blank_is: {
    above: 'A row without an order number or date belongs to the one above it.',
    missing: 'Rows without an order number or date are left out.',
  },
  date_format: { dmy: 'Dates start with the day.', mdy: 'Dates start with the month.' },
  decimal_mark: {
    '.': 'Numbers use a decimal point, as in 1,234.50.',
    ',': 'Numbers use a decimal comma, as in 1.234,50.',
  },
  amount_is: { line: 'Amounts are for each row.' },
  price_is: {
    before: 'Prices are from before the discount.',
    after: 'Prices are from after the discount.',
  },
  discount_is: {
    amount: 'Discounts are amounts of money.',
    share: 'Discounts are shares, so 0.2 is 20%.',
    percent: 'Discounts are percentages.',
  },
  cost_is: {
    unit: 'Costs are for one unit.',
    line: 'Costs are for the whole line.',
    none: 'Costs are left out.',
  },
}

/** Answers in words, for when they came from an earlier import. */
export function said(answers: Answers): string[] {
  const found = Object.entries(SAID).flatMap(([key, texts]) => {
    const value = answers[key as keyof Answers]
    return typeof value === 'string' && texts[value] ? [texts[value]] : []
  })
  const statuses = Object.entries(answers.statuses ?? {})
  const named = (counts: boolean) =>
    statuses.filter(([, yes]) => yes === counts).map(([status]) => status || 'no status')
  const parts = [
    named(true).length > 0 && `Counts as a sale: ${named(true).join(', ')}.`,
    named(false).length > 0 && `Does not count: ${named(false).join(', ')}.`,
  ].filter(Boolean)
  return parts.length > 0 ? [...found, parts.join(' ')] : found
}
