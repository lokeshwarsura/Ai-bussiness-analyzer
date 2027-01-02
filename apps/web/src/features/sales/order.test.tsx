import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { Schemas } from '../../lib/api'
import { json, shop } from '../../test-data'
import { openApp } from '../../test-app'

const line: Schemas['LineOut'] = {
  line_number: null,
  product: 'TEA',
  product_name: null,
  category: null,
  quantity: '3',
  amount: '300',
  status: null,
  counts: true,
  unit_cost: null,
  total_cost: '180',
  cost_from: null,
  discount: null,
  upload_id: 'file-1',
  filename: 'march sales.csv',
  version: 1,
  row_number: 2,
}

function openOrder(lines: Schemas['LineOut'][], change: Partial<Schemas['OrderDetail']> = {}) {
  const order: Schemas['OrderDetail'] = {
    order_id: 'INV-1',
    order_date: '2026-03-04',
    customer_id: null,
    region: null,
    channel: null,
    campaign: null,
    ...{ salesperson: [], payment_method: [], customer_type: [] },
    currency: 'INR',
    cancelled_on: null,
    revenue: '300',
    whole: false,
    lines,
    ...change,
  }
  return openApp(shop, '/sales/order?id=INV-1', { '/metrics/order': () => json(order) })
}

it('shows a cost of the whole line as that, not as a unit cost', async () => {
  openOrder([line, { ...line, row_number: 3, unit_cost: '60', total_cost: null }])
  expect(await screen.findByText('₹180.00 for the line')).toBeVisible()
  expect(screen.getByText('₹60.00 each')).toBeVisible()
  expect(screen.queryByText(/not count/)).toBeNull()
})

it('says that a cancelled order is in no figure, and does not invent its amount', async () => {
  openOrder([{ ...line, amount: null, counts: false, status: 'Cancelled' }], {
    cancelled_on: '2026-03-05',
  })
  expect(await screen.findByText(/This order does not count as a sale/)).toBeVisible()
  expect(screen.getByText('5 Mar 2026')).toBeVisible()
  const row = screen.getByRole('row', { name: /TEA/ })
  expect(row).toHaveTextContent('Not recordedLeft out: Cancelled')
})

it('says when only some lines are left out', async () => {
  openOrder([line, { ...line, row_number: 3, counts: false, status: 'Returned' }])
  expect(await screen.findByText(/Some lines do not count as sales/)).toBeVisible()
  expect(screen.getByText('Left out: Returned')).toBeVisible()
})

it('shows an order without products as one row, with its file', async () => {
  const row = { ...line, product: null, quantity: null, total_cost: null, discount: '20' }
  openOrder([row], { whole: true })
  expect(await screen.findByText(/uploaded without its products/)).toBeVisible()
  expect(screen.getByRole('link', { name: 'march sales.csv' })).toBeVisible()
  expect(screen.getByRole('row', { name: /₹300.00/ })).toHaveTextContent('₹20.00')
  expect(screen.queryByRole('columnheader', { name: 'Product' })).toBeNull()
  expect(screen.queryByRole('columnheader', { name: 'Quantity' })).toBeNull()
})
