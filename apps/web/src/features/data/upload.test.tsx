import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Schemas, UploadDetail } from '../../lib/api'
import { json, shop, upload } from '../../test-data'
import type { Path } from '../../test-data'
import { openApp } from '../../test-app'

const FILE = '/data/uploads/file-1'

function openFile(change: Partial<UploadDetail> = {}, company = shop) {
  const file = { ...upload, ...change }
  return openApp(company, FILE, {
    '/uploads/file-1': () => json(file),
    ['/uploads/file-1/commit' as Path]: () =>
      json({ ...file, status: 'committed', version: 1, committed_at: '2026-04-01T09:05:00Z' }),
    ['/uploads/file-1/check' as Path]: () => json({ ...file, status: 'checking' }),
  })
}

async function posted(fetch: ReturnType<typeof openFile>['fetch']) {
  const sent = fetch.mock.calls.map(([request]) => request).find(({ method }) => method === 'POST')
  expect(sent!.url).toContain('/uploads/file-1/check')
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
  openFile({ warnings: [warning] })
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

it('gives a viewer no way to import or undo', async () => {
  openFile({}, { ...shop, role: 'viewer' })
  expect(await screen.findByText(/An analyst or owner can finish it/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /Import|Discard/ })).toBeNull()
})
