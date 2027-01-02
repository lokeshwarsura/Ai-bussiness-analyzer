import { describe, expect, it } from 'vitest'
import {
  churn,
  forecast,
  lapsed,
  marketing,
  revenue,
  reviews,
  risk,
  segments,
  shop,
} from '../../test-data'
import type { Schemas } from '../../lib/api'
import { findInsights } from './find'
import type { Answers } from './find'

const nothing: Answers = {
  company: shop,
  go: (path, only = {}) => `${path}?${new URLSearchParams(only).toString()}`,
}
const find = (answers: Partial<Answers>) => findInsights({ ...nothing, ...answers })
const only = (answers: Partial<Answers>) => {
  const found = find(answers)
  expect(found).toHaveLength(1)
  return found[0]!
}
const text = (insight: { evidence: { label: string; value: string }[] }) =>
  insight.evidence.map(({ label, value }) => `${label}: ${value}`)

const march = { start: '2026-03-01', end: '2026-03-31' }
const was = (change: string | null, more = {}) => [
  {
    basis: 'previous_period' as const,
    period: march,
    value: '5000',
    change: '-0.5',
    change_unit: 'ratio' as const,
    reason: null,
  },
  {
    basis: 'last_year' as const,
    period: march,
    value: change === null ? null : '4000',
    change,
    change_unit: 'ratio' as const,
    reason: null,
    ...more,
  },
]
const summary = (change: string | null, figure = revenue, more = {}): Schemas['Summary'] => ({
  currency: 'INR',
  data: march,
  period: march,
  figures: [{ ...figure, comparisons: was(change, more) }],
})

it('finds nothing in nothing', () => {
  expect(find({})).toEqual([])
})

describe('revenue', () => {
  it('compares with last year, and says both amounts', () => {
    const found = only({ summary: summary('0.1126') })
    expect(found).toMatchObject({ category: 'growth', priority: 'low' })
    expect(found.title).toBe('Revenue grew 11.3% on last year')
    expect(text(found)).toEqual(['These dates: ₹4,450.50', 'Last year: ₹4,000.00'])
    expect(found.link?.to).toBe('/sales?')
  })

  it('compares with the period before when there is no last year', () => {
    const found = only({ summary: summary(null) })
    expect(found).toMatchObject({ category: 'revenue', priority: 'high' })
    expect(found.title).toBe('Revenue fell 50.0% on the period before')
  })

  it.each([
    ['-0.15', 'high'],
    ['-0.05', 'medium'],
  ])('takes a fall of %s as %s', (change, priority) => {
    expect(only({ summary: summary(change) }).priority).toBe(priority)
  })

  it('leaves out a change that is small', () => {
    expect(find({ summary: summary('0.0499') })).toEqual([])
    expect(find({ summary: summary('-0.0499') })).toEqual([])
  })
})

it('names a margin that fell, in points', () => {
  const margin = { ...revenue, key: 'gross_margin', unit: 'ratio' as const, currency: null, value: '0.41' }
  const points = { value: '0.44', change_unit: 'points' }
  const found = only({ summary: summary('-0.03', margin, points) })
  expect(found.title).toBe('Gross margin fell 3.0 points on last year')
  expect(found).toMatchObject({ category: 'revenue', priority: 'medium' })
  expect(text(found)).toEqual(['These dates: 41.0%', 'Last year: 44.0%'])
})

describe('one part that brings in most', () => {
  const splits = (share: string, key: string | null = 'Online'): Schemas['Splits'] => ({
    currency: 'INR',
    not_recorded: [],
    splits: [
      {
        dimension: 'channel',
        groups: [
          { key, revenue: '3000', orders: 3, share },
          { key: 'Shop', revenue: '1000', orders: 1, share: '0.25' },
        ],
        others: null,
        without_products: null,
        total: '4000',
      },
    ],
  })

  it('is named with its share and amount', () => {
    const found = only({ splits: splits('0.75') })
    expect(found.title).toBe('Online brings in 75.0% of revenue')
    expect(found).toMatchObject({ category: 'performance', priority: 'medium' })
    expect(text(found)).toEqual(['Revenue: ₹3,000.00', 'Of all revenue: ₹4,000.00'])
    expect(found.link?.to).toBe('/sales?channel=Online')
    expect(only({ splits: splits('0.5') }).priority).toBe('low')
  })

  it('is not named below a half, or without a name', () => {
    expect(find({ splits: splits('0.49') })).toEqual([])
    expect(find({ splits: splits('0.75', null) })).toEqual([])
  })
})

it('reads the segments: who brings in most, and who is slipping away', () => {
  const [slipping, best, ...rest] = find({ segments })
  expect(rest).toEqual([])
  expect(slipping!.title).toBe('Customers behind 40.0% of revenue are slipping away')
  expect(slipping).toMatchObject({ category: 'retention', priority: 'high' })
  expect(text(slipping!)).toEqual(['Customers: 80', 'Revenue: ₹40,000.00'])
  expect(slipping!.link?.to).toBe('/customers?segment=slipping')
  expect(best!.title).toBe('20.0% of customers bring in 60.0% of revenue')
  expect(best).toMatchObject({ category: 'behaviour', priority: 'low' })
})

it('counts customers who are away longer than usual', () => {
  const lapsing: Schemas['LapsingCustomers'] = {
    reason: null,
    needs_upload: null,
    provenance: revenue.provenance,
    currency: 'INR',
    total: 1,
    revenue: '9100',
    subscribers_left_out: 0,
    customers: [lapsed],
  }
  const found = only({ lapsing })
  expect(found.title).toBe('1 customer is away longer than usual')
  expect(text(found)).toEqual(['Brought in so far: ₹9,100.00'])
  expect(find({ lapsing: { ...lapsing, total: 0 } })).toEqual([])
})

describe('churn', () => {
  const rate = (change: string): Schemas['Churn'] => ({
    ...churn,
    figures: [
      {
        ...revenue,
        key: 'churn',
        label: 'Churn in March 2026',
        unit: 'ratio',
        currency: null,
        value: '0.05',
        comparisons: [{ ...was(change)[0]!, value: '0.03', change, change_unit: 'points' }],
      },
    ],
  })

  it('is a warning when it rose by a point', () => {
    const found = only({ churn: rate('0.02') })
    expect(found.title).toBe('Churn rose to 5.0%')
    expect(found).toMatchObject({ category: 'retention', priority: 'high' })
    expect(text(found)).toEqual(['Churn in March 2026: 5.0%', 'The period before: 3.0%'])
  })

  it('is good news when it fell, and nothing when it hardly moved', () => {
    expect(only({ churn: rate('-0.02') })).toMatchObject({ category: 'growth', priority: 'low' })
    expect(find({ churn: rate('0.005') })).toEqual([])
  })
})

it('names subscribers with a high chance, with what became of such a chance before', () => {
  const found = only({ risk })
  expect(found.title).toBe('12 subscribers have a high chance of cancelling')
  expect(found).toMatchObject({ category: 'risk', priority: 'high' })
  expect(text(found)).toEqual(['In the test, of subscribers with such a chance: 11 of 20 cancelled'])
  // Without a better test than chance, the prediction is no insight.
  expect(find({ risk: { ...risk, test: { ...risk.test!, better_than_random: false } } })).toEqual([])
})

describe('the forecast', () => {
  it('is set against as many weeks that were sold, and rounded', () => {
    const found = only({ forecast })
    expect(found.title).toBe('Sales may stay about the same in the next 5 weeks')
    expect(found).toMatchObject({ category: 'revenue', priority: 'low' })
    expect(text(found)).toEqual([
      'Expected: about ₹5,22,000',
      'Likely: ₹4,50,000 to ₹5,95,000',
      'Sold in the last 5 weeks: ₹5,00,000',
      'Off in tests on single weeks: 8.2%',
    ])
  })

  it('says which way sales may go', () => {
    const more = { ...forecast, total: { ...forecast.total!, expected: '600000' } }
    expect(only({ forecast: more })).toMatchObject({ category: 'growth', priority: 'low' })
    const less = { ...forecast, total: { ...forecast.total!, expected: '400000' } }
    const found = only({ forecast: less })
    expect(found).toMatchObject({ category: 'revenue', priority: 'medium' })
    expect(found.title).toBe('Sales may fall in the next 5 weeks')
  })

  it('is left out without a result', () => {
    expect(find({ forecast: { ...forecast, total: null, test: null } })).toEqual([])
  })
})

it('reads the reviews, with the words that stand out', () => {
  const found = only({ reviews })
  expect(found.title).toBe('10.2% of reviews are unhappy')
  expect(found).toMatchObject({ category: 'behaviour', priority: 'medium' })
  expect(text(found)).toEqual(['Unhappy: 10 of 98 reviews', 'Stands out: “arrived chipped” in 4 of them'])
  const happy = only({ reviews: { ...reviews, unhappy_share: '0.05' } })
  expect(happy.title).toBe('71.4% of reviews are happy')
  expect(happy.priority).toBe('low')
})

it('reads the return on advertising, and how much of the spend it covers', () => {
  const found = only({ marketing })
  expect(found.title).toBe('Advertising brought in 1.50× what it cost')
  expect(found).toMatchObject({ category: 'performance', priority: 'low' })
  expect(text(found)).toEqual(['Spend: ₹500.00', 'Attributed revenue: ₹375.80', 'Covers: 50.0% of spend'])
  const figures = marketing.figures.map((figure) =>
    figure.key === 'return_on_ad_spend' ? { ...figure, value: '0.6' } : figure,
  )
  const loss = only({ marketing: { ...marketing, figures } })
  expect(loss.title).toBe('Advertising brought in less than it cost')
  expect(loss).toMatchObject({ category: 'risk', priority: 'high' })
})

describe('what needs attention', () => {
  const item: Schemas['AttentionItem'] = {
    key: 'loss:MUG',
    title: 'Big mug is sold at a loss',
    detail: 'Gross profit in this period, from 3 orders.',
    value: '-60',
    unit: 'money',
    action: 'open_product',
    product: 'MUG',
    upload: null,
  }
  const gap: Schemas['AttentionItem'] = {
    ...item,
    key: 'missing_cost',
    title: '2 lines have no unit cost',
    value: null,
    unit: null,
    action: 'upload_products',
    product: null,
  }

  it('is always among them, each with its way out', () => {
    const [loss, cost] = find({ attention: [gap, item] })
    expect(loss).toMatchObject({ key: 'loss:MUG', category: 'risk', priority: 'high' })
    expect(text(loss!)).toEqual(['Gross profit: -₹60.00'])
    expect(loss!.link?.to).toBe('/sales?product=MUG')
    expect(cost).toMatchObject({ category: 'data', priority: 'low' })
    expect(cost!.link?.to).toBe('/c/shop/data/new?dataset=products')
  })

  it('offers a viewer no file to add', () => {
    const found = only({ attention: [gap], company: { ...shop, role: 'viewer' } })
    expect(found.link).toBeNull()
  })
})

it('puts the most urgent first', () => {
  const order = find({ summary: summary('0.2'), reviews, risk }).map(({ priority }) => priority)
  expect(order).toEqual(['high', 'medium', 'low'])
})
