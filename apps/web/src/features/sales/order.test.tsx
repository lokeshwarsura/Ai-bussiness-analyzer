import { screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { Schemas } from '../../lib/api'
import { json, shop } from '../../test-data'
import { openApp } from '../../test-app'

const line: Schemas['LineOut'] = {
  line_number: null,
  product: 'TEA',
  product_name: null,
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

function openOrder(lines: Schemas['LineOut'][], cancelled_on: string | null = null) {
  const order: Schemas['OrderDetail'] = {
    order_id: 'INV-1',
    order_date: '2026-03-04',
    customer_id: null,
    region: null,
    channel: null,
    campaign: null,
    currency: 'INR',
    cancelled_on,
    revenue: '300',
    lines,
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
  openOrder([{ ...line, amount: null, counts: false, status: 'Cancelled' }], '2026-03-05')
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
