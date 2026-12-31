import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Button, Field, Panel, Problem } from '../../components/basics'
import { range } from '../../lib/format'
import { key, metrics } from '../../lib/metrics'
import { reports } from '../../lib/reports'
import { PRESETS, useScope } from '../../lib/scope'
import type { Preset } from '../../lib/scope'

/** One form with one button, so typed dates can never be left out by mistake. */
export function NewReport() {
  const company = useCompany()
  const queries = useQueryClient()
  const { period } = useScope()
  const [preset, setPreset] = useState(period.preset)
  // Which days "last 90 days" are depends on the data, so ask, as the screens do.
  const custom = preset === 'custom'
  const days = useQuery({ ...metrics.summary(company.id, { preset }), enabled: !custom })
  const shown = days.data?.period
  const make = useMutation({
    mutationFn: (dates: { start?: string; end?: string }) =>
      reports.make(company.id, { preset, ...dates }),
    onSuccess: () => queries.invalidateQueries({ queryKey: key(company.id, 'reports') }),
  })
  return (
    <Panel title="New report">
      <form
        className="panel-body new-report"
        onSubmit={(event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          make.mutate(
            custom ? { start: String(form.get('start')), end: String(form.get('end')) } : {},
          )
        }}
      >
        <p className="soft">
          Every figure of the Sales, Customers, Products, Forecast, Marketing and Actions screens
          for one period, as a PDF to read and an Excel file with every table.
        </p>
        <div className="period">
          <Field label="Period">
            {(field) => (
              <select
                {...field}
                value={preset}
                onChange={(event) => setPreset(event.target.value as Preset)}
              >
                {Object.entries(PRESETS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          {custom && (
            <>
              <Field label="From">
                {(field) => (
                  <input
                    {...field}
                    type="date"
                    name="start"
                    required
                    defaultValue={period.start ?? shown?.start}
                  />
                )}
              </Field>
              <Field label="To">
                {(field) => (
                  <input
                    {...field}
                    type="date"
                    name="end"
                    required
                    defaultValue={period.end ?? shown?.end}
                  />
                )}
              </Field>
            </>
          )}
          {!custom && shown && <p className="period-dates">{range(shown.start, shown.end)}</p>}
          <Button type="submit" look="main" busy={make.isPending}>
            Make report
          </Button>
        </div>
        {make.isError && <Problem>{make.error.message}</Problem>}
      </form>
    </Panel>
  )
}
