import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Schemas } from '../../lib/api'
import { json, revenue, shop } from '../../test-data'
import { openApp } from '../../test-app'

const group: Schemas['GroupOut'] = {
  key: 'Web',
  name: 'Web',
  revenue: '900',
  orders: 3,
  quantity: '4',
  quantity_complete: false,
  share: '1',
  gross_profit: '100',
  gross_margin: '0.2',
  fully_costed: false,
  change: null,
}
const table = (change: Partial<Schemas['Breakdown']>): Schemas['Breakdown'] => ({
  currency: 'INR',
  dimension: 'product',
  total: 1,
  groups: [group],
  whole_orders: 0,
  reason: null,
  needs_upload: null,
  ...change,
})

it('says that a quantity is not complete, or not there', async () => {
  const shops = { ...group, key: 'Shop', name: 'Shop', quantity: null }
  openApp(shop, '/sales', {
    '/metrics/breakdown/product': () => json(table({ total: 2, groups: [group, shops] })),
  })
  const web = await screen.findByRole('row', { name: /Web/ })
  expect(web).toHaveTextContent('4Some orders have no quantity')
  const [quantity] = within(screen.getByRole('row', { name: /Shop/ })).getAllByText('Not available')
  expect(quantity).toBeVisible()
})

for (const path of ['', '/sales', '/products']) {
  it(`says on ${path || 'the overview'} which orders the products leave out`, async () => {
    openApp(shop, path, { '/metrics/breakdown/product': () => json(table({ whole_orders: 2 })) })
    expect(
      await screen.findByText(
        '2 orders were uploaded without products. They are not in this table, and the shares are of the other sales.',
      ),
    ).toBeVisible()
  })
}

const LEFT_OUT = 'Orders that were uploaded without products'

it('gives the source of the table itself, and says why nothing is compared', async () => {
  const provenance = {
    ...revenue.provenance,
    records_used: 7,
    excluded: [{ reason: LEFT_OUT, count: 2 }],
  }
  const not_comparable =
    'Some orders were uploaded without products, so the two periods are not comparable.'
  openApp(shop, '/products', {
    '/metrics/breakdown/product': () => json(table({ provenance, not_comparable })),
  })
  expect(await screen.findByText(not_comparable)).toBeVisible()
  expect(screen.queryByText(/Under each revenue/)).toBeNull()
  await userEvent.click(screen.getAllByRole('button', { name: /How this was worked out/ })[0]!)
  expect(await screen.findByText(new RegExp(LEFT_OUT))).toBeVisible()
  expect(screen.getByText('7 order lines')).toBeVisible()
})

it('says which orders the chart of one product leaves out', async () => {
  const time: Schemas['OverTime'] = {
    currency: 'INR',
    grain: 'month',
    buckets: [
      { start: '2026-03-01', end: '2026-03-31', partial: false, revenue: '900', orders: 3 },
    ],
    whole_orders: 2,
  }
  openApp(shop, '/sales?product=TEA', { '/metrics/over-time': () => json(time) })
  expect(
    await screen.findByText(/2 orders were uploaded without products and left out\./),
  ).toBeVisible()
})

it('lists an order without products as a whole order', async () => {
  const order: Schemas['OrderOut'] = {
    order_id: 'INV-7',
    order_date: '2026-03-04',
    customer_id: null,
    region: null,
    channel: null,
    lines: null,
    revenue: '400',
  }
  openApp(shop, '/sales', {
    '/metrics/orders': () => json({ currency: 'INR', total: 1, orders: [order] }),
  })
  expect(await screen.findByRole('row', { name: /INV-7/ })).toHaveTextContent('Whole order₹400.00')
})
