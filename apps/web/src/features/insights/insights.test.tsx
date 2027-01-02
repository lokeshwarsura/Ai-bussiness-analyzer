import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { openApp } from '../../test-app'
import {
  churn,
  forecast,
  json,
  marketing,
  reviews,
  risk,
  segments,
  shop,
} from '../../test-data'

const list = () => screen.findByRole('region', { name: 'What stands out' })
const broken = () => json({}, 500)

it('shows every insight with its figures, what to do, and where to look', async () => {
  openApp(shop, '/insights')
  const all = await list()
  const risk = within(all)
    .getAllByRole('listitem')
    .find((item) => item.textContent.includes('12 subscribers have a high chance of cancelling'))!
  expect(risk).toHaveTextContent('High priority')
  expect(risk).toHaveTextContent('Risks')
  expect(risk).toHaveTextContent('11 of 20 cancelled')
  expect(risk).toHaveTextContent('Ask them what they need before they decide.')
  expect(within(risk).getByRole('link')).toHaveAttribute('href', '/c/shop/churn?level=high')
  // The most urgent ones come first.
  const first = within(all).getAllByRole('listitem')[0]!
  expect(first).toHaveTextContent('High priority')
})

it('keeps one kind or one priority, and says so in the address', async () => {
  const { router } = openApp(shop, '/insights')
  await list()
  const before = within(await list()).getAllByRole('listitem').length
  const priority = screen.getByRole('group', { name: 'Priority' })
  expect(within(priority).getByRole('button', { name: `All ${before}` })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(within(priority).getByRole('button', { name: /^High/ }))
  expect(router.state.location.search).toBe('?priority=high')
  for (const item of within(await list()).getAllByRole('listitem')) {
    expect(item).toHaveTextContent('High priority')
  }
  await userEvent.selectOptions(screen.getByLabelText('About'), 'Growth')
  expect(await screen.findByText('Nothing fits these filters')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Show all' }))
  expect(within(await list()).getAllByRole('listitem')).toHaveLength(before)
})

it('says from what size on a rule speaks up', async () => {
  openApp(shop, '/insights')
  const rules = await screen.findByRole('region', { name: 'What is looked at' })
  expect(rules).toHaveTextContent('5% or more')
  expect(rules).toHaveTextContent('Money is being lost, or customers are leaving.')
})

it('shows what it has when some figures did not load', async () => {
  openApp(shop, '/insights', { '/analyses/reviews': broken })
  expect(await list()).toBeVisible()
  expect(screen.getByText(/there may be more insights/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
})

it('asks for sales when there are none', async () => {
  const none = { reason: 'Upload your sales to see this.', needs_upload: 'sales' }
  const unknown = <Item extends object>(figures: Item[]) =>
    figures.map((figure) => ({ ...figure, ...none, value: null, comparisons: [] }))
  openApp(shop, '/insights', {
    '/metrics/summary': () => json({ data: null, period: null, currency: 'INR', figures: [] }),
    '/metrics/splits': () => json({ currency: 'INR', splits: [], ...none }),
    '/customers/segments': () => json({ ...segments, ...none, segments: [] }),
    '/customers/churn': () => json({ ...churn, known_until: null, months: [], figures: unknown(churn.figures) }),
    '/customers/lapsing': () => json({ ...segments, ...none, total: 0, revenue: null, customers: [] }),
    '/analyses/churn-risk': () => json({ ...risk, ...none, state: 'no_data', test: null, levels: [] }),
    '/analyses/reviews': () =>
      json({ ...reviews, ...none, state: 'no_data', happy_share: null, unhappy_share: null }),
    '/analyses/forecast': () => json({ ...forecast, ...none, state: 'no_data', total: null, test: null }),
    '/metrics/marketing/summary': () => json({ ...marketing, figures: unknown(marketing.figures) }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByRole('link', { name: 'Add sales' })).toBeVisible()
  expect(screen.queryByText(/Nothing stands out/)).toBeNull()
})

it('does not claim that there is nothing when nothing could be read', async () => {
  const paths = ['/metrics/summary', '/metrics/splits', '/metrics/attention', '/metrics/marketing/summary']
  const more = ['/customers/segments', '/customers/churn', '/customers/lapsing']
  const last = ['/analyses/churn-risk', '/analyses/reviews', '/analyses/forecast']
  openApp(
    shop,
    '/insights',
    Object.fromEntries([...paths, ...more, ...last].map((path) => [path, broken])),
  )
  expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong on our side')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
  expect(screen.queryByText(/Nothing stands out/)).toBeNull()
})
