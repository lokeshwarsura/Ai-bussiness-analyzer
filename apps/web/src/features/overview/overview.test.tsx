import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Schemas } from '../../lib/api'
import {
  churn,
  forecast,
  json,
  profit,
  revenue,
  reviews,
  risk,
  segments,
  shop,
  upload,
} from '../../test-data'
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

describe('AI insights', () => {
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

  it('shows the most urgent ones and leads to all of them', async () => {
    open({ '/metrics/attention': () => json([1, 2, 3, 4, 5].map(item)) })
    const panel = await list('AI Insights')
    expect(await panel.findByText('Cup 3 is sold at a loss')).toBeVisible()
    expect(panel.queryByText('Cup 4 is sold at a loss')).toBeNull()
    expect(panel.getAllByRole('listitem')[0]).toHaveTextContent('High')
    expect(panel.getByRole('link', { name: /^See all \d+ insights$/ })).toHaveAttribute(
      'href',
      '/c/shop/insights',
    )
  })

  it('says that they come from fixed rules', async () => {
    open()
    expect(
      (await list('AI Insights')).getByText(/fixed rules over your own figures/),
    ).toBeVisible()
  })

  it('leads to the import that can be read again', async () => {
    const title = 'sales.csv has 2 columns that the app can use now'
    const news = {
      ...{ ...item(1), key: 'new_columns:file-1', title, action: 'open_upload', upload: 'file-1' },
      ...{ value: null, unit: null },
    }
    open({
      '/metrics/attention': () => json([news]),
      '/customers/segments': () => json({ ...segments, segments: [] }),
    })
    expect(await screen.findByRole('link', { name: 'Open the import' })).toHaveAttribute(
      'href',
      '/c/shop/data/uploads/file-1',
    )
  })

  it('still shows the others when some figures do not load', async () => {
    open({
      '/metrics/attention': () => json([item(1)]),
      '/customers/segments': () => json({}, 500),
    })
    const panel = await list('AI Insights')
    expect(await panel.findByText('Cup 1 is sold at a loss')).toBeVisible()
    expect(panel.getByText(/Some figures did not load/)).toBeVisible()
    expect(panel.getByRole('button', { name: 'Try again' })).toBeVisible()
  })
})

describe('the welcome', () => {
  it('says what the figures are made of, and works them out again', async () => {
    const app = open()
    const head = await screen.findByText(/^Good (morning|afternoon|evening)\./)
    expect(head).toBeVisible()
    const from = screen.getByText(/^Figures from/)
    expect(from).toHaveTextContent('Figures from march sales.csv up to 31 Mar 2026, worked out')
    expect(within(from).getByRole('link', { name: 'march sales.csv' })).toHaveAttribute(
      'href',
      '/c/shop/data',
    )
    const before = app.fetch.mock.calls.length
    await userEvent.click(screen.getByRole('button', { name: 'Refresh' }))
    expect(await screen.findByText('Up to date')).toBeVisible()
    expect(app.fetch.mock.calls.length).toBeGreaterThan(before + 5)
  })
})

describe('the key figures', () => {
  const figures = async () => within(await screen.findByRole('region', { name: 'Key figures' }))

  it('are customers, revenue, churn and how well a model did', async () => {
    open()
    const keys = await figures()
    for (const name of ['Customers', 'Revenue', 'Churn in March 2026', 'Model performance']) {
      expect(await keys.findByRole('heading', { name })).toBeVisible()
    }
    expect(keys.getByRole('button', { name: /^8.2%, see how/ })).toBeVisible()
    expect(keys.getByText('Average error of the sales forecast')).toBeVisible()
    expect(keys.getByText('Exponential smoothing. The best simple rule: 12.1%')).toBeVisible()
  })

  it('say what to add when there is nothing to work them out from', async () => {
    const none = { value: null, reason: 'Upload your subscriptions.', needs_upload: 'subscriptions' }
    open({
      '/customers/churn': () =>
        json({ known_until: null, months: [], figures: [{ ...churn.figures[1]!, ...none }] }),
      '/analyses/forecast': () =>
        json({ ...forecast, total: null, test: null, weeks: [], reason: 'Too few weeks.' }),
      '/analyses/churn-risk': () => json({ ...risk, test: null, levels: [], customers: [] }),
      '/analyses/reviews': () => json({ ...reviews, compared: 0, agreed: 0 }),
    })
    const keys = await figures()
    expect(await keys.findByRole('link', { name: 'Add subscriptions' })).toBeVisible()
    expect(await keys.findByText('Too few weeks.')).toBeVisible()
    expect(keys.getAllByText('Not available')).toHaveLength(2)
  })

  it('take the next best model when sales cannot be forecast', async () => {
    open({
      '/analyses/forecast': () => json({ ...forecast, total: null, test: null, weeks: [] }),
    })
    const keys = await figures()
    expect(await keys.findByText('Of those it picked, the share that cancelled')).toBeVisible()
    expect(keys.getByRole('button', { name: /^42.9%, see how/ })).toBeVisible()
    expect(keys.getByText('Cancellation risk. At random: 13.2%')).toBeVisible()
  })

  it('say which of them stay the same while only some sales are shown', async () => {
    open({}, '?category=Drinks')
    const keys = await figures()
    expect(await keys.findAllByText('For all sales')).toHaveLength(2)
  })
})

describe('segments and activity', () => {
  it('names each segment with its customers and share', async () => {
    open()
    const panel = await list('Customer segments')
    const best = (await panel.findByRole('link', { name: 'Best' })).closest('li')!
    expect(best).toHaveTextContent('Best 20 20.0%')
    expect(panel.getByRole('link', { name: 'Best' })).toHaveAttribute(
      'href',
      '/c/shop/customers?segment=best',
    )
  })

  it('lists what happened, the newest first', async () => {
    const at = (day: number) => `2026-04-0${day}T09:00:00Z`
    open({
      '/uploads': () =>
        json([
          { ...upload, id: 'a', filename: 'a.csv', status: 'committed', committed_at: at(3) },
          { ...upload, id: 'b', filename: 'b.csv', status: 'undone', undone_at: at(5) },
        ]),
    })
    const panel = await list('Recent activity')
    await panel.findByText('b.csv')
    expect(panel.getAllByRole('listitem').map((row) => row.textContent)).toEqual([
      expect.stringContaining('b.csv'),
      expect.stringContaining('a.csv'),
      expect.stringContaining('Report for 1 Mar 2026 to 31 Mar 2026'),
      expect.stringContaining('Report for 1 Feb 2026 to 28 Feb 2026'),
      expect.stringContaining('Could not be made'),
    ])
  })
})

describe('the chart over time', () => {
  it('groups by what the period allows, and keeps that in the address', async () => {
    const app = open({
      '/metrics/over-time': (only) =>
        json({ ...time, grain: only.get('grain') ?? 'month', grains: ['week', 'month'] }),
    })
    const group = within(await screen.findByRole('group', { name: 'Group by' }))
    expect(group.getAllByRole('button').map((button) => button.textContent)).toEqual(['Week', 'Month'])
    expect(group.getByRole('button', { pressed: true })).toHaveTextContent('Month')
    await userEvent.click(group.getByRole('button', { name: 'Week' }))
    expect(app.router.state.location.search).toBe('?grain=week')
    expect(await screen.findByRole('region', { name: 'Revenue by week' })).toBeVisible()
  })

  it('shows what is expected next when asked', async () => {
    open()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'With forecast' }))
    const chart = await list('Revenue sold and expected')
    expect(chart.getByText('Expected')).toBeVisible()
  })

  it('has no forecast for a part of the sales', async () => {
    open({}, '?category=Drinks')
    await screen.findByRole('region', { name: 'Revenue by month' })
    await screen.findByText('Exponential smoothing. The best simple rule: 12.1%')
    expect(screen.queryByRole('checkbox', { name: 'With forecast' })).toBeNull()
  })
})
