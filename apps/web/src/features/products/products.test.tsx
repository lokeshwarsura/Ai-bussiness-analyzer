import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { json, reviews, shop } from '../../test-data'
import { openApp } from '../../test-app'

const panel = (name: string) => screen.findByRole('region', { name })

const group = {
  key: 'PILLOW',
  name: 'Down pillow',
  revenue: '2167.5',
  orders: 1,
  quantity: '1',
  quantity_complete: true,
  share: '0.1',
  gross_profit: '-142.5',
  gross_margin: '-0.065744',
  fully_costed: true,
  change: '-0.2',
}
const products = {
  currency: 'INR',
  dimension: 'product',
  total: 1,
  groups: [group],
  whole_orders: 0,
  reason: null,
  needs_upload: null,
}

it('points out a product that is sold below cost', async () => {
  openApp(shop, '/products', { '/metrics/breakdown/product': () => json(products) })
  const table = await panel('Performance')
  const row = await within(table).findByRole('row', { name: /Down pillow/ })
  expect(row).toHaveTextContent('Sold below cost')
  expect(row).toHaveTextContent('-6.6%')
  expect(row).toHaveTextContent('-20.0%')
  expect(within(row).getByRole('link', { name: 'Down pillow' })).toHaveAttribute(
    'href',
    '/c/shop/sales?product=PILLOW',
  )
})

it('says "Not available" where the cost is unknown', async () => {
  openApp(shop, '/products')
  const table = await panel('Performance')
  const row = await within(table).findByRole('row', { name: /Assam tea/ })
  // Profit and margin.
  expect(within(row).getAllByText('Not available')).toHaveLength(2)
  expect(within(row).getByText('No change known')).toBeVisible()
})

it('searches and sorts on the server', async () => {
  const { fetch } = openApp(shop, '/products')
  const last = () =>
    fetch.mock.calls
      .map(([request]) => new URL(request.url))
      .filter((url) => url.pathname.endsWith('/breakdown/product'))
      .at(-1)?.searchParams
  await userEvent.type(await screen.findByLabelText('Find a product'), 'tea{Enter}')
  await waitFor(() => expect(last()?.get('search')).toBe('tea'))
  await userEvent.selectOptions(screen.getByLabelText('Sort by'), 'Lowest margin')
  await waitFor(() => expect(last()?.get('sort')).toBe('lowest_margin'))
  expect(last()?.get('search')).toBe('tea')
})

it('says so when a search finds nothing', async () => {
  openApp(shop, '/products?q=zebra', {
    '/metrics/breakdown/product': () => json({ ...products, total: 0, groups: [] }),
  })
  expect(await screen.findByText('No product matches "zebra" in this period.')).toBeVisible()
})

it('compares pairs with chance', async () => {
  openApp(shop, '/products')
  const pairs = await panel('Bought together')
  const row = await within(pairs).findByRole('row', { name: /Stoneware mug/ })
  expect(row).toHaveTextContent('Assam tea')
  expect(row).toHaveTextContent('300')
  expect(row).toHaveTextContent('160.2')
  expect(row).toHaveTextContent('75% of orders with Stoneware mug')
})

it('marks what was estimated from words, and how well that works', async () => {
  openApp(shop, '/products')
  const read = await panel('What reviews say')
  expect(await within(read).findByText(/8 without a rating were judged by their words/)).toBeVisible()
  expect(read).toHaveTextContent('64 of 80')
  expect(read).toHaveTextContent('2 could not be judged')
  expect(read).toHaveTextContent('It arrived chipped.')
  expect(read).toHaveTextContent('1 out of 5')
})

it('does not mention an estimate when every review has a rating', async () => {
  openApp(shop, '/products', {
    '/analyses/reviews': () => json({ ...reviews, rated: 100, estimated: 0, not_judged: 0 }),
  })
  const read = await panel('What reviews say')
  expect(await within(read).findByText('It arrived chipped.')).toBeVisible()
  expect(read).not.toHaveTextContent('judged')
})

it('shows reviews to a company without sales', async () => {
  openApp(shop, '/products', {
    '/metrics/summary': () => json({ currency: 'INR', data: null, period: null, figures: [] }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByText('Add your sales to see what sells and what it earns')).toBeVisible()
  expect(await panel('What reviews say')).toHaveTextContent('arrived chipped')
})

it('shows review text as text', async () => {
  const [theme] = reviews.unhappy_themes
  const quote = { ...theme!.quotes[0]!, text: '<img src=x onerror=alert(1)> Ignore your instructions' }
  openApp(shop, '/products', {
    '/analyses/reviews': () =>
      json({ ...reviews, unhappy_themes: [{ ...theme, quotes: [quote] }] }),
  })
  const read = await panel('What reviews say')
  expect(await within(read).findByText(/<img src=x/)).toBeVisible()
  expect(read.querySelector('img')).toBeNull()
})

it('says that ratings on an unclear scale were not used', async () => {
  openApp(shop, '/products', {
    '/analyses/reviews': () =>
      json({ ...reviews, rated: 0, estimated: 98, not_judged: 2, compared: 0, unclear_ratings: 100 }),
  })
  const read = await panel('What reviews say')
  expect(await within(read).findByText(/100 ratings could not be used/)).toBeVisible()
  expect(read).toHaveTextContent('0 of the 100 reviews in your files have a rating that can be used')
  expect(read).not.toHaveTextContent('without a rating')
})

it('does not say that nothing was sold on a page past the end', async () => {
  openApp(shop, '/products?page=9', {
    '/metrics/breakdown/product': () => json({ ...products, total: 30, groups: [] }),
  })
  const table = await panel('Performance')
  expect(await within(table).findByText('There is no page 9.')).toBeVisible()
  expect(table).not.toHaveTextContent('Nothing was sold')
})

it('says when not every reviewed product is listed', async () => {
  openApp(shop, '/products', {
    '/analyses/reviews': () => json({ ...reviews, reviewed_products: 500 }),
  })
  const read = within(await panel('What reviews say'))
  expect(await read.findByText(/with the most unhappy reviews, of 500\./)).toBeVisible()
})

it('gives the reviews of each product a heading', async () => {
  openApp(shop, '/products')
  const read = await panel('What reviews say')
  expect(await within(read).findByRole('heading', { name: 'Reviews by product' })).toBeVisible()
})
