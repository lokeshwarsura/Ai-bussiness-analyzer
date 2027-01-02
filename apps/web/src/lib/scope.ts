import { useMemo } from 'react'
import { useSearchParams } from 'react-router'

export const PRESETS = {
  last_30_days: 'Last 30 days',
  last_90_days: 'Last 90 days',
  last_12_months: 'Last 12 months',
  financial_year: 'Financial year so far',
  all: 'All data',
  custom: 'Choose dates',
} as const

export type Preset = keyof typeof PRESETS

export const DIMENSIONS = [
  ...(['product', 'category', 'region', 'channel', 'salesperson'] as const),
  ...(['payment_method', 'customer_type', 'campaign'] as const),
] as const
export type Dimension = (typeof DIMENSIONS)[number]

export const FILTERS = [...DIMENSIONS, 'customer'] as const
export type FilterName = (typeof FILTERS)[number]

export const FILTER_LABELS: Record<FilterName, string> = {
  category: 'Category',
  region: 'Region',
  channel: 'Channel',
  salesperson: 'Salesperson',
  payment_method: 'Payment method',
  customer_type: 'Customer type',
  campaign: 'Campaign',
  product: 'Product',
  customer: 'Customer',
}

const PERIOD = ['period', 'from', 'to']
// One for each list that can be on a screen.
const PAGES = ['page', 'groups', 'late', 'risk', 'pairs']

export type PeriodQuery = { preset: Preset; start?: string; end?: string }
export type MetricQuery = PeriodQuery & Partial<Record<FilterName, string>>

export function readScope(params: URLSearchParams) {
  const wanted = params.get('period')
  const start = params.get('from')
  const end = params.get('to')
  let preset: Preset = 'last_12_months'
  if (wanted && wanted in PRESETS) preset = wanted as Preset
  let period: PeriodQuery = { preset }
  // Custom dates count only when both are there.
  if (preset === 'custom') {
    period = start && end ? { preset, start, end } : { preset: 'last_12_months' }
  }
  // The API reads an empty value as "not recorded".
  const filters: Partial<Record<FilterName, string>> = {}
  for (const name of FILTERS) {
    const value = params.get(name)
    if (value !== null) filters[name] = value
  }
  const query: MetricQuery = { ...period, ...filters }
  return { period, filters, query }
}

/** The search part of a link that keeps the period and sets its own filters. */
export function keepPeriod(params: URLSearchParams, extra: Record<string, string> = {}) {
  const next = new URLSearchParams()
  for (const name of PERIOD) {
    const value = params.get(name)
    if (value !== null) next.set(name, value)
  }
  for (const [name, value] of Object.entries(extra)) next.set(name, value)
  const text = next.toString()
  return text ? `?${text}` : ''
}

/** What the address says is shown, in words. The API has an empty value for it. */
export const filterName = (value: string | null) => value || 'Not recorded'

type Days = { start: string; end: string }

/** The search part of a link to exactly these dates. */
export const inDates = ({ start, end }: Days, extra: Record<string, string> = {}) =>
  `?${new URLSearchParams({ period: 'custom', from: start, to: end, ...extra }).toString()}`

/** The part of a company's address that lists the orders between two dates. */
export const ordersIn = (days: Days, only: Record<string, string> = {}) =>
  `/sales${inDates(days, only)}#orders`

/** Period and filters live in the address, so a view can be shared or reloaded. */
export function useScope() {
  const [params, setParams] = useSearchParams()
  return useMemo(() => {
    function change(changes: Record<string, string | null>) {
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          // Other rows are on page 3 once a filter changes, so start again.
          if (!PAGES.some((name) => name in changes)) PAGES.forEach((name) => next.delete(name))
          for (const [name, value] of Object.entries(changes)) {
            if (value === null) next.delete(name)
            else next.set(name, value)
          }
          return next
        },
        { preventScrollReset: true },
      )
    }
    return { ...readScope(params), params, change }
  }, [params, setParams])
}

export type Scope = ReturnType<typeof useScope>
