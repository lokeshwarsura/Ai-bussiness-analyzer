import { X } from 'lucide-react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Button } from '../../components/basics'
import { FILTER_LABELS, filterName, FILTERS, keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

/** Which sales the screen shows. It stays in sight while the page is scrolled, because
 * the lines that are pressed are further down than the figures that change. */
export function Chosen({ scope }: { scope: Scope }) {
  const company = useCompany()
  const { filters, params, change } = scope
  const active = FILTERS.filter((name) => filters[name] !== undefined)
  if (active.length === 0) return null
  return (
    <div className="chosen" role="group" aria-label="Shown sales">
      <span>Only</span>
      {active.map((name) => (
        <button
          key={name}
          type="button"
          className="chosen-item"
          onClick={() => change({ [name]: null })}
        >
          {FILTER_LABELS[name]}: {filterName(filters[name] ?? null)}
          <X size={16} aria-hidden="true" />
          <span className="visually-hidden">, show all again</span>
        </button>
      ))}
      <Link to={companyPath(company, `/sales${keepPeriod(params, filters)}#orders`)}>
        See these orders
      </Link>
      <Button
        look="quiet"
        onClick={() => change(Object.fromEntries(FILTERS.map((name) => [name, null])))}
      >
        Show all sales
      </Button>
    </div>
  )
}
