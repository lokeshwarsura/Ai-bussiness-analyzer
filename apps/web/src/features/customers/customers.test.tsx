import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it } from 'vitest'
import { preferences } from '../../lib/preferences'
import { churn, customer, json, segments, shop } from '../../test-data'
import { openApp } from '../../test-app'

const nothing = { data: null, period: null, figures: [] }
const panel = (name: string) => screen.findByRole('region', { name })

const asked = (fetch: ReturnType<typeof openApp>['fetch'], path: string) =>
  fetch.mock.calls.map(([request]) => new URL(request.url)).filter((url) => url.pathname.endsWith(path))

beforeEach(() => {
  localStorage.clear()
  preferences.reload()
})

it('shows how the customers are divided, with a way to their customers and to the comparison', async () => {
  openApp(shop, '/customers')
  const shares = await panel('Customer segments')
  expect(await within(shares).findByRole('link', { name: 'Best' })).toHaveAttribute(
    'href',
    '/c/shop/customers?segment=best',
  )
  expect(within(shares).getByRole('link', { name: 'Compare them' })).toHaveAttribute(
    'href',
    '/c/shop/segments',
  )
})

it('shows the customers of one segment, and everybody again', async () => {
  const { fetch } = openApp(shop, '/customers')
  await userEvent.selectOptions(await screen.findByLabelText('Segment'), 'Slipping away')
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.get('segment')).toBe('slipping'),
  )
  expect(await panel('Slipping away customers')).toBeVisible()
  await userEvent.selectOptions(screen.getByLabelText('Segment'), 'All')
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.has('segment')).toBe(false),
  )
})

it('hides columns that are not wanted, and remembers that', async () => {
  openApp(shop, '/customers')
  const all = await panel('All customers')
  expect(await within(all).findByRole('columnheader', { name: 'First purchase' })).toBeVisible()
  await userEvent.click(within(all).getByRole('button', { name: 'Columns' }))
  await userEvent.click(within(all).getByRole('checkbox', { name: 'First purchase' }))
  expect(within(all).queryByRole('columnheader', { name: 'First purchase' })).toBeNull()
  // The name of the customer is always there, so it is not offered.
  expect(within(all).queryByRole('checkbox', { name: 'Customer' })).toBeNull()
  expect(preferences.get().hidden).toEqual(['first'])
  await userEvent.click(within(all).getByRole('checkbox', { name: 'First purchase' }))
  expect(within(all).getByRole('columnheader', { name: 'First purchase' })).toBeVisible()
})

it('leads a company with subscriptions and no sales to its churn', async () => {
  openApp(shop, '/customers', { '/customers/summary': () => json(nothing), '/uploads': () => json([]) })
  expect(await screen.findByText('Add your sales to see who buys again and who has stopped')).toBeVisible()
  expect(await screen.findByRole('link', { name: 'See your subscriptions' })).toHaveAttribute(
    'href',
    '/c/shop/churn',
  )
})

it('says nothing about churn when there are neither sales nor subscriptions', async () => {
  openApp(shop, '/customers', {
    '/customers/summary': () => json(nothing),
    '/customers/churn': () => json({ ...churn, known_until: null, months: [] }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByText('Add your sales to see who buys again and who has stopped')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'See your subscriptions' })).toBeNull()
})

it('offers no filter by segment when there are too few customers for segments', async () => {
  const reason = 'Segments need 100 customers with a purchase. Your data has 20.'
  openApp(shop, '/customers', {
    '/customers/segments': () => json({ ...segments, reason, limits: null, segments: [] }),
  })
  expect(await screen.findByText(reason)).toBeVisible()
  expect(screen.queryByLabelText('Segment')).toBeNull()
})

it('searches for a customer', async () => {
  const { fetch } = openApp(shop, '/customers')
  await userEvent.type(await screen.findByLabelText('Find a customer'), 'C1{Enter}')
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.get('search')).toBe('C1'),
  )
})

it('marks a month whose customers have not all had enough days', async () => {
  openApp(shop, '/customers')
  const back = await panel('Coming back')
  expect(await within(back).findByText('25.0%')).toBeVisible()
  expect(within(back).getByText('Too early')).toBeVisible()
})

it('shows one customer with a suggestion and the facts behind it', async () => {
  const { fetch } = openApp(shop, '/customers/customer?id=C1')
  expect(await screen.findByRole('heading', { level: 1, name: 'Customer C1' })).toBeVisible()
  const next = await panel('Suggestion')
  expect(next).toHaveTextContent('Contact them personally')
  expect(next).toHaveTextContent('No purchase for 86 days')
  await waitFor(() => {
    const url = asked(fetch, '/metrics/orders').at(-1)
    expect(url?.searchParams.get('customer')).toBe('C1')
    expect(url?.searchParams.get('preset')).toBe('all')
  })
})

it('does not repeat the customer in every row of their own orders', async () => {
  openApp(shop, '/customers/customer?id=C1')
  const orders = await panel('1 order')
  expect(within(orders).getByRole('columnheader', { name: 'Date' })).toBeVisible()
  expect(within(orders).queryByRole('columnheader', { name: 'Customer' })).toBeNull()
})

it('shows a customer who has a subscription and no orders', async () => {
  const plan = { start_date: '2026-01-01', end_date: null, plan: 'Monthly', price: '490', currency: 'INR' }
  openApp(shop, '/customers/customer?id=C1', {
    '/customers/customer': () =>
      json({
        ...customer,
        until: null,
        orders: 0,
        purchases: 0,
        first_purchase: null,
        last_purchase: null,
        revenue: null,
        scores: null,
        gap: null,
        lapsing: false,
        subscribed: true,
        subscriptions: [plan],
        suggestion: null,
      }),
  })
  expect(await panel('Subscriptions')).toHaveTextContent('Monthly')
  expect(screen.queryByRole('region', { name: 'Suggestion' })).toBeNull()
  expect(screen.queryByText('null')).toBeNull()
})

it('leads back from a page past the end', async () => {
  const { fetch } = openApp(shop, '/customers?page=8', {
    '/customers/list': () =>
      json({ currency: 'INR', reason: null, needs_upload: null, total: 50, customers: [] }),
  })
  const all = await panel('All customers')
  expect(await within(all).findByText('There is no page 8.')).toBeVisible()
  expect(all).not.toHaveTextContent('No customer')
  await userEvent.click(within(all).getByRole('button', { name: 'Go to the last page' }))
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.get('offset')).toBe('40'),
  )
})

it('keeps the place of a keyboard user who searches', async () => {
  const { fetch, router } = openApp(shop, '/customers')
  await userEvent.type(await screen.findByLabelText('Find a customer'), 'C1{Enter}')
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.get('search')).toBe('C1'),
  )
  expect(screen.getByLabelText('Find a customer')).toHaveFocus()
  // The field still follows the address.
  await act(() => router.navigate('/c/shop/customers?q=C2'))
  expect(screen.getByLabelText('Find a customer')).toHaveValue('C2')
})

it('says that a search looked in one segment, and offers the others', async () => {
  const { fetch } = openApp(shop, '/customers?segment=best&q=C1', {
    '/customers/list': () =>
      json({ currency: 'INR', reason: null, needs_upload: null, total: 0, customers: [] }),
  })
  const best = await panel('Best customers')
  expect(await within(best).findByText(/No customer ID in this segment contains "C1"/)).toBeVisible()
  await userEvent.click(within(best).getByRole('button', { name: 'Search all customers' }))
  await waitFor(() => {
    const url = asked(fetch, '/customers/list').at(-1)
    expect(url?.searchParams.has('segment')).toBe(false)
    expect(url?.searchParams.get('search')).toBe('C1')
  })
})

it('says that orders in another currency are left out', async () => {
  openApp(shop, '/customers/customer?id=C1', {
    '/customers/customer': () =>
      json({
        ...customer,
        orders: 0,
        purchases: 0,
        first_purchase: null,
        last_purchase: null,
        revenue: null,
        orders_in_other_currencies: 3,
        scores: null,
        no_scores_reason: 'Their orders are in another currency than INR.',
        gap: null,
        lapsing: false,
        suggestion: null,
      }),
  })
  expect(await screen.findByText('3 orders in another currency are left out')).toBeVisible()
  expect(screen.queryByText('No orders')).toBeNull()
  expect(screen.getAllByText('None in INR').length).toBeGreaterThan(0)
})


it('counts the customers in the month they first bought, also months without any', async () => {
  const month = (day: string, customers: number) => ({ month: day, customers, came_back: [null, null] })
  openApp(shop, '/customers', {
    '/customers/cohorts': () =>
      json({ ...segments, windows: [30, 90], months: [month('2026-02-01', 7), month('2025-11-01', 1)] }),
  })
  const added = await panel('New customers by month')
  await userEvent.click(await within(added).findByRole('button', { name: 'Show as table' }))
  const rows = within(added).getAllByRole('row').slice(1).map((row) => row.textContent)
  expect(rows).toEqual(['February 20267', 'January 20260', 'December 20250', 'November 20251'])
})
