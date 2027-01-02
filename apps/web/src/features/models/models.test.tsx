import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { openApp } from '../../test-app'
import { forecast, json, reviews, risk, shop } from '../../test-data'

const model = (name: string) => screen.findByRole('region', { name })

it('measures the forecast against the best simple rule', async () => {
  openApp(shop, '/models')
  const panel = await model('Sales forecast')
  expect(await within(panel).findByText(/Closer than the best simple rule/)).toBeVisible()
  const [used, simple] = within(panel).getAllByRole('listitem')
  expect(used).toHaveTextContent('Exponential smoothing Used8.2%')
  expect(simple).toHaveTextContent('Average of the last 8 weeks Best simple rule12.1%')
  expect(panel).toHaveTextContent('3 forecasts of 5 weeks')
  expect(panel).toHaveTextContent('30 full weeks of sales')
  expect(within(panel).getByRole('link', { name: 'Open Sales Forecasting' })).toHaveAttribute(
    'href',
    '/c/shop/forecast',
  )
})

it('says so when a simple rule is used instead', async () => {
  openApp(shop, '/models', {
    '/analyses/forecast': () => json({ ...forecast, better: false, method: 'average' }),
  })
  const panel = await model('Sales forecast')
  expect(await within(panel).findByText(/so the simple rule is used/)).toBeVisible()
  const [simple, other] = within(panel).getAllByRole('listitem')
  expect(simple).toHaveTextContent('Average of the last 8 weeks Used12.1%')
  expect(other).toHaveTextContent('Exponential smoothing 8.2%')
})

it('measures the risk of cancelling against picking at random', async () => {
  openApp(shop, '/models')
  const panel = await model('Risk of cancelling')
  expect(await within(panel).findByText(/Better than picking at random/)).toBeVisible()
  const bars = within(panel).getAllByRole('listitem')
  expect(bars[0]).toHaveTextContent('15 of 3542.9%')
  expect(bars[1]).toHaveTextContent('46 of 34913.2%')
  expect(bars[2]).toHaveTextContent('15 of 4632.6%')
})

it('does not praise a prediction that is no better than chance', async () => {
  const test = { ...risk.test!, better_than_random: false }
  openApp(shop, '/models', {
    '/analyses/churn-risk': () => json({ ...risk, test, reason: 'Not better than random.', customers: [] }),
  })
  const panel = await model('Risk of cancelling')
  expect(await within(panel).findByText(/nobody is called likely to cancel/)).toBeVisible()
  expect(within(panel).queryByText(/so it is used/)).toBeNull()
})

it('compares the mood of the words with the ratings', async () => {
  openApp(shop, '/models')
  const panel = await model('Mood of reviews')
  expect(await within(panel).findByText('80.0%')).toBeVisible()
  expect(panel).toHaveTextContent('64 of 80')
  expect(panel).toHaveTextContent('Used for the 8 reviews without a rating')
})

it('starts a model that has not run, and says what is missing for another', async () => {
  const { fetch } = openApp(shop, '/models', {
    '/analyses/churn-risk': () =>
      json({ ...risk, state: 'no_data', test: null, reason: 'Upload your subscriptions.', needs_upload: 'subscriptions' }),
    '/analyses/reviews': () =>
      json({ ...reviews, state: 'not_started', compared: 0, reason: 'This has not been worked out.' }),
  })
  const missing = await model('Risk of cancelling')
  expect(await within(missing).findByRole('link', { name: 'Add subscriptions' })).toBeVisible()
  await userEvent.click(await screen.findByRole('button', { name: 'Work it out' }))
  await waitFor(() =>
    expect(fetch.mock.calls.some(([request]) => request.url.endsWith('/review_themes/start'))).toBe(true),
  )
})
