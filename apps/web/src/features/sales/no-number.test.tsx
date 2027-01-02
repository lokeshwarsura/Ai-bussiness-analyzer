import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { Schemas } from '../../lib/api'
import { json, shop } from '../../test-data'
import { openApp } from '../../test-app'
import { orderName } from '../../lib/format'

const ID = 'without number a6a0075f1a469b0b'

it('gives an order without a number a short name, and leaves every other one alone', () => {
  expect(orderName(ID)).toBe('No number, a6a007')
  expect(orderName('INV-1')).toBe('INV-1')
  expect(orderName('without number plate')).toBe('without number plate')
})

it('names such an order in words on its own page', async () => {
  const order: Schemas['OrderDetail'] = {
    order_id: ID,
    order_date: '2026-03-04',
    ...{ customer_id: null, region: null, channel: null, campaign: null, cancelled_on: null },
        ...{ salesperson: [], payment_method: [], customer_type: [] },
    ...{ currency: 'INR', revenue: '300', whole: false, lines: [] },
  }
  openApp(shop, `/sales/order?id=${encodeURIComponent(ID)}`, { '/metrics/order': () => json(order) })
  const title = await screen.findByRole('heading', { level: 1 })
  expect(title).toHaveTextContent(/^Sale without an order number$/)
  expect(within(title).queryByText(/a6a0/)).toBeNull()
})
