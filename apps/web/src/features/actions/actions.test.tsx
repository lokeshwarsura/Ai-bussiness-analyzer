import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { openApp } from '../../test-app'
import { actions, json, shop } from '../../test-data'

afterEach(() => vi.unstubAllGlobals())

const suggestion = (name: string) => screen.findByRole('region', { name })

it('shows each suggestion with the figures that triggered it', async () => {
  openApp(shop, '/actions?period=last_90_days')
  const mug = await suggestion('Give smaller discounts on Big mug')
  expect(within(mug).getByRole('button', { name: /^-₹60\.00/ })).toBeVisible()
  expect(mug).toHaveTextContent('Discount on all sales')
  expect(mug).toHaveTextContent('Found by: a category or product sold for less than it cost')
  expect(within(mug).getByRole('link', { name: 'Open in Sales' })).toHaveAttribute(
    'href',
    '/c/shop/sales?period=last_90_days&product=MUG',
  )
})

it('leads from a figure to the orders behind it', async () => {
  openApp(shop, '/actions')
  const mug = await suggestion('Give smaller discounts on Big mug')
  await userEvent.click(within(mug).getByRole('button', { name: /^-₹60\.00/ }))
  const orders = await screen.findByRole('link', { name: 'See the orders behind it' })
  expect(orders).toHaveAttribute(
    'href',
    '/c/shop/sales?period=custom&from=2026-03-01&to=2026-03-31&product=MUG#orders',
  )
})

it('does not narrow the orders of a figure about all sales', async () => {
  openApp(shop, '/actions')
  const mug = await suggestion('Give smaller discounts on Big mug')
  await userEvent.click(within(mug).getByRole('button', { name: /^20\.8%/ }))
  expect(await screen.findByRole('link', { name: 'See the orders behind it' })).toHaveAttribute(
    'href',
    '/c/shop/sales?period=custom&from=2026-03-01&to=2026-03-31#orders',
  )
})

it('opens Marketing on the dates of the suggestion, which are not its own latest ones', async () => {
  openApp(shop, '/actions?period=last_90_days')
  const social = await suggestion('Review what you spend on Social')
  expect(within(social).getByRole('link', { name: 'Open in Marketing' })).toHaveAttribute(
    'href',
    '/c/shop/marketing?period=custom&from=2026-03-01&to=2026-03-31',
  )
  // These figures do not come from orders.
  await userEvent.click(within(social).getByRole('button', { name: /^0\.60×/ }))
  expect(await screen.findByRole('dialog')).toHaveTextContent('What it means')
  expect(screen.queryByRole('link', { name: /orders/ })).toBeNull()
})

it('lists every rule, also those that found nothing', async () => {
  openApp(shop, '/actions')
  const rules = await suggestion('What was checked')
  const [discounted, , , , cancel] = within(rules).getAllByRole('listitem')
  expect(discounted).toHaveTextContent('1 suggestion')
  expect(cancel).toHaveTextContent('Upload your subscriptions to see who may cancel.')
  expect(within(cancel!).getByRole('link', { name: 'Add subscriptions' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=subscriptions',
  )
})

it('offers no upload to a person who cannot add files', async () => {
  openApp({ ...shop, role: 'viewer' }, '/actions')
  const rules = await suggestion('What was checked')
  expect(rules).toHaveTextContent('Upload your subscriptions')
  expect(within(rules).queryByRole('link')).toBeNull()
})

it('says that nothing stands out', async () => {
  openApp(shop, '/actions', {
    '/actions': () =>
      json({
        ...actions,
        actions: [],
        rules: actions.rules.map((rule) => ({
          ...rule,
          found: 0,
          reason: 'Nothing matches in this period.',
          needs_upload: null,
        })),
      }),
  })
  expect(await screen.findByText(/No rule found anything/)).toBeVisible()
  expect(await suggestion('What was checked')).toBeVisible()
})

it('asks for data when there is none', async () => {
  openApp(shop, '/actions', {
    '/actions': () =>
      json({
        ...actions,
        period: null,
        actions: [],
        rules: actions.rules.map((rule) => ({
          ...rule,
          found: 0,
          reason: 'Upload your sales to see this.',
          needs_upload: 'sales',
        })),
      }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByRole('link', { name: 'Add sales' })).toBeVisible()
  expect(screen.queryByText('What was checked')).toBeNull()
})

const notWorkedOut = () =>
  json({
    ...actions,
    rules: actions.rules.map((rule) =>
      rule.key === 'unhappy_reviews'
        ? { ...rule, reason: 'This has not been worked out yet.', can_start: 'review_themes' }
        : rule,
    ),
  })

it('starts an analysis that has not run, and looks again', async () => {
  let asked = 0
  const { fetch } = openApp(shop, '/actions', {
    '/actions': () => {
      asked += 1
      return asked === 1 ? notWorkedOut() : json(actions)
    },
    '/analyses/review_themes/start': () => json({ state: 'waiting' }),
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Work it out' }))
  await waitFor(() => expect(asked).toBe(2))
  const started = fetch.mock.calls.map(([request]) => request.url)
  expect(started.filter((url) => url.endsWith('/analyses/review_themes/start'))).toHaveLength(1)
})

it('offers a viewer no analysis to start', async () => {
  openApp({ ...shop, role: 'viewer' }, '/actions', { '/actions': notWorkedOut })
  expect(await screen.findByText('This has not been worked out yet.')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Work it out' })).toBeNull()
})

it('looks again while an analysis is running', async () => {
  let asked = 0
  openApp(shop, '/actions', {
    '/actions': () => {
      asked += 1
      const waiting = asked === 1
      return json({
        ...actions,
        rules: actions.rules.map((rule) => ({ ...rule, waiting })),
      })
    },
  })
  await suggestion('What was checked')
  await waitFor(() => expect(asked).toBe(2), { timeout: 4000 })
})
