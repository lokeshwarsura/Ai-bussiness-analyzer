import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { openApp } from '../../test-app'
import { channels, json, marketing, shop, upload } from '../../test-data'

const table = () => screen.findByRole('region', { name: 'By channel' })
const row = async (name: string) =>
  (await screen.findByRole('rowheader', { name })).closest('tr') as HTMLElement
const headers = async () =>
  within(await table())
    .getAllByRole('columnheader')
    .map((cell) => cell.textContent)

const NO_REVENUE =
  'None of this spend has attributed revenue recorded. Add it to your Marketing upload.'
const missing = {
  value: null,
  reason: NO_REVENUE,
  needs_upload: 'marketing',
  coverage: null,
} as const

afterEach(() => vi.unstubAllGlobals())

it('shows the four figures, and the return as a multiple', async () => {
  openApp(shop, '/marketing')
  expect(await screen.findByRole('button', { name: /^₹500\.00/ })).toBeVisible()
  expect(screen.getByRole('button', { name: /^1\.50×/ })).toBeVisible()
  expect(screen.getAllByText('Covers 50.0% of spend')).toHaveLength(2)
  await userEvent.click(screen.getByRole('button', { name: /^1\.50×/ }))
  const working = await screen.findByRole('dialog')
  expect(working).toHaveTextContent('1.502299')
  expect(working).toHaveTextContent('Attributed revenue divided by spend.')
  // The figures do not come from orders.
  expect(within(working).queryByRole('link', { name: /orders/ })).toBeNull()
})

it('shows spend and return for every channel', async () => {
  openApp(shop, '/marketing')
  const search = await row('Search')
  expect(search).toHaveTextContent('₹300.10')
  expect(search).toHaveTextContent('60.0%')
  expect(search).toHaveTextContent('3.00×')
  expect(search).toHaveTextContent('For 33.4% of its spend')
  // Nothing came back, which is not the same as not knowing.
  const social = await row('Social')
  expect(social).toHaveTextContent('0.00×')
  expect(social).toHaveTextContent('Less than was spent')
  expect(await row('Print')).toHaveTextContent(/Not available.*Not available/)
  const email = await row('Email')
  expect(email).toHaveTextContent('Nothing spent')
  expect(email).not.toHaveTextContent('×')
})

it('does not say that nothing was spent on a channel that cost money', async () => {
  const email = { ...channels.channels[3]!, spend: '500', share: '0.5', revenue_complete: false }
  openApp(shop, '/marketing', {
    '/metrics/marketing/channels': () => json({ ...channels, channels: [email] }),
  })
  const cells = within(await row('Email')).getAllByRole('cell')
  expect(cells.at(-1)).toHaveTextContent('Not available')
  expect(cells.at(-1)).toHaveTextContent('No spend in the rows with revenue')
})

it('warns when the files credit more than all orders brought in', async () => {
  openApp(shop, '/marketing', {
    '/metrics/marketing/summary': () => json({ ...marketing, sold: '310.2' }),
  })
  const warning = await screen.findByText(/more than you sold/)
  expect(warning).toHaveTextContent('credit ₹375.80')
  expect(warning).toHaveTextContent('all your orders in this period come to ₹310.20')
})

it('says nothing about it otherwise', async () => {
  openApp(shop, '/marketing')
  await table()
  expect(screen.queryByText(/more than you sold/)).toBeNull()
})

it('shows only spend and clicks without attributed revenue', async () => {
  openApp(shop, '/marketing', {
    '/metrics/marketing/summary': () =>
      json({
        ...marketing,
        figures: marketing.figures.map((figure) =>
          ['spend', 'clicks'].includes(figure.key) ? figure : { ...figure, ...missing },
        ),
      }),
    '/metrics/marketing/channels': () =>
      json({
        ...channels,
        channels: channels.channels.map((channel) => ({
          ...channel,
          attributed_revenue: null,
          return_on_ad_spend: null,
          coverage: null,
        })),
      }),
  })
  expect(await screen.findByText(NO_REVENUE)).toBeVisible()
  expect(screen.getByRole('link', { name: 'Add marketing' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=marketing',
  )
  expect(await headers()).toEqual(['Channel', 'Spend', 'Share of spend', 'Clicks'])
  expect(screen.getByRole('main')).not.toHaveTextContent('×')
  expect(screen.queryByRole('heading', { name: 'Return on ad spend' })).toBeNull()
})

it('asks for marketing when there is none', async () => {
  openApp(shop, '/marketing', {
    '/metrics/marketing/summary': () =>
      json({ ...marketing, data: null, period: null, figures: [] }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByRole('link', { name: 'Add marketing' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=marketing',
  )
  expect(screen.queryByRole('region', { name: 'By channel' })).toBeNull()
})

it('explains marketing that is only in another currency', async () => {
  openApp(shop, '/marketing', {
    '/metrics/marketing/summary': () =>
      json({ ...marketing, data: null, period: null, figures: [] }),
    '/uploads': () => json([{ ...upload, dataset: 'marketing', status: 'committed' }]),
  })
  expect(await screen.findByText('No marketing spend in INR yet')).toBeVisible()
})

it('says so when the period has no marketing', async () => {
  const reason = 'There is no marketing in your files for this period.'
  openApp(shop, '/marketing', {
    '/metrics/marketing/summary': () =>
      json({
        ...marketing,
        figures: marketing.figures.map((figure) => ({
          ...figure,
          value: null,
          reason,
          coverage: null,
        })),
      }),
    '/metrics/marketing/channels': () => json({ ...channels, reason, total: 0, channels: [] }),
  })
  expect(await screen.findByText(reason)).toBeVisible()
  expect(screen.queryByRole('table')).toBeNull()
  // The period can still be changed.
  expect(screen.getByLabelText('Period')).toBeVisible()
})

it('asks for the chosen period and page', async () => {
  const { fetch } = openApp(shop, '/marketing?period=last_30_days', {
    '/metrics/marketing/channels': () => json({ ...channels, total: 45 }),
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Next' }))
  const asked = fetch.mock.calls.map(([request]) => new URL(request.url))
  const last = asked.filter((url) => url.pathname.endsWith('/marketing/channels')).at(-1)!
  expect(Object.fromEntries(last.searchParams)).toMatchObject({
    preset: 'last_30_days',
    offset: '20',
  })
  const summary = asked.find((url) => url.pathname.endsWith('/marketing/summary'))!
  expect(summary.searchParams.get('preset')).toBe('last_30_days')
})
