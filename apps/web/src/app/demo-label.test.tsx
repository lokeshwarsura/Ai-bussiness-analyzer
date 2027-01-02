import { screen, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { openApp } from '../test-app'
import { demo, json, revenue, shop, upload } from '../test-data'
import { demoChecks } from '../lib/uploads'

const nothing = { currency: 'INR', data: null, period: null, figures: [] }
const month = { start: '2026-03-01', end: '2026-03-31' }
const march = { currency: 'INR', data: month, period: month, figures: [revenue] }
const files = [{ ...upload, status: 'committed' as const }]

it.each(['', '/customers', '/churn', '/sentiment', '/reports'])(
  'says on %s that the demo is still being prepared',
  async (path) => {
    openApp(demo, path, { '/uploads': () => json([]) })
    expect(await screen.findByText(/being prepared/)).toBeVisible()
  },
)

it('fills the open page by itself when the files of the demo are there', async () => {
  let ready = false
  openApp(demo, '/sales', {
    '/uploads': () => json(ready ? files : []),
    '/metrics/summary': () => json(ready ? march : nothing),
  })
  expect(await screen.findByText(/being prepared/)).toBeVisible()
  ready = true
  expect(
    await screen.findByRole('button', { name: /^₹4,450.50, see how/ }, { timeout: 4000 }),
  ).toBeVisible()
  await waitFor(() => expect(screen.queryByText(/being prepared/)).toBeNull())
  expect(screen.getByText('Demo company.')).toBeVisible()
})

// Each part of a page gets its new answer at another time. Until then it may not show the
// old one: it was given while there was nothing to count.
it('shows nothing from before the files came next to the new figures', async () => {
  let ready = false
  const never = new Promise<Response>(() => {})
  openApp(demo, '', {
    '/uploads': () => json(ready ? files : []),
    '/metrics/summary': () => json(ready ? march : nothing),
    '/metrics/over-time': () =>
      ready ? never : json({ currency: 'INR', period: null, grain: 'month', grains: [], buckets: [] }),
  })
  expect(await screen.findByText(/being prepared/)).toBeVisible()
  ready = true
  expect(
    await screen.findByRole('button', { name: /^₹4,450.50, see how/ }, { timeout: 4000 }),
  ).toBeVisible()
  expect(screen.queryByText(/There are no orders in this period/)).toBeNull()
})

it('looks often at first, then less often, and not for ever', () => {
  expect(demoChecks(1)).toBe(1000)
  expect(demoChecks(30)).toBe(5000)
  // A free server can need some minutes.
  const waited = Array.from({ length: 500 }, (_, times) => demoChecks(times) || 0)
  const minutes = waited.reduce<number>((sum, wait) => sum + wait, 0) / 60_000
  expect(minutes).toBeGreaterThan(8)
  expect(minutes).toBeLessThan(15)
})

it('says nothing about preparing in a company of your own', async () => {
  openApp(shop, '/churn', { '/uploads': () => json([]) })
  expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
  expect(screen.queryByText(/being prepared/)).toBeNull()
})
