import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { UploadDetail } from '../../lib/api'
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
  })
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
      },
    ],
  })
  expect(await screen.findByRole('group', { name: 'What is 03/04/2026?' })).toBeVisible()
  for (const option of screen.getAllByRole('radio')) expect(option).not.toBeChecked()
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
