import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Schemas, UploadDetail } from '../../lib/api'
import { json, salesFile, shop, upload } from '../../test-data'
import type { Path } from '../../test-data'
import { openApp } from '../../test-app'

const field = (key: string, label: string, required = false): Schemas['FieldOut'] => ({
  ...{ key, label, required, help: '', money: key === 'amount', one_value: false },
})
const [order, line, product, quantity, amount] = [
  field('order_id', 'Order ID', true),
  field('line_number', 'Line number'),
  field('product', 'Product ID'),
  field('quantity', 'Quantity', true),
  field('amount', 'Line amount'),
]
const sales: Schemas['DatasetOut'] = {
  ...salesFile,
  fields: [order, line, product, quantity, amount],
  one_of: [['line_number', 'product'], ['amount']],
  order_fields: [order, field('amount', 'Order amount', true)],
  sale_fields: [{ ...product, required: true }, quantity, amount],
}
const QUESTION = 'What is one row of this file?'
const SINGLE = 'One sale, no order number'
const columns = ['Product_ID', 'Quantity_Sold', 'Sales_Amount', 'Sales_Rep']
const mapping = { product: 'Product_ID', quantity: 'Quantity_Sold', amount: 'Sales_Amount' }

function openFile(change: Partial<UploadDetail> = {}) {
  const file: UploadDetail = {
    ...upload,
    ...{ status: 'draft', tax: 'unknown', columns, mapping, unclear: {}, sample: [], ...change },
  }
  return openApp(shop, '/data/uploads/file-1', {
    '/datasets': () => json([sales]),
    '/uploads/file-1': () => json(file),
    ['/uploads/file-1/check' as Path]: () => json({ ...file, status: 'checking' }),
  })
}

it('takes each row as one sale when no column holds an order number', async () => {
  const { fetch } = openFile()
  const row = await screen.findByLabelText(QUESTION)
  expect(within(row).getByRole('option', { selected: true })).toHaveTextContent(SINGLE)
  expect(row).toHaveAccessibleDescription(
    'Each row counts as one order. If a column holds order numbers, choose “One line of an order”.',
  )
  expect(screen.queryByLabelText('Order ID')).toBeNull()
  expect(screen.queryByRole('group', { name: 'Please choose' })).toBeNull()
  expect(screen.getByLabelText('Product ID')).toBeRequired()

  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  const request = fetch.mock.calls.map(([item]) => item).find(({ method }) => method === 'POST')
  const body = (await request!.json()) as Schemas['CheckIn']
  expect(body.answers).toEqual({ row_is: 'sale' })
  expect(body.mapping).toEqual(mapping)
})

it('asks for the order number when the person says that a row is a line', async () => {
  openFile()
  await userEvent.selectOptions(await screen.findByLabelText(QUESTION), 'One line of an order')
  const choose = screen.getByRole('group', { name: 'Please choose' })
  expect(within(choose).getByLabelText('Order ID')).toBeRequired()
})

it('takes the rows as lines when an order number may be there', async () => {
  openFile({ unclear: { order_id: ['Sales_Rep', 'Product_ID'] } })
  expect(await screen.findByLabelText(QUESTION)).toHaveValue('line')
})

it('says what it took over from the last import', async () => {
  openFile({
    answers: { row_is: 'sale' },
    started_from: { id: 'file-0', filename: 'may.csv', committed_at: '2026-03-01T09:00:00Z', new_fields: [] },
  })
  expect(await screen.findByText('Each row is one sale, without an order number.')).toBeVisible()
})
