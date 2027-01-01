import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Schemas, UploadDetail } from '../../lib/api'
import { json, salesFile, shop, upload } from '../../test-data'
import type { Path } from '../../test-data'
import { openApp } from '../../test-app'

const field = (key: string, label: string, required = false): Schemas['FieldOut'] => ({
  ...{ key, label, required, help: '', money: key === 'amount', one_value: key === 'quantity' },
})
const [order, product, category, quantity, amount] = [
  field('order_id', 'Order ID', true),
  field('product', 'Product ID'),
  field('category', 'Category'),
  field('quantity', 'Quantity', true),
  field('amount', 'Line amount'),
]
const sales: Schemas['DatasetOut'] = {
  ...salesFile,
  fields: [order, product, category, quantity, amount],
  one_of: [['product', 'category'], ['amount']],
  order_fields: [order, field('amount', 'Order amount', true)],
  sale_fields: [product, category, quantity, amount],
}
const QUESTION = 'What is one row of this file?'

function openFile(change: Partial<UploadDetail> = {}) {
  const file: UploadDetail = {
    ...upload,
    status: 'draft',
    tax: 'unknown',
    columns: ['Category', 'Units', 'Sales', 'Colour'],
    mapping: { category: 'Category', quantity: 'Units', amount: 'Sales' },
    unclear: {},
    sample: [],
    ...change,
  }
  return openApp(shop, '/data/uploads/file-1', {
    '/datasets': () => json([sales]),
    '/uploads/file-1': () => json(file),
    ['/uploads/file-1/check' as Path]: () => json({ ...file, status: 'checking' }),
    ['/uploads/file-1/again' as Path]: () => json({ ...file, id: 'file-2', status: 'draft' }, 201),
    ['/uploads/file-2' as Path]: () => json({ ...file, id: 'file-2', status: 'draft' }),
  })
}

it('takes a row with a category and no product as a sale', async () => {
  openFile()
  expect(await screen.findByLabelText(QUESTION)).toHaveValue('sale')
  expect(screen.getByLabelText(/^Product ID/)).not.toBeRequired()
})

it('takes it as a line of an order when there is an order number', async () => {
  const columns = ['Bill', 'Category', 'Units', 'Sales']
  const mapping = { order_id: 'Bill', category: 'Category', quantity: 'Units', amount: 'Sales' }
  openFile({ columns, mapping })
  expect(await screen.findByLabelText(QUESTION)).toHaveValue('line')
})

it('needs a product or a category, whatever a row is', async () => {
  openFile({ mapping: { quantity: 'Units', amount: 'Sales' } })
  await userEvent.selectOptions(await screen.findByLabelText(QUESTION), 'sale')
  const choose = within(screen.getByRole('group', { name: 'Please choose' }))
  expect(choose.getByLabelText('Product ID (or Category)')).toBeRequired()
  await userEvent.selectOptions(choose.getByLabelText('Category (or Product ID)'), 'Category')
  expect(choose.getByLabelText('Product ID (or Category)')).not.toBeRequired()
})

it('says how much of the file is used', async () => {
  openFile({ guesses: [{ dataset: 'sales', missing: [], fits: true }] })
  expect(await screen.findByText(/This looks like sales\. We can use 3 of its 4 columns\./)).toBeVisible()
  expect(screen.getByText('Columns we will not import: Colour.')).toBeVisible()
})

it('says which columns are new since the last import', async () => {
  const from = { id: 'file-0', filename: 'may.csv', committed_at: '2026-03-01T09:00:00Z' }
  openFile({
    answers: { row_is: 'sale', cost_is: 'none' },
    started_from: { ...from, new_fields: ['Category', 'Salesperson'] },
  })
  expect(await screen.findByText('The app can use more of it now: Category and Salesperson.')).toBeVisible()
  expect(screen.getByText('Costs are left out.')).toBeVisible()
})

const done: Partial<UploadDetail> = {
  status: 'committed',
  version: 1,
  committed_at: '2026-04-01T09:05:00Z',
}

it('reads a finished import again when the app can use more of it', async () => {
  const now_readable = [
    { field: 'Category', column: 'Category' },
    { field: 'Salesperson', column: 'Sales_Rep' },
  ]
  const { router, fetch } = openFile({ ...done, now_readable })
  expect(await screen.findByText(/The app can use 2 more columns of this file now/)).toHaveTextContent(
    'The app can use 2 more columns of this file now: Category and Sales_Rep. These figures stay until you import the new reading.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Read this file again' }))
  await screen.findByLabelText(QUESTION)
  expect(router.state.location.pathname).toBe('/c/shop/data/uploads/file-2')
  const sent = fetch.mock.calls.map(([request]) => request).find(({ method }) => method === 'POST')
  expect(sent!.url).toContain('/uploads/file-1/again')
})

it('can always read an import again, such as to answer differently', async () => {
  openFile(done)
  expect(await screen.findByRole('button', { name: 'Read this file again' })).toBeVisible()
  expect(screen.queryByText(/more columns/)).toBeNull()
})

it('does not offer it to somebody who cannot import', async () => {
  const file = { ...upload, ...done, now_readable: [{ field: 'Category', column: 'Category' }] }
  openApp({ ...shop, role: 'viewer' }, '/data/uploads/file-1', {
    '/datasets': () => json([sales]),
    '/uploads/file-1': () => json(file),
  })
  await screen.findByRole('link', { name: 'See the figures' })
  expect(screen.queryByRole('button', { name: 'Read this file again' })).toBeNull()
})
