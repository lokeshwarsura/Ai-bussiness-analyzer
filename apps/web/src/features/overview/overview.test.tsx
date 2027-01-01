import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/api'
import { json, profit, revenue, shop } from '../../test-data'
import type { Changed } from '../../test-data'
import { openApp } from '../../test-app'

const category: Schemas['SplitOut'] = {
  dimension: 'category',
  groups: [
    { key: 'Drinks', revenue: '3000.5', orders: 3, share: '0.674194' },
    { key: null, revenue: '1000', orders: 1, share: '0.224694' },
  ],
  others: { groups: 3, revenue: '400', share: '0.089878' },
  without_products: { orders: 2, revenue: '50', share: '0.011235' },
  total: '4450.5',
}
const payment: Schemas['SplitOut'] = {
  dimension: 'payment_method',
  groups: [{ key: 'UPI', revenue: '4450.5', orders: 4, share: '1' }],
  others: null,
  without_products: null,
  total: '4450.5',
}
const month = (start: string, end: string, revenue: string, partial = false) => ({
  ...{ start, end, revenue, partial },
  orders: 1,
})
const time: Schemas['OverTime'] = {
  currency: 'INR',
  grain: 'month',
  buckets: [
    month('2026-01-10', '2026-01-31', '90000', true),
    month('2026-02-01', '2026-02-28', '800.25'),
    month('2026-03-01', '2026-03-31', '4450.5'),
    month('2026-04-01', '2026-04-30', '1200'),
  ],
  whole_orders: 0,
}
const lists = (...splits: Schemas['SplitOut'][]) => ({
  '/metrics/splits': () =>
    json({ currency: 'INR', splits, not_recorded: ['salesperson', 'campaign'] }),
})
const open = (changed: Changed = {}, search = '') =>
  openApp(shop, search, { ...lists(category, payment), ...changed })

const list = async (name: string) => within(await screen.findByRole('region', { name }))
const asked = ({ fetch }: ReturnType<typeof openApp>, path: string) =>
  fetch.mock.calls
    .map(([request]) => new URL(request.url))
    .filter(({ pathname }) => pathname.endsWith(path))
    .map(({ searchParams }) => searchParams.get('category'))

describe('where the revenue came from', () => {
  it('shows lists that add up to the revenue', async () => {
    open()
    const found = await list('Category')
    expect(found.getByRole('button', { name: 'Drinks ₹3,000.50 67.4%' })).toBeVisible()
    expect(found.getByRole('button', { name: 'Not recorded ₹1,000.00 22.5%' })).toBeVisible()
    expect(found.getByText('3 others').closest('li')).toHaveTextContent('₹400.00')
    expect(found.getByText('2 orders without products').closest('li')).toHaveTextContent('₹50.00')
    expect(found.getByText('Total').closest('p')).toHaveTextContent('₹4,450.50')
  })

  it('leads from the others to the whole list', async () => {
    open({}, '?period=all')
    const link = (await list('Category')).getByRole('link', { name: '3 others' })
    expect(link).toHaveAttribute('href', '/c/shop/sales?period=all&by=category#breakdown')
  })

  it('names what no file says anything about', async () => {
    open()
    expect(
      await screen.findByText(/Your sales files do not name a salesperson or a campaign\./),
    ).toBeVisible()
  })

  it('says what to add when there is no list at all', async () => {
    open(lists())
    expect(await screen.findByText(/There is nothing to compare yet\./)).toBeVisible()
  })

  it('keeps the figures when only the lists do not load', async () => {
    open({ '/metrics/splits': () => json({}, 500) })
    const lists = within(await screen.findByRole('region', { name: 'Where the revenue came from' }))
    expect(await lists.findByRole('button', { name: 'Try again' })).toBeVisible()
    expect(screen.getByRole('button', { name: /^₹4,450.50, see how/ })).toBeVisible()
  })

  it('has no shares where a total is not above zero', async () => {
    const returns = { ...payment, total: '-5', groups: [{ key: 'UPI', revenue: '-5', orders: 1, share: null }] }
    open(lists(returns))
    const found = await list('Payment method')
    expect(found.getByRole('button', { name: 'UPI -₹5.00' })).toBeVisible()
  })
})

describe('pressing a line', () => {
  it('shows only these sales, and all of them again', async () => {
    const app = open()
    await userEvent.click((await list('Category')).getByRole('button', { name: /^Drinks/ }))

    expect(app.router.state.location.search).toBe('?category=Drinks')
    expect((await list('Category')).getByRole('button', { pressed: true })).toHaveTextContent('Drinks')
    const shown = within(screen.getByRole('group', { name: 'Shown sales' }))
    expect(shown.getByRole('button', { name: 'Category: Drinks, show all again' })).toBeVisible()
    for (const path of ['/metrics/summary', '/metrics/splits', '/metrics/breakdown/product']) {
      expect(asked(app, path)).toContain('Drinks')
    }

    await userEvent.click((await list('Category')).getByRole('button', { name: /^Drinks/ }))
    expect(app.router.state.location.search).toBe('')
    expect(screen.queryByRole('group', { name: 'Shown sales' })).toBeNull()
  })

  it('reads a line without a name as not recorded', async () => {
    const app = open()
    await userEvent.click((await list('Category')).getByRole('button', { name: /^Not recorded/ }))
    expect(app.router.state.location.search).toBe('?category=')
    expect(screen.getByRole('button', { name: /^Category: Not recorded/ })).toBeVisible()
  })

  it('keeps the other choices, the period and a way to the orders', async () => {
    open({}, '?period=all&category=Drinks&product=TEA')
    const shown = within(await screen.findByRole('group', { name: 'Shown sales' }))
    expect(shown.getByRole('link', { name: 'See these orders' })).toHaveAttribute(
      'href',
      '/c/shop/sales?period=all&product=TEA&category=Drinks#orders',
    )
    await userEvent.click(shown.getByRole('button', { name: /^Product: TEA/ }))
    expect(screen.queryByRole('button', { name: /^Product: TEA/ })).toBeNull()
    await userEvent.click(shown.getByRole('button', { name: 'Show all sales' }))
    expect(screen.queryByRole('group', { name: 'Shown sales' })).toBeNull()
  })

  it('compares the part with all sales', async () => {
    const part = { ...time, buckets: time.buckets.map((item) => ({ ...item, revenue: '400' })) }
    open(
      { '/metrics/over-time': (only) => json(only.get('category') ? part : time) },
      '?category=Drinks',
    )
    const chart = within(await screen.findByRole('region', { name: 'Revenue by month' }))
    expect(await chart.findByText('Drinks')).toBeVisible()
    expect(chart.getByText('All sales')).toBeVisible()
    await userEvent.click(chart.getByRole('button', { name: 'Show as table' }))
    expect(chart.getByRole('row', { name: 'Mar 26 ₹400.00 ₹4,450.50 1' })).toBeVisible()
  })
})

describe('the chart', () => {
  it('names the best and the weakest full month', async () => {
    open({ '/metrics/over-time': () => json(time) })
    // January is higher, and is not a full month.
    expect(
      await screen.findByText(
        'Best full month: March 2026, ₹4,450.50. Weakest: February 2026, ₹800.25.',
      ),
    ).toBeVisible()
  })

  it('does not rank one or two months', async () => {
    open({ '/metrics/over-time': () => json({ ...time, buckets: time.buckets.slice(0, 3) }) })
    await screen.findByRole('region', { name: 'Revenue by month' })
    expect(screen.queryByText(/Best full month/)).toBeNull()
  })
})

describe('the figures', () => {
  const nothing = { value: null, change: null, change_unit: 'ratio', reason: 'No orders.' } as const
  const period = { start: '2025-03-01', end: '2025-03-31' }

  it('says once that there is nothing to compare with', async () => {
    const comparisons = [{ ...nothing, period, basis: 'last_year' as const }]
    const margin = { ...revenue, key: 'gross_margin', label: 'Gross margin' }
    const figures = [revenue, margin, profit].map((item) => ({ ...item, comparisons }))
    const dates = { start: '2026-03-01', end: '2026-03-31' }
    open({
      '/metrics/summary': () => json({ currency: 'INR', data: dates, period: dates, figures }),
    })
    expect(await screen.findAllByText('No earlier period to compare')).toHaveLength(1)
  })
})

describe('needs attention', () => {
  const item = (number: number): Schemas['AttentionItem'] => ({
    key: `loss:${number}`,
    title: `Cup ${number} is sold at a loss`,
    detail: 'Gross profit in this period, from 4 orders.',
    value: '-20',
    unit: 'money',
    action: 'open_product',
    product: `CUP${number}`,
    upload: null,
  })

  it('shows the first three, and the others when asked', async () => {
    open({ '/metrics/attention': () => json([1, 2, 3, 4, 5].map(item)) })
    await screen.findByText('Cup 3 is sold at a loss')
    expect(screen.queryByText('Cup 4 is sold at a loss')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Show all 5' }))
    expect(screen.getByText('Cup 5 is sold at a loss')).toBeVisible()
  })

  it('leads to the import that can be read again', async () => {
    const title = 'sales.csv has 2 columns that the app can use now'
    const news = { ...item(1), value: null, unit: null, title, action: 'open_upload', upload: 'file-1' }
    open({ '/metrics/attention': () => json([news]) })
    expect(await screen.findByRole('link', { name: 'Open the import' })).toHaveAttribute(
      'href',
      '/c/shop/data/uploads/file-1',
    )
  })
})
