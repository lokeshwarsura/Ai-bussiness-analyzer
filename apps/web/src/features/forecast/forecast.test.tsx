import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { openApp } from '../../test-app'
import { forecast, json, shop, upload } from '../../test-data'

const panel = (name: string) => screen.findByRole('region', { name })
const EXPECTED = 'Revenue expected in the next 5 weeks'

const open = (changed?: Partial<typeof forecast>) =>
  openApp(shop, '/forecast', {
    '/analyses/forecast': () => json({ ...forecast, ...changed }),
  })

afterEach(() => vi.unstubAllGlobals())

it('shows the amount with its range, rounded because it is an estimate', async () => {
  open()
  const lead = await panel(EXPECTED)
  expect(lead).toHaveTextContent('₹5,22,000')
  expect(lead).toHaveTextContent('Likely between ₹4,50,000 and ₹5,95,000')
  expect(lead).not.toHaveTextContent('522345')
})

it('shows how far off earlier forecasts were, next to the best simple rule', async () => {
  open()
  const lead = await panel(EXPECTED)
  expect(lead).toHaveTextContent('Exponential smoothing')
  expect(lead).toHaveTextContent('off by 8.2% of what was sold')
  expect(lead).toHaveTextContent('“Average of the last 8 weeks”, was off by 12.1%')
  expect(lead).toHaveTextContent('41 of the 50 weeks tested')
  expect(lead).toHaveTextContent('The total was too low in 1 test and too high in 2 tests.')
})

it('says so when no method was better than a simple rule', async () => {
  open({
    better: false,
    method: 'average',
    test: { ...forecast.test!, error: '0.121' },
  })
  const lead = await panel(EXPECTED)
  expect(lead).toHaveTextContent('No method was clearly better than a simple rule')
  expect(lead).toHaveTextContent('Average of the last 8 weeks')
  expect(lead).toHaveTextContent('off by 12.1% of what was sold')
  expect(lead).not.toHaveTextContent('8.2%')
})

it('says so when earlier forecasts were all too low', async () => {
  open({ test: { ...forecast.test!, too_low: 3, too_high: 0 } })
  const lead = await panel(EXPECTED)
  expect(lead).toHaveTextContent('The total was too low in every test, so expect more than this.')
})

it('refuses a short history and shows no figure', async () => {
  const reason = 'A forecast needs 26 full weeks of sales in a row. Yours have 10.'
  open({ reason, weeks: [], total: null, method: null, better: false, test: null })
  expect(await screen.findByText(reason)).toBeVisible()
  expect(screen.queryByText(/Likely between/)).toBeNull()
  expect(screen.queryByRole('button', { name: 'Show as table' })).toBeNull()
})

it('explains sales in another currency as the other screens do', async () => {
  const nothing = { history: [], weeks: [], total: null, test: null, partial_weeks: 0 }
  openApp(shop, '/forecast', {
    '/analyses/forecast': () => json({ ...forecast, ...nothing, reason: 'None is in INR.' }),
    '/uploads': () => json([{ ...upload, status: 'committed' }]),
  })
  expect(await screen.findByRole('heading', { name: 'No sales in INR yet' })).toBeVisible()
})

it('says which weeks a gap leaves out', async () => {
  open({ gap: { start: '2025-03-03', end: '2025-03-30', weeks_before: 12 } })
  const notice = await screen.findByText(/There are no orders from 3 Mar 2025 to 30 Mar 2025/)
  expect(notice).toHaveTextContent('The 12 weeks before are not used')
})

it('lists every test with what was sold', async () => {
  open()
  const tests = await panel('Tests on earlier weeks')
  // The newest test is first.
  const [last, middle, first] = within(tests).getAllByRole('row').slice(1)
  expect(first).toHaveTextContent('1.0% too high')
  expect(middle).toHaveTextContent('10.0% too low')
  expect(middle).toHaveTextContent('₹5,00,000.00')
  expect(last).toHaveTextContent('Nothing sold')
})

it('compares the methods and marks the one that is used', async () => {
  open()
  const methods = await panel('Methods compared')
  const used = within(methods).getByRole('row', { name: /Exponential smoothing/ })
  expect(used).toHaveTextContent('Used here')
  expect(used).toHaveTextContent('3 of 3 tests')
  expect(used).toHaveTextContent('₹5,22,000')
  expect(within(methods).getByRole('columnheader', { name: 'Closer in' })).toBeVisible()
  const simple = within(methods).getByRole('row', { name: /Average of the last 8 weeks/ })
  expect(simple).toHaveTextContent('Best simple rule')
  expect(simple).not.toHaveTextContent('Used here')
  expect(simple).toHaveTextContent('Not available')
})

it('has a table with exact sales and rounded estimates', async () => {
  open()
  const chart = await panel(EXPECTED)
  await userEvent.click(within(chart).getByRole('button', { name: 'Show as table' }))
  const rows = within(chart).getAllByRole('row')
  expect(rows).toHaveLength(1 + 30 + 5)
  expect(rows[1]).toHaveTextContent('3 May 2026') // the newest week is first
  expect(rows[5]).toHaveTextContent('₹1,02,000')
  expect(rows[5]).toHaveTextContent('₹90,100 to ₹1,15,000')
  expect(rows[6]).toHaveTextContent('₹1,00,029.50')
})

/** jsdom has no layout. This gives the chart a width, so that it is drawn. */
function withLayout() {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      private tell: (entries: unknown[]) => void
      constructor(tell: (entries: unknown[]) => void) {
        this.tell = tell
      }
      observe() {
        this.tell([{ contentRect: { width: 800 } }])
      }
      disconnect() {}
    },
  )
}

it('survives a shorter forecast while a week is selected', async () => {
  withLayout()
  let now = forecast
  openApp(shop, '/forecast', { '/analyses/forecast': () => json(now) })
  const chart = await panel(EXPECTED)
  within(chart).getByRole('img').focus()
  await userEvent.keyboard('{End}')
  expect(within(chart).getByRole('status')).toHaveTextContent('27 Apr 2026 to 3 May 2026')
  // A colleague undid an import, and the tab comes back to the front.
  now = { ...forecast, history: forecast.history.slice(0, 26), weeks: forecast.weeks.slice(0, 4) }
  window.dispatchEvent(new Event('visibilitychange'))
  expect(await panel('Revenue expected in the next 4 weeks')).toBeVisible()
  expect(within(chart).queryByRole('status')).toBeNull()
})

it('reads the chart out with the arrow keys', async () => {
  withLayout()
  open()
  const chart = await panel(EXPECTED)
  within(chart).getByRole('img').focus()
  await userEvent.keyboard('{ArrowRight}')
  // The first week that is not known yet.
  const tip = within(chart).getByRole('status')
  expect(tip).toHaveTextContent('About ₹1,02,000')
  expect(tip).toHaveTextContent('Likely ₹90,100 to ₹1,15,000')
  await userEvent.keyboard('{ArrowLeft}')
  expect(tip).toHaveTextContent('₹1,00,029.50')
  expect(tip).toHaveTextContent('23 Mar 2026 to 29 Mar 2026')
  await userEvent.keyboard('{Escape}')
  expect(tip).toBeEmptyDOMElement()
})

it('explains where the forecast comes from', async () => {
  open()
  const lead = await panel(EXPECTED)
  await userEvent.click(within(lead).getByRole('button', { name: /How this was worked out/ }))
  const dialog = await screen.findByRole('dialog')
  expect(dialog).toHaveTextContent('30 full weeks of sales')
})

it('asks for sales when there are none', async () => {
  const nothing = { history: [], weeks: [], total: null, test: null }
  openApp(shop, '/forecast', {
    '/analyses/forecast': () => json({ ...forecast, ...nothing, state: 'no_data', reason: 'x' }),
    '/uploads': () => json([]),
  })
  expect(await screen.findByRole('link', { name: 'Add sales' })).toHaveAttribute(
    'href',
    '/c/shop/data/new?dataset=sales',
  )
})

it('looks a shorter time ahead, and adds up only those weeks', async () => {
  const { router } = open()
  await panel(EXPECTED)
  const ahead = screen.getByRole('group', { name: 'How far ahead' })
  expect(within(ahead).getAllByRole('button').map((button) => button.textContent)).toEqual([
    '1 week',
    '4 weeks',
    'All 5 weeks',
  ])
  await userEvent.click(within(ahead).getByRole('button', { name: '4 weeks' }))
  const lead = await panel('Revenue expected in the next 4 weeks')
  // 1,02,469.13 + 1,03,469.13 + 1,04,469.13 + 1,05,469.13
  expect(lead).toHaveTextContent('₹4,16,000')
  expect(lead).toHaveTextContent('30 Mar 2026 to 26 Apr 2026')
  expect(lead).not.toHaveTextContent('Likely between')
  expect(lead).toHaveTextContent(/no range for 4 weeks together/)
  expect(router.state.location.search).toBe('?weeks=4')
  await userEvent.click(within(lead).getByRole('button', { name: 'Show as table' }))
  expect(within(lead).getAllByRole('row')).toHaveLength(1 + 30 + 4)
})

it('has a tested range for one week', async () => {
  openApp(shop, '/forecast?weeks=1')
  const lead = await panel('Revenue expected in the next 1 week')
  expect(lead).toHaveTextContent('₹1,02,000')
  expect(lead).toHaveTextContent('Likely between ₹90,100 and ₹1,15,000')
})
