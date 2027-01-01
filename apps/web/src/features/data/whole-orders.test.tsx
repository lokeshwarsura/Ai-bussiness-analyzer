import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Schemas, UploadDetail } from '../../lib/api'
import { json, salesFile, shop, upload } from '../../test-data'
import type { Path } from '../../test-data'
import { openApp } from '../../test-app'

const field = (key: string, label: string, required = false): Schemas['FieldOut'] => ({
  ...{ key, label, required, help: '', money: key === 'amount', one_value: false },
})
const sales: Schemas['DatasetOut'] = {
  ...salesFile,
  fields: [
    field('order_id', 'Order ID', true),
    field('product', 'Product ID', true),
    field('quantity', 'Quantity', true),
    field('amount', 'Line amount'),
  ],
  one_of: [['amount']],
  order_fields: [field('order_id', 'Order ID', true), field('amount', 'Order amount', true)],
  sale_fields: [field('product', 'Product ID', true), field('amount', 'Line amount', true)],
}
const QUESTION = 'What is one row of this file?'

function openFile(change: Partial<UploadDetail>) {
  const file = { ...upload, status: 'draft' as const, tax: 'included' as const, ...change }
  return openApp(shop, '/data/uploads/file-1', {
    '/datasets': () => json([sales]),
    '/uploads/file-1': () => json(file),
    ['/uploads/file-1/check' as Path]: () => json({ ...file, status: 'checking' }),
  })
}

async function sent(fetch: ReturnType<typeof openFile>['fetch']) {
  const request = fetch.mock.calls.map(([item]) => item).find(({ method }) => method === 'POST')
  return (await request!.json()) as Schemas['CheckIn']
}

it('asks what a row is when the file shows no products, and then needs only the amount', async () => {
  const { fetch } = openFile({})
  const row = await screen.findByLabelText(QUESTION)
  expect(row).toHaveValue('')
  expect(row).toBeRequired()
  expect(screen.queryByLabelText(/^Quantity/)).toBeNull()

  await userEvent.selectOptions(row, 'One whole order')
  expect(screen.getByText(/Quantities, profit and product figures will leave/)).toBeVisible()
  expect(screen.getByLabelText('Order amount')).toHaveValue('Total')
  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  const body = await sent(fetch)
  expect(body.answers).toEqual({ row_is: 'order' })
  expect(body.mapping).toEqual({ order_id: 'Invoice No', amount: 'Total' })
})

it('needs product and quantity when a row is a line', async () => {
  openFile({})
  await userEvent.selectOptions(await screen.findByLabelText(QUESTION), 'One line of an order')
  expect(screen.getByLabelText('Quantity')).toBeRequired()
  expect(screen.getByLabelText('Product ID')).toBeRequired()
})

it('takes a file with products as lines, and drops those columns if the person says otherwise', async () => {
  const { fetch } = openFile({
    mapping: { order_id: 'Invoice No', amount: 'Total', product: 'Notes' },
  })
  const row = await screen.findByLabelText(QUESTION)
  expect(row).toHaveValue('line')
  await userEvent.selectOptions(row, 'One whole order')
  expect(screen.getByText('Columns we will not import: Notes.')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  expect((await sent(fetch)).mapping).toEqual({ order_id: 'Invoice No', amount: 'Total' })
})

it('asks when only a quantity is there, because it can be of the whole order', async () => {
  openFile({ mapping: { order_id: 'Invoice No', amount: 'Total', quantity: 'Notes' } })
  expect(await screen.findByLabelText(QUESTION)).toHaveValue('')
})

it('says what it took over from the last import', async () => {
  openFile({
    answers: { row_is: 'order' },
    started_from: { id: 'file-0', filename: 'may.csv', committed_at: '2026-03-01T09:00:00Z', new_fields: [] },
  })
  expect(await screen.findByText('Each row is one whole order.')).toBeVisible()
  expect(screen.getByLabelText(QUESTION)).toHaveValue('order')
  await userEvent.click(screen.getByRole('button', { name: 'Ask me again' }))
  expect(screen.getByLabelText(QUESTION)).toHaveValue('')
})

it('does not ask about a file of another kind', async () => {
  const customers = { ...sales, key: 'customers', order_fields: null, sale_fields: null }
  openApp(shop, '/data/uploads/file-1', {
    '/datasets': () => json([customers]),
    '/uploads/file-1': () => json({ ...upload, status: 'draft', dataset: 'customers' }),
  })
  expect(await screen.findByLabelText('Quantity')).toBeVisible()
  expect(screen.queryByLabelText(QUESTION)).toBeNull()
})
