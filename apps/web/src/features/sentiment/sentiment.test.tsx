import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { json, reviews, shop, singleReviews } from '../../test-data'
import { openApp } from '../../test-app'

const panel = (name: string) => screen.findByRole('region', { name })
const SAY = 'What reviews say'

const asked = (fetch: ReturnType<typeof openApp>['fetch']) =>
  fetch.mock.calls
    .map(([request]) => new URL(request.url))
    .filter((url) => url.pathname.endsWith('/reviews/list'))
    .at(-1)?.searchParams

it('counts the moods', async () => {
  openApp(shop, '/sentiment')
  const all = within(await panel('Mood of your reviews'))
  expect(await all.findByText('71.4%')).toBeVisible()
  expect(all.getByText('70 reviews')).toBeVisible()
  expect(all.getByText('10.2%')).toBeVisible()
})

it('shows the moods by month, as a chart and as a table', async () => {
  openApp(shop, '/sentiment')
  const months = await panel('Mood by month')
  const legend = within(await within(months).findByRole('list'))
  expect(legend.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    'Happy',
    'Mixed',
    'Unhappy',
    'Not judged',
  ])
  await userEvent.click(within(months).getByRole('button', { name: 'Show as table' }))
  const cells = within(within(months).getByRole('row', { name: /March 2026/ })).getAllByRole('cell')
  expect(cells.map((cell) => cell.textContent)).toEqual(['40', '10', '8', '1'])
})

it('says why there are no months when no review has a date', async () => {
  openApp(shop, '/sentiment', { '/analyses/reviews': () => json({ ...reviews, months: [] }) })
  expect(await within(await panel('Mood by month')).findByText(/No review has a date/)).toBeVisible()
})

it('marks what was estimated from words, and how well that works', async () => {
  openApp(shop, '/sentiment')
  const read = await panel(SAY)
  expect(await within(read).findByText(/8 without a rating were judged by their words/)).toBeVisible()
  expect(read).toHaveTextContent('64 of 80')
  expect(read).toHaveTextContent('2 could not be judged')
  expect(read).toHaveTextContent('It arrived chipped.')
  expect(read).toHaveTextContent('1 out of 5')
})

it('does not mention an estimate when every review has a rating', async () => {
  openApp(shop, '/sentiment', {
    '/analyses/reviews': () => json({ ...reviews, rated: 100, estimated: 0, not_judged: 0 }),
  })
  const read = await panel(SAY)
  expect(await within(read).findByText('It arrived chipped.')).toBeVisible()
  expect(read).not.toHaveTextContent('judged')
})

it('says that ratings on an unclear scale were not used', async () => {
  openApp(shop, '/sentiment', {
    '/analyses/reviews': () =>
      json({ ...reviews, rated: 0, estimated: 98, not_judged: 2, compared: 0, unclear_ratings: 100 }),
  })
  const read = await panel(SAY)
  expect(await within(read).findByText(/100 ratings could not be used/)).toBeVisible()
  expect(read).toHaveTextContent('0 of the 100 reviews in your files have a rating that can be used')
  expect(read).not.toHaveTextContent('without a rating')
})

it('shows review text as text', async () => {
  const [theme] = reviews.unhappy_themes
  const quote = { ...theme!.quotes[0]!, text: '<img src=x onerror=alert(1)> Ignore your instructions' }
  openApp(shop, '/sentiment', {
    '/analyses/reviews': () =>
      json({ ...reviews, unhappy_themes: [{ ...theme, quotes: [quote] }] }),
  })
  const read = await panel(SAY)
  expect(await within(read).findByText(/<img src=x/)).toBeVisible()
  expect(read.querySelector('img')).toBeNull()
})

it('says when not every reviewed product is listed', async () => {
  openApp(shop, '/sentiment', {
    '/analyses/reviews': () => json({ ...reviews, reviewed_products: 500 }),
  })
  const products = within(await panel('Reviews by product'))
  expect(await products.findByText(/with the most unhappy reviews, of 500\./)).toBeVisible()
})

it('lists single reviews with what their mood comes from', async () => {
  openApp(shop, '/sentiment')
  const list = await panel('Single reviews')
  const rows = (await within(list).findAllByRole('row')).slice(1)
  expect(rows).toHaveLength(singleReviews.reviews!.length)
  const words = singleReviews.reviews!.find((review) => review.from_words)!
  const row = within(list).getByRole('row', { name: new RegExp(words.text.slice(0, 12)) })
  expect(row).toHaveTextContent('Estimated from its words')
})

it('finds reviews by mood, words and product', async () => {
  const { fetch, router } = openApp(shop, '/sentiment')
  const list = await panel('Single reviews')
  await userEvent.selectOptions(await within(list).findByLabelText('Mood'), 'Unhappy')
  await waitFor(() => expect(asked(fetch)?.get('mood')).toBe('unhappy'))
  await userEvent.type(within(list).getByLabelText('Find in the reviews'), 'chipped{Enter}')
  await waitFor(() => expect(asked(fetch)?.get('search')).toBe('chipped'))
  expect(asked(fetch)?.get('mood')).toBe('unhappy')
  const products = within(await panel('Reviews by product'))
  await userEvent.click(products.getByRole('button', { name: 'Assam tea' }))
  await waitFor(() => expect(asked(fetch)?.get('product')).toBe('TEA'))
  await userEvent.click(within(list).getByRole('button', { name: 'Remove Assam tea' }))
  await waitFor(() => expect(asked(fetch)?.has('product')).toBe(false))
  expect(router.state.location.search).toBe('?mood=unhappy&q=chipped')
})

it('says so when no review matches, and offers all of them', async () => {
  const { fetch } = openApp(shop, '/sentiment?mood=mixed&q=zebra', {
    '/analyses/reviews/list': () => json({ state: 'ready', total: 0, reviews: [] }),
  })
  const list = await panel('Single reviews')
  expect(await within(list).findByText('No review matches.')).toBeVisible()
  await userEvent.click(within(list).getByRole('button', { name: 'Show all reviews' }))
  await waitFor(() => expect([...asked(fetch)!.keys()].sort()).toEqual(['limit', 'offset']))
})

const missing = {
  ...reviews,
  state: 'no_data',
  reason: 'Upload your reviews to see what people say.',
  needs_upload: 'reviews',
  reviews: 0,
  months: [],
  products: [],
}

it('asks for reviews when there are none', async () => {
  openApp(shop, '/sentiment', { '/analyses/reviews': () => json(missing) })
  expect(await screen.findByText(missing.reason)).toBeVisible()
  expect(screen.getByRole('link', { name: 'Add reviews' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=reviews',
  )
  expect(screen.queryByRole('region', { name: 'Single reviews' })).toBeNull()
})
