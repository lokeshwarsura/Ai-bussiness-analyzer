import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Schemas, UploadDetail } from '../../lib/api'
import { json, revenue, shop, upload } from '../../test-data'
import type { Path } from '../../test-data'
import { openApp } from '../../test-app'

const FILE = '/data/uploads/file-1'
const march = { start: '2026-03-01', end: '2026-03-31' }

function openFile(change: Partial<UploadDetail> = {}, company = shop) {
  const file = { ...upload, ...change }
  return openApp(company, FILE, {
    '/uploads/file-1': () => json(file),
    ['/uploads/file-1/commit' as Path]: () =>
      json({ ...file, status: 'committed', version: 1, committed_at: '2026-04-01T09:05:00Z' }),
    ['/uploads/file-1/check' as Path]: () => json({ ...file, status: 'checking' }),
    ['/uploads/file-1/layout' as Path]: () => json({ ...file, dataset: 'sales' }),
  })
}

async function posted(fetch: ReturnType<typeof openFile>['fetch'], step = 'check') {
  const sent = fetch.mock.calls.map(([request]) => request).find(({ method }) => method === 'POST')
  expect(sent!.url).toContain(`/uploads/file-1/${step}`)
  return (await sent!.json()) as Schemas['CheckIn']
}

it('imports nothing until the person accepts leaving out the bad rows', async () => {
  const { fetch } = openFile()
  const button = await screen.findByRole('button', { name: 'Import 5 rows' })
  expect(button).toBeDisabled()
  expect(await screen.findByText('This is not a number')).toBeVisible()

  await userEvent.click(screen.getByRole('checkbox', { name: /Skip the 2 rows/ }))
  await userEvent.click(button)

  expect(await screen.findByRole('heading', { name: 'Import 1' })).toBeVisible()
  const sent = fetch.mock.calls.map(([request]) => request).find(({ method }) => method === 'POST')
  expect(sent!.url).toContain('/uploads/file-1/commit')
  expect(await sent!.json()).toEqual({ skip_rejected: true })
})

// The figures on other pages were worked out without this file.
it('shows no figure from before the import on the next page', async () => {
  let done = false
  const never = new Promise<Response>(() => {})
  const figures = { currency: 'INR', data: march, period: march, figures: [revenue] }
  const { router } = openApp(shop, '', {
    '/metrics/summary': () => (done ? never : json(figures)),
    '/uploads/file-1': () => json({ ...upload, rejected_count: 0 }),
    ['/uploads/file-1/commit' as Path]: () => {
      done = true
      return json({ ...upload, rejected_count: 0, status: 'committed', version: 1 })
    },
  })
  const old = { name: /^₹4,450.50, see how/ }
  expect(await screen.findByRole('button', old)).toBeVisible()
  await act(() => router.navigate(`/c/${shop.id}${FILE}`))
  await userEvent.click(await screen.findByRole('button', { name: 'Import 5 rows' }))
  expect(await screen.findByRole('heading', { name: 'Import 1' })).toBeVisible()

  await act(() => router.navigate(`/c/${shop.id}`))
  expect(await screen.findByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
  expect(screen.queryByRole('button', old)).toBeNull()
})

it('keeps the keyboard at the new step', async () => {
  openFile({ rejected_count: 0 })
  await userEvent.click(await screen.findByRole('button', { name: 'Import 5 rows' }))
  await screen.findByRole('heading', { name: 'Import 1' })
  await waitFor(() => expect(screen.getByRole('main')).toHaveFocus())
})

it('warns when the same file was imported before', async () => {
  openFile({ already_imported: true })
  expect(await screen.findByText(/will not count it twice/)).toBeVisible()
})

it('asks about dates instead of guessing', async () => {
  openFile({
    status: 'needs_answer',
    questions: [
      {
        field: 'date_format',
        prompt: 'What is 03/04/2026?',
        options: [
          { value: 'dmy', label: '3 April 2026' },
          { value: 'mdy', label: '4 March 2026' },
        ],
        items: [],
      },
    ],
  })
  expect(await screen.findByRole('group', { name: 'What is 03/04/2026?' })).toBeVisible()
  for (const option of screen.getAllByRole('radio')) expect(option).not.toBeChecked()
})

const statuses: UploadDetail['questions'][number] = {
  field: 'statuses',
  prompt: 'Which of these count as sales?',
  options: [
    { value: 'yes', label: 'Counts as a sale' },
    { value: 'no', label: 'Does not count' },
  ],
  items: [
    { value: 'paid', label: 'paid (2 orders)' },
    { value: '', label: 'No status (1 order)' },
  ],
}

const cost: UploadDetail['questions'][number] = {
  field: 'cost_is',
  prompt: 'What is 180?',
  options: [
    { value: 'unit', label: 'The cost of one unit' },
    { value: 'line', label: 'The cost of all 3 together' },
  ],
  items: [],
}

it('sends which order statuses are sales, with nothing chosen beforehand', async () => {
  const { fetch } = openFile({ status: 'needs_answer', questions: [statuses], tax: 'included' })
  const paid = await screen.findByRole('group', { name: 'paid (2 orders)' })
  for (const option of screen.getAllByRole('radio')) expect(option).not.toBeChecked()
  await userEvent.click(within(paid).getByRole('radio', { name: 'Counts as a sale' }))
  const none = screen.getByRole('group', { name: 'No status (1 order)' })
  await userEvent.click(within(none).getByRole('radio', { name: 'Does not count' }))
  await userEvent.click(screen.getByRole('button', { name: 'Check the file with these answers' }))

  expect((await posted(fetch)).answers).toEqual({ statuses: { paid: true, '': false } })
})

it('sends what a cost means', async () => {
  const { fetch } = openFile({ status: 'needs_answer', questions: [cost], tax: 'excluded' })
  await userEvent.click(await screen.findByRole('radio', { name: 'The cost of all 3 together' }))
  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  const sent = await posted(fetch)
  expect(sent.answers).toEqual({ cost_is: 'line' })
  expect(sent.tax).toBe('excluded')
})

it('drops a question about a column when the columns change, and its answer', async () => {
  const { fetch } = openFile({
    status: 'needs_answer',
    questions: [cost, statuses],
    answers: { statuses: { paid: true, '': true } },
    tax: 'included',
  })
  const line = await screen.findByRole('radio', { name: 'The cost of all 3 together' })
  await userEvent.click(line)
  await userEvent.selectOptions(screen.getByLabelText(/^Line amount/), 'Notes')
  expect(line).not.toBeInTheDocument()
  // Which statuses are sales has nothing to do with the amounts.
  expect(screen.getAllByRole('radio', { name: 'Counts as a sale' })[0]).toBeChecked()

  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  expect((await posted(fetch)).answers).toEqual({ statuses: { paid: true, '': true } })
})

it('asks whether amounts include tax, only when there are amounts', async () => {
  openFile({ status: 'draft' })
  const tax = await screen.findByLabelText('Do the amounts include tax?')
  expect(tax).toHaveValue('')
  expect(tax).toBeRequired()
  await userEvent.selectOptions(screen.getByLabelText(/^Line amount/), '')
  expect(screen.queryByLabelText('Do the amounts include tax?')).toBeNull()
})

it('needs one of two columns, whichever the file has', async () => {
  openFile({ status: 'draft' })
  const amount = await screen.findByLabelText(/^Line amount/)
  const price = screen.getByLabelText('Unit price (or Line amount)')
  expect(price).not.toBeRequired()
  await userEvent.selectOptions(amount, '')
  expect(amount).toBeRequired()
  expect(price).toBeRequired()
})

it('says what could make the figures wrong, before the import', async () => {
  const warning = 'The column Refunded Amount is not used. Refunds in it will not be taken off.'
  openFile({ warnings: [warning, 'Another one.'] })
  expect(await screen.findByText(warning)).toBeVisible()
})

it('shows each currency on its own', async () => {
  openFile({
    preview: [
      { label: 'Revenue', value: '400', unit: 'money', currency: 'INR' },
      { label: 'Revenue in USD', value: '25', unit: 'money', currency: 'USD' },
    ],
  })
  expect(await screen.findByText('₹400.00')).toBeVisible()
  expect(screen.getByText('$25.00')).toBeVisible()
})

it('names the columns that will not be imported', async () => {
  openFile({ status: 'draft' })
  expect(await screen.findByText('Columns we will not import: Notes.')).toBeVisible()
  expect(screen.getByLabelText('Order ID')).toHaveValue('Invoice No')
})

it('says what the file looks like, and lets the person change that', async () => {
  const { fetch } = openFile({ status: 'draft' })
  expect(await screen.findByText(/This looks like sales/)).toBeVisible()
  await userEvent.selectOptions(screen.getByLabelText('The file contains'), 'Customers')
  expect(await posted(fetch, 'layout')).toEqual({ dataset: 'customers' })
})

it('asks what a file is when two types fit', async () => {
  const { fetch } = openFile({
    status: 'draft',
    dataset: null,
    mapping: {},
    guesses: [
      { dataset: 'sales', missing: [], fits: true },
      { dataset: 'customers', missing: [], fits: true },
    ],
  })
  expect(await screen.findByText('This could be sales or customers.')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'It contains sales' }))
  expect(await posted(fetch, 'layout')).toEqual({ dataset: 'sales' })
})

it('says what each type needs when it knows none', async () => {
  openFile({
    status: 'draft',
    dataset: null,
    mapping: {},
    guesses: [
      { dataset: 'sales', missing: ['Order ID', 'Order date'], fits: false },
      { dataset: 'customers', missing: ['Customer ID'], fits: false },
    ],
  })
  expect(await screen.findByText(/We do not recognise this file/)).toBeVisible()
  expect(screen.getByText(/Nothing was imported/)).toBeVisible()
  expect(screen.getByText('Not found: Order ID, Order date.')).toBeVisible()
  expect(screen.getByRole('columnheader', { name: 'Invoice No' })).toBeVisible()
})

it('shows where the column names are, and lets the person move them', async () => {
  const { fetch } = openFile({
    status: 'draft',
    heading_row: 3,
    top_rows: [
      { row: 1, text: 'Tea House' },
      { row: 3, text: 'Invoice No, Total' },
    ],
  })
  const row = await screen.findByLabelText('Column names are in')
  expect(row).toHaveDisplayValue('Row 3: Invoice No, Total')
  await userEvent.selectOptions(row, 'Row 1: Tea House')
  expect(await posted(fetch, 'layout')).toEqual({ heading_row: 1 })
})

it('names the columns that could both be meant', async () => {
  openFile({
    status: 'draft',
    mapping: { amount: 'Total' },
    unclear: { order_id: ['Invoice No', 'Notes'] },
  })
  expect(await screen.findByText('Invoice No or Notes? Please choose.')).toBeVisible()
  expect(screen.getByLabelText('Order ID')).toHaveValue('')
})

const names = (group: HTMLElement) =>
  within(group)
    .getAllByRole('combobox')
    .map((select) => (select as HTMLSelectElement).labels![0]!.textContent)

it('keeps what it found apart from what it did not find', async () => {
  openFile({ status: 'draft' })
  const found = await screen.findByRole('group', { name: 'Found in your file' })
  const missing = screen.getByRole('group', { name: 'Not found in your file' })
  expect(names(found)).toEqual(['Order ID', 'Line amount (or Unit price)'])
  const others = ['Unit price (or Line amount)', 'Order status (optional)', 'Channel (optional)']
  expect(names(missing)).toEqual(others)

  // Nothing may jump away from under the hand of the person who chooses.
  await userEvent.selectOptions(within(missing).getByLabelText(/^Order status/), 'Notes')
  await userEvent.selectOptions(within(found).getByLabelText(/^Line amount/), '')
  expect(names(missing)).toEqual(others)
})

it('puts a column that is needed, or not clear, first', async () => {
  openFile({ status: 'draft', mapping: {}, unclear: { channel: ['Notes', 'Total'] } })
  const first = await screen.findByRole('group', { name: 'Please choose' })
  expect(names(first)).toEqual([
    'Order ID',
    'Line amount (or Unit price)',
    'Unit price (or Line amount)',
    'Channel (optional)',
  ])
  expect(screen.queryByRole('group', { name: 'Found in your file' })).toBeNull()
})

it('takes one value for the whole file', async () => {
  const { fetch } = openFile({ status: 'draft', tax: 'included' })
  const channel = await screen.findByLabelText(/^Channel/)
  await userEvent.selectOptions(channel, 'The same for every row')
  await userEvent.type(screen.getByLabelText('Channel for every row'), 'Shop')
  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  const sent = await posted(fetch)
  expect(sent.fixed_values).toEqual({ channel: 'Shop' })
  // What the person saw, so that a change in another window is noticed.
  expect(sent).toMatchObject({ dataset: 'sales', sheet: null, heading_row: 1 })
  expect(sent.mapping).toEqual({ order_id: 'Invoice No', amount: 'Total' })
})

it('starts from the last import and shows its answers, which can be asked again', async () => {
  const { fetch } = openFile({
    status: 'draft',
    tax: 'included',
    answers: { cost_is: 'line', statuses: { paid: true, void: false } },
    started_from: {
      id: 'file-0',
      filename: 'february sales.csv',
      committed_at: '2026-03-01T09:00:00Z',
      new_fields: [],
    },
  })
  expect(await screen.findByRole('link', { name: 'february sales.csv' })).toBeVisible()
  expect(screen.getByText('Costs are for the whole line.')).toBeVisible()
  expect(screen.getByText('Counts as a sale: paid. Does not count: void.')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Ask me again' }))
  expect(screen.queryByText('Costs are for the whole line.')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Check the file' }))
  expect((await posted(fetch)).answers).toEqual({})
})

it('gives a viewer no way to import or undo', async () => {
  openFile({}, { ...shop, role: 'viewer' })
  expect(await screen.findByText(/An analyst or owner can finish it/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /Import|Discard/ })).toBeNull()
})

it('says how large a file may be on this server', async () => {
  openApp(shop, '/data/new')
  expect(await screen.findByText(/Up to 10 MB and 50,000 rows\./)).toBeVisible()
})
