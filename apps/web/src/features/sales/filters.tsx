import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useCompany } from '../../app/company'
import { Button, Field } from '../../components/basics'
import { metrics } from '../../lib/metrics'
import { DIMENSIONS, FILTER_LABELS, filterName, FILTERS } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

// Products and customers are too many to list. They are chosen by following a link.
const LISTS = DIMENSIONS.filter((name) => name !== 'product')
const LINKED = ['product', 'customer'] as const

export function Filters({ scope }: { scope: Scope }) {
  const company = useCompany()
  const options = useQuery(metrics.filters(company.id))
  const { filters, change } = scope
  const active = FILTERS.some((name) => filters[name] !== undefined)

  return (
    <div className="filters" role="group" aria-label="Filters">
      {LISTS.map((name) => {
        const chosen = filters[name]
        // The list has null for "not recorded". The address has an empty value.
        const values = (options.data?.[name] ?? []).map((value) => value ?? '')
        if (chosen !== undefined && !values.includes(chosen)) values.push(chosen)
        if (values.length === 0) return null
        return (
          <Field key={name} label={FILTER_LABELS[name]}>
            {(field) => (
              <select
                {...field}
                value={chosen === undefined ? 'all' : `=${chosen}`}
                onChange={(event) => {
                  const value = event.target.value
                  change({ [name]: value === 'all' ? null : value.slice(1) })
                }}
              >
                <option value="all">All</option>
                {values.map((value) => (
                  <option key={value} value={`=${value}`}>
                    {filterName(value)}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )
      })}
      {LINKED.map((name) => {
        const chosen = filters[name]
        if (chosen === undefined) return null
        return (
          <Button key={name} onClick={() => change({ [name]: null })}>
            {FILTER_LABELS[name]}: {filterName(chosen)}
            <X size={16} aria-hidden="true" />
            <span className="visually-hidden">, remove this filter</span>
          </Button>
        )
      })}
      {active && (
        <Button
          look="quiet"
          onClick={() => change(Object.fromEntries(FILTERS.map((name) => [name, null])))}
        >
          Clear filters
        </Button>
      )}
      {options.isError && <p className="problem">The filters did not load. Reload to try again.</p>}
    </div>
  )
}
