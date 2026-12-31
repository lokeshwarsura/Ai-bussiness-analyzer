import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { churn, customer, json, risk, segments, shop } from '../../test-data'
import { openApp } from '../../test-app'

const nothing = { data: null, period: null, figures: [] }
const panel = (name: string) => screen.findByRole('region', { name })

const asked = (fetch: ReturnType<typeof openApp>['fetch'], path: string) =>
  fetch.mock.calls.map(([request]) => new URL(request.url)).filter((url) => url.pathname.endsWith(path))

it('explains each segment with the limits that were used', async () => {
  openApp(shop, '/customers')
  const table = await panel('Segments')
  const best = await within(table).findByRole('row', { name: /Best/ })
  expect(best).toHaveTextContent('last 45 days')
  expect(best).toHaveTextContent('more than 3 purchases')
  expect(best).toHaveTextContent('₹9,000')
  expect(best).toHaveTextContent('20.0%')
  expect(best).toHaveTextContent('60.0%')
})

it('shows the customers of one segment, and everybody again', async () => {
  const { fetch } = openApp(shop, '/customers')
  const table = await panel('Segments')
  await userEvent.click(await within(table).findByRole('button', { name: 'Slipping away' }))
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.get('segment')).toBe('slipping'),
  )
  await userEvent.selectOptions(screen.getByLabelText('Segment'), 'All')
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.has('segment')).toBe(false),
  )
})

it('searches for a customer', async () => {
  const { fetch } = openApp(shop, '/customers')
  await userEvent.type(await screen.findByLabelText('Find a customer'), 'C1{Enter}')
  await waitFor(() =>
    expect(asked(fetch, '/customers/list').at(-1)?.searchParams.get('search')).toBe('C1'),
  )
})

it('says why a customer is overdue and links to them', async () => {
  openApp(shop, '/customers')
  const late = await panel('Away longer than usual')
  expect(await within(late).findByText(/longest gap between purchases was 30 days/)).toBeVisible()
  expect(late).toHaveTextContent('3 more have a running subscription')
  expect(within(late).getByRole('link', { name: 'C1' })).toHaveAttribute(
    'href',
    '/c/shop/customers/customer?id=C1',
  )
})

it('shows how the prediction did on a period it had not seen', async () => {
  openApp(shop, '/customers')
  const next = await panel('Who may cancel next')
  expect(await within(next).findByText(/15 of the 35/)).toBeVisible()
  expect(next).toHaveTextContent('4.6')
  expect(next).toHaveTextContent('52%')
  expect(next).toHaveTextContent('Subscribed for 30 days, shorter than most.')
})

it('lists nobody when the prediction is no better than chance', async () => {
  const reason = 'The prediction was not clearly better than picking at random, so nobody is listed.'
  const test = { ...risk.test!, found: 5, better_than_random: false }
  openApp(shop, '/customers', {
    '/analyses/churn-risk': () => json({ ...risk, reason, test, total: 0, customers: [] }),
  })
  const next = await panel('Who may cancel next')
  expect(await within(next).findByText(reason)).toBeVisible()
  expect(next).toHaveTextContent('5 of the 35')
  expect(within(next).queryByRole('table')).toBeNull()
})

it('shows churn to a company with subscriptions and no sales', async () => {
  openApp(shop, '/customers', { '/customers/summary': () => json(nothing), '/uploads': () => json([]) })
  expect(await screen.findByText('Add your sales to see who buys again and who has stopped')).toBeVisible()
  expect(await panel('Churn by month')).toHaveTextContent('5.0%')
  expect(screen.queryByRole('region', { name: 'Segments' })).toBeNull()
})

it('says nothing about churn when there are neither sales nor subscriptions', async () => {
  openApp(shop, '/customers', {
    '/customers/summary': () => json(nothing),
    '/customers/churn': () => json({ ...churn, known_until: null, months: [] }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByText('Add your sales to see who buys again and who has stopped')).toBeVisible()
  expect(screen.queryByRole('region', { name: 'Churn by month' })).toBeNull()
})

const failed = { ...risk, state: 'failed', reason: 'Something went wrong.', test: null, customers: [] }

it('lets an analyst start a failed analysis again', async () => {
  let started = false
  openApp({ ...shop, role: 'analyst' }, '/customers', {
    '/analyses/churn-risk': () => json(started ? risk : failed),
    '/analyses/churn_risk/start': () => {
      started = true
      return json({ state: 'waiting' })
    },
  })
  const next = await panel('Who may cancel next')
  await userEvent.click(await within(next).findByRole('button', { name: 'Try again' }))
  expect(await within(next).findByText('52%')).toBeVisible()
})

it('does not offer that to a viewer', async () => {
  openApp({ ...shop, role: 'viewer' }, '/customers', { '/analyses/churn-risk': () => json(failed) })
  const next = await panel('Who may cancel next')
  expect(await within(next).findByText('Something went wrong.')).toBeVisible()
  expect(within(next).queryByRole('button', { name: 'Try again' })).toBeNull()
})

it('waits for an analysis that is running', async () => {
  let asks = 0
  const waiting = { ...failed, state: 'waiting', reason: 'This is being worked out.' }
  openApp(shop, '/customers', {
    '/analyses/churn-risk': () => json(asks++ === 0 ? waiting : risk),
  })
  const next = await panel('Who may cancel next')
  expect(await within(next).findByText('This is being worked out.')).toBeVisible()
  expect(await within(next).findByText('52%', {}, { timeout: 4000 })).toBeVisible()
})

it('says where the segments come from', async () => {
  openApp(shop, '/customers')
  const table = await panel('Segments')
  await userEvent.click(
    await within(table).findByRole('button', { name: /^How this was worked out/ }),
  )
  const dialog = await screen.findByRole('dialog', { name: 'How this was worked out' })
  expect(dialog).toHaveTextContent('march sales.csv')
  expect(dialog).toHaveTextContent('Sum of line amounts, after discounts.')
})

it('gives the reason when there are too few customers for segments', async () => {
  const reason = 'Segments need 100 customers with a purchase. Your data has 20.'
  openApp(shop, '/customers', {
    '/customers/segments': () => json({ ...segments, reason, limits: null, segments: [] }),
  })
  expect(await screen.findByText(reason)).toBeVisible()
  // A filter by segment would have nothing to choose from.
  expect(screen.queryByLabelText('Segment')).toBeNull()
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

it('opens the orders of the dates that a table is about', async () => {
  const period = { start: '2024-04-01', end: '2026-03-31' }
  const provenance = { ...segments.provenance, period }
  openApp(shop, '/customers?period=last_30_days', {
    '/customers/segments': () => json({ ...segments, provenance }),
  })
  const table = await panel('Segments')
  await userEvent.click(
    await within(table).findByRole('button', { name: /^How this was worked out/ }),
  )
  expect(await screen.findByRole('link', { name: 'See the orders behind it' })).toHaveAttribute(
    'href',
    '/c/shop/sales?period=custom&from=2024-04-01&to=2026-03-31#orders',
  )
})

const nobody = { ...segments, total: 0, revenue: '0', customers: [], subscribers_left_out: 0 }

it('says that everybody is within their usual gap only when that is true', async () => {
  openApp(shop, '/customers', { '/customers/lapsing': () => json(nobody) })
  const late = await panel('Away longer than usual')
  expect(await within(late).findByText('Every customer is within their usual gap.')).toBeVisible()
})

it('says that the only customers past their usual gap are subscribers', async () => {
  openApp(shop, '/customers', {
    '/customers/lapsing': () => json({ ...nobody, subscribers_left_out: 5 }),
  })
  const late = await panel('Away longer than usual')
  expect(await within(late).findByText(/^5 customers have not bought/)).toHaveTextContent(
    'they have a running subscription, so nobody is listed',
  )
  expect(late).not.toHaveTextContent('Every customer')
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

it('explains an empty list when every subscription already has an end date', async () => {
  openApp(shop, '/customers', {
    '/analyses/churn-risk': () => json({ ...risk, already_ending: 600, total: 0, customers: [] }),
  })
  const next = await panel('Who may cancel next')
  expect(await within(next).findByText(/600 subscribers have an end date already/)).toBeVisible()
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

it('does not colour falling churn as bad news', async () => {
  const rate = { ...churn.figures[0]!, key: 'churn', label: 'Churn', unit: 'ratio', value: '0.05' }
  const comparison = {
    basis: 'previous_period',
    period: { start: '2026-02-01', end: '2026-02-28' },
    value: '0.06',
    change_unit: 'points',
    reason: null,
  }
  const figures = [{ ...rate, comparisons: [{ ...comparison, change: '-0.01' }] }]
  openApp(shop, '/customers', { '/customers/churn': () => json({ ...churn, figures }) })
  const change = (await screen.findByText('-1.0 points')).closest('.change')
  expect(change).toHaveClass('change-better')
  expect(change).not.toHaveClass('change-worse')
})
