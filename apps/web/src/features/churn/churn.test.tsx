import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { churn, json, risk, segments, shop } from '../../test-data'
import { openApp } from '../../test-app'

const panel = (name: string) => screen.findByRole('region', { name })
const NEXT = 'Who may cancel next'
const LATE = 'Away longer than usual'

const asked = (fetch: ReturnType<typeof openApp>['fetch'], path: string) =>
  fetch.mock.calls.map(([request]) => new URL(request.url)).filter((url) => url.pathname.endsWith(path))

const noSubscriptions = {
  ...churn,
  known_until: null,
  months: [],
  figures: churn.figures.map((figure) => ({
    ...figure,
    value: null,
    reason: 'Upload your subscriptions to see this.',
    needs_upload: 'subscriptions',
  })),
}

it('shows how many cancelled each month, as a chart and as a table', async () => {
  openApp(shop, '/churn')
  const months = await panel('Churn by month')
  expect(await within(months).findByText(/first day of a month/)).toBeVisible()
  await userEvent.click(within(months).getByRole('button', { name: 'Show as table' }))
  const row = within(months).getByRole('row', { name: /March 2026/ })
  expect(row).toHaveTextContent('340')
  expect(row).toHaveTextContent('17')
  expect(row).toHaveTextContent('5.0%')
})

it('divides the subscribers by risk and says what such a level meant in the test', async () => {
  openApp(shop, '/churn')
  const levels = await panel('Subscribers by risk')
  const high = await within(levels).findByRole('row', { name: /High/ })
  expect(high).toHaveTextContent('50% or more')
  expect(high).toHaveTextContent('12')
  expect(high).toHaveTextContent('11 of 20 cancelled')
  expect(within(levels).getByRole('row', { name: /Medium/ })).toHaveTextContent('20% to 50%')
  expect(within(levels).getByRole('row', { name: /Low/ })).toHaveTextContent('Below 20%')
  expect(levels).toHaveTextContent('347 subscribers')
})

it('shows how the chances are spread', async () => {
  openApp(shop, '/churn')
  const spread = await panel('How the chances are spread')
  await userEvent.click(await within(spread).findByRole('button', { name: 'Show as table' }))
  expect(within(spread).getByRole('row', { name: /20% to 30%/ })).toHaveTextContent('30')
})

it('measures the prediction on days it had not seen, next to chance', async () => {
  openApp(shop, '/churn')
  const test = await panel('How good the prediction is')
  expect(await within(test).findByText('42.9%')).toBeVisible()
  expect(test).toHaveTextContent('15 of the 35 it picked cancelled')
  expect(test).toHaveTextContent('32.6%')
  expect(test).toHaveTextContent('15 of the 46 who cancelled')
  expect(test).toHaveTextContent('13.2%')
  expect(test).toHaveTextContent('which it had not seen')
})

it('marks what is predicted, and not what is counted', async () => {
  openApp(shop, '/churn')
  const next = await panel(NEXT)
  expect(within(next).getByText('Prediction')).toBeVisible()
  expect(within(await panel('Churn by month')).queryByText('Prediction')).toBeNull()
})

it('lists who may cancel with the chance, its level and the reasons', async () => {
  openApp(shop, '/churn')
  const next = await panel(NEXT)
  const row = await within(next).findByRole('row', { name: /C1/ })
  expect(row).toHaveTextContent('52%')
  expect(row).toHaveTextContent('High')
  expect(row).toHaveTextContent('Monthly')
  expect(row).toHaveTextContent('Subscribed for 30 days, shorter than most.')
  expect(within(row).getByRole('link', { name: 'C1' })).toHaveAttribute(
    'href',
    '/c/shop/customers/customer?id=C1',
  )
})

it('shows the subscribers of one level, and starts again at the first page', async () => {
  const { fetch, router } = openApp(shop, '/churn?risk=4')
  const next = await panel(NEXT)
  await userEvent.click(await within(next).findByRole('button', { name: 'Medium' }))
  await waitFor(() => {
    const url = asked(fetch, '/analyses/churn-risk').at(-1)
    expect(url?.searchParams.get('level')).toBe('medium')
    expect(url?.searchParams.get('offset')).toBe('0')
  })
  expect(router.state.location.search).toBe('?level=medium')
  expect(within(next).getByRole('button', { name: 'Medium' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(within(next).getByRole('button', { name: 'Most likely' }))
  await waitFor(() =>
    expect(asked(fetch, '/analyses/churn-risk').at(-1)?.searchParams.has('level')).toBe(false),
  )
})

it('says so when a level is empty', async () => {
  openApp(shop, '/churn?level=high', {
    '/analyses/churn-risk': () => json({ ...risk, total: 0, customers: [] }),
  })
  expect(await within(await panel(NEXT)).findByText('No subscriber has such a chance.')).toBeVisible()
})

it('lists nobody when the prediction is no better than chance', async () => {
  const reason = 'The prediction was not clearly better than picking at random, so nobody is listed.'
  const test = { ...risk.test!, found: 5, better_than_random: false }
  openApp(shop, '/churn', {
    '/analyses/churn-risk': () =>
      json({ ...risk, reason, test, predicted: 0, levels: [], spread: [], total: 0, customers: [] }),
  })
  const next = await panel(NEXT)
  expect(await within(next).findByText(reason)).toBeVisible()
  expect(within(next).queryByRole('table')).toBeNull()
  expect(within(next).queryByRole('button', { name: 'High' })).toBeNull()
  expect(await panel('How good the prediction is')).toHaveTextContent('5 of the 35 it picked cancelled')
  expect(screen.queryByRole('region', { name: 'Subscribers by risk' })).toBeNull()
})

it('explains an empty list when every subscription already has an end date', async () => {
  openApp(shop, '/churn', {
    '/analyses/churn-risk': () => json({ ...risk, already_ending: 600, total: 0, customers: [] }),
  })
  const next = await panel(NEXT)
  expect(await within(next).findByText(/600 subscribers have an end date already/)).toBeVisible()
})

const failed = { ...risk, state: 'failed', reason: 'Something went wrong.', test: null, predicted: 0, levels: [], spread: [], customers: [] }

it('lets an analyst start a failed analysis again', async () => {
  let started = false
  openApp({ ...shop, role: 'analyst' }, '/churn', {
    '/analyses/churn-risk': () => json(started ? risk : failed),
    '/analyses/churn_risk/start': () => {
      started = true
      return json({ state: 'waiting' })
    },
  })
  const next = await panel(NEXT)
  await userEvent.click(await within(next).findByRole('button', { name: 'Try again' }))
  expect(await within(next).findByText('52%')).toBeVisible()
})

it('does not offer that to a viewer', async () => {
  openApp({ ...shop, role: 'viewer' }, '/churn', { '/analyses/churn-risk': () => json(failed) })
  const next = await panel(NEXT)
  expect(await within(next).findByText('Something went wrong.')).toBeVisible()
  expect(within(next).queryByRole('button', { name: 'Try again' })).toBeNull()
})

it('waits for an analysis that is running', async () => {
  let asks = 0
  const waiting = { ...failed, state: 'waiting', reason: 'This is being worked out.' }
  openApp(shop, '/churn', {
    '/analyses/churn-risk': () => json(asks++ === 0 ? waiting : risk),
  })
  const next = await panel(NEXT)
  expect(await within(next).findByText('This is being worked out.')).toBeVisible()
  expect(await within(next).findByText('52%', {}, { timeout: 4000 })).toBeVisible()
})

it('says why a customer is overdue and links to them', async () => {
  openApp(shop, '/churn')
  const late = await panel(LATE)
  expect(await within(late).findByText(/longest gap between purchases was 30 days/)).toBeVisible()
  expect(late).toHaveTextContent('3 more have a running subscription')
  expect(within(late).getByRole('link', { name: 'C1' })).toHaveAttribute(
    'href',
    '/c/shop/customers/customer?id=C1',
  )
})

const nobody = { ...segments, total: 0, revenue: '0', customers: [], subscribers_left_out: 0 }

it('says that everybody is within their usual gap only when that is true', async () => {
  openApp(shop, '/churn', { '/customers/lapsing': () => json(nobody) })
  const late = await panel(LATE)
  expect(await within(late).findByText('Every customer is within their usual gap.')).toBeVisible()
})

it('says that the only customers past their usual gap are subscribers', async () => {
  openApp(shop, '/churn', {
    '/customers/lapsing': () => json({ ...nobody, subscribers_left_out: 5 }),
  })
  const late = await panel(LATE)
  expect(await within(late).findByText(/^5 customers have not bought/)).toHaveTextContent(
    'they have a running subscription, so nobody is listed',
  )
  expect(late).not.toHaveTextContent('Every customer')
})

it('asks for subscriptions when there are none, and still shows who stopped buying', async () => {
  openApp(shop, '/churn', { '/customers/churn': () => json(noSubscriptions) })
  const missing = await panel('Subscriptions')
  expect(within(missing).getByRole('link', { name: 'Add subscriptions' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=subscriptions',
  )
  expect(screen.queryByRole('region', { name: NEXT })).toBeNull()
  expect(within(await panel(LATE)).getByRole('link', { name: 'C1' })).toBeVisible()
})

it('shows churn to a company with subscriptions and no sales', async () => {
  const reason = 'Upload your sales to see this.'
  openApp(shop, '/churn', {
    '/customers/lapsing': () =>
      json({ ...nobody, revenue: null, reason, needs_upload: 'sales' }),
  })
  expect(await panel('Churn by month')).toBeVisible()
  expect(within(await panel(LATE)).getByRole('link', { name: 'Add sales' })).toBeVisible()
})

it('does not colour falling churn as bad news', async () => {
  const comparison = {
    basis: 'previous_period',
    period: { start: '2026-02-01', end: '2026-02-28' },
    value: '0.06',
    change: '-0.01',
    change_unit: 'points',
    reason: null,
  }
  const figures = [churn.figures[0], { ...churn.figures[1]!, comparisons: [comparison] }]
  openApp(shop, '/churn', { '/customers/churn': () => json({ ...churn, figures }) })
  const change = (await screen.findByText('-1.0 points')).closest('.change')
  expect(change).toHaveClass('change-better')
  expect(change).not.toHaveClass('change-worse')
})
