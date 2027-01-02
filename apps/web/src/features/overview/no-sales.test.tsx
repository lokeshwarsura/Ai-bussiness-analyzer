import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { json, revenue, shop, upload } from '../../test-data'
import { openApp } from '../../test-app'

const nothing = { currency: 'INR', data: null, period: null, figures: [] }
const month = { start: '2026-03-01', end: '2026-03-31' }
const imported = { ...upload, status: 'committed' }

it('waits for the new figures after an import instead of saying there are no sales', async () => {
  let answer: (reply: Response) => void = () => {}
  const slow = new Promise<Response>((resolve) => (answer = resolve))
  let asked = 0
  openApp(shop, '', {
    '/metrics/summary': () => (asked++ === 0 ? json(nothing) : slow),
    '/uploads': () => json([imported]),
  })
  expect(await screen.findByText('Working out your figures')).toBeInTheDocument()
  expect(screen.queryByText(/No sales/)).toBeNull()

  answer(json({ currency: 'INR', data: month, period: month, figures: [revenue] }))
  expect(await screen.findByRole('button', { name: /^₹4,450.50, see how/ })).toBeVisible()
})

it('explains sales that are only in another currency', async () => {
  openApp(shop, '', {
    '/metrics/summary': () => json(nothing),
    '/uploads': () => json([imported]),
  })
  expect(await screen.findByText('No sales in INR yet')).toBeVisible()
})

it('asks for sales when there are none', async () => {
  openApp(shop, '', { '/metrics/summary': () => json(nothing), '/uploads': () => json([]) })
  expect(await screen.findByRole('link', { name: 'Add sales' })).toBeVisible()
})

const without = { '/metrics/summary': () => json(nothing), '/uploads': () => json([]) }

it('tells a new company what happens to its file, in order', async () => {
  openApp(shop, '', without)
  const steps = within(await screen.findByRole('list', { name: 'How it works' }))
  expect(steps.getAllByRole('listitem').map((step) => step.textContent)).toEqual([
    expect.stringContaining('Export your sales'),
    expect.stringContaining('We show you what the file contains'),
    expect.stringContaining('You confirm'),
  ])
})

it('does not tell a viewer to add a file', async () => {
  openApp({ ...shop, role: 'viewer' }, '', without)
  expect(await screen.findByText(/Ask an analyst or owner/)).toBeVisible()
  expect(screen.queryByText(/Export your sales/)).toBeNull()
  expect(screen.queryByRole('link', { name: 'Add sales' })).toBeNull()
})

it.each([
  ['/sales', /by month, product and region/],
  ['/products', /what sells/],
])('says what %s will show', async (path, title) => {
  openApp(shop, path, without)
  expect(await screen.findByRole('heading', { level: 2, name: title })).toBeVisible()
})
