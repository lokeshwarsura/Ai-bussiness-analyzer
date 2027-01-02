import type { ReactNode } from 'react'
import { Button, Field, Problem } from '../../components/basics'
import type { Schemas } from '../../lib/api'

type CompanyIn = Schemas['CompanyIn']

const currencyNames = new Intl.DisplayNames('en', { type: 'currency' })
export const CURRENCIES = Intl.supportedValuesOf('currency').map((code) => ({
  code,
  name: currencyNames.of(code) ?? code,
}))

export const MONTHS = Array.from({ length: 12 }, (_, month) =>
  new Date(Date.UTC(2026, month)).toLocaleDateString('en-GB', { month: 'long', timeZone: 'UTC' }),
)

/** A first guess from the browser. The person confirms or changes it. */
function guess(): CompanyIn {
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
  const india = timezone === 'Asia/Kolkata' || timezone === 'Asia/Calcutta'
  return {
    name: '',
    currency: india ? 'INR' : '',
    timezone,
    financial_year_start_month: india ? 4 : 1,
  }
}

type Props = {
  start?: CompanyIn
  action: string
  busy: boolean
  problem?: string
  extra?: ReactNode
  save: (body: CompanyIn) => void
}

export function CompanyForm({ start = guess(), action, busy, problem, extra, save }: Props) {
  const zones = new Set([start.timezone, 'UTC', ...Intl.supportedValuesOf('timeZone')])
  return (
    <form
      className="form"
      onSubmit={(event) => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        save({
          name: String(form.get('name')),
          currency: String(form.get('currency')),
          timezone: String(form.get('timezone')),
          financial_year_start_month: Number(form.get('month')),
        })
      }}
    >
      <Field label="Company name">
        {(field) => (
          <input
            {...field}
            name="name"
            required
            maxLength={120}
            autoComplete="organization"
            defaultValue={start.name}
          />
        )}
      </Field>
      <Field
        label="Currency"
        hint="Every amount is shown in this currency. Sales in another currency are left out and counted."
      >
        {(field) => (
          <select {...field} name="currency" required defaultValue={start.currency}>
            <option value="" disabled>
              Choose a currency
            </option>
            {CURRENCIES.map(({ code, name }) => (
              <option key={code} value={code}>
                {code}, {name}
              </option>
            ))}
          </select>
        )}
      </Field>
      <div className="short-fields">
        <Field label="Financial year starts in">
          {(field) => (
            <select {...field} name="month" defaultValue={start.financial_year_start_month}>
              {MONTHS.map((name, index) => (
                <option key={name} value={index + 1}>
                  {name}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Time zone">
          {(field) => (
            <select {...field} name="timezone" defaultValue={start.timezone}>
              {[...zones].sort().map((zone) => (
                <option key={zone} value={zone}>
                  {zone.replaceAll('_', ' ')}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      {problem && <Problem>{problem}</Problem>}
      <div className="form-actions">
        <Button type="submit" look="main" busy={busy}>
          {action}
        </Button>
        {extra}
      </div>
    </form>
  )
}
