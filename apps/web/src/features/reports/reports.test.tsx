import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { openApp } from '../../test-app'
import { json, reports, shop } from '../../test-data'

afterEach(() => vi.unstubAllGlobals())

const list = () => screen.findByRole('region', { name: 'Your reports' })
const row = async (name: string) =>
  (await within(await list()).findByText(name)).closest('li') as HTMLElement

function sent(fetch: ReturnType<typeof openApp>['fetch'], method: string) {
  return fetch.mock.calls.map(([request]) => request).filter((item) => item.method === method)
}

it('lists reports with their dates and both files', async () => {
  openApp(shop, '/reports')
  const march = await row('1 Mar 2026 to 31 Mar 2026')
  expect(within(march).getByRole('button', { name: /^PDF/ })).toBeEnabled()
  expect(within(march).getByRole('button', { name: /^Excel/ })).toBeEnabled()
  expect(march).not.toHaveTextContent('Your data has changed since')
})

it('says when the data has changed since', async () => {
  openApp(shop, '/reports')
  expect(await row('1 Feb 2026 to 28 Feb 2026')).toHaveTextContent('Your data has changed since')
})

it('shows why there is no file', async () => {
  openApp(shop, '/reports')
  const failed = await row('All data')
  expect(failed).toHaveTextContent('Something went wrong on our side.')
  expect(within(failed).queryByRole('button', { name: /^PDF/ })).toBeNull()
})

it('makes a report of the chosen dates', async () => {
  const { fetch } = openApp(shop, '/reports?period=custom&from=2026-03-05&to=2026-03-09')
  await userEvent.click(await screen.findByRole('button', { name: 'Make report' }))
  await waitFor(() => expect(sent(fetch, 'POST')).toHaveLength(1))
  expect(await sent(fetch, 'POST')[0]!.json()).toEqual({
    preset: 'custom',
    start: '2026-03-05',
    end: '2026-03-09',
  })
})

it('uses typed dates without another button', async () => {
  const { fetch } = openApp(shop, '/reports')
  await userEvent.selectOptions(await screen.findByLabelText('Period'), 'Choose dates')
  for (const [name, day] of [
    ['From', '2026-03-02'],
    ['To', '2026-03-08'],
  ] as const) {
    await userEvent.clear(screen.getByLabelText(name))
    await userEvent.type(screen.getByLabelText(name), day)
  }
  await userEvent.click(screen.getByRole('button', { name: 'Make report' }))
  await waitFor(() => expect(sent(fetch, 'POST')).toHaveLength(1))
  expect(await sent(fetch, 'POST')[0]!.json()).toEqual({
    preset: 'custom',
    start: '2026-03-02',
    end: '2026-03-08',
  })
})

it('looks again until a report is ready', async () => {
  let asked = 0
  openApp(shop, '/reports', {
    '/reports': () => {
      asked += 1
      return json({
        total: 1,
        reports: [{ ...reports[0]!, status: asked === 1 ? 'waiting' : 'ready' }],
      })
    },
  })
  const report = await row('1 Mar 2026 to 31 Mar 2026')
  expect(report).toHaveTextContent('Being made')
  await waitFor(() => expect(within(report).getByRole('button', { name: /^PDF/ })).toBeVisible(), {
    timeout: 4000,
  })
})

it('asks before it deletes', async () => {
  const { fetch } = openApp(shop, '/reports')
  const march = await row('1 Mar 2026 to 31 Mar 2026')
  await userEvent.click(within(march).getByRole('button', { name: /^Delete/ }))
  const question = await screen.findByRole('dialog', { name: 'Delete this report?' })
  expect(sent(fetch, 'DELETE')).toHaveLength(0)
  await userEvent.click(within(question).getByRole('button', { name: 'Delete report' }))
  await waitFor(() => expect(sent(fetch, 'DELETE')).toHaveLength(1))
  expect(sent(fetch, 'DELETE')[0]!.url).toContain('/reports/report-1')
})

it('lets a viewer read reports, and not make or delete them', async () => {
  openApp({ ...shop, role: 'viewer' }, '/reports')
  const march = await row('1 Mar 2026 to 31 Mar 2026')
  expect(within(march).getByRole('button', { name: /^PDF/ })).toBeVisible()
  expect(screen.queryByRole('button', { name: /^Delete/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Make report' })).toBeNull()
})

it('leads to older reports', async () => {
  const { fetch } = openApp(shop, '/reports', { '/reports': () => json({ total: 45, reports }) })
  const pages = await screen.findByRole('navigation', { name: 'Pages of reports' })
  expect(pages).toHaveTextContent('1 to 20 of 45')
  await userEvent.click(within(pages).getByRole('button', { name: 'Next' }))
  await waitFor(() => expect(fetch.mock.calls.at(-1)![0].url).toContain('limit=20&offset=20'))
})

it('explains an empty list to those who can and cannot make a report', async () => {
  openApp(shop, '/reports', { '/reports': () => json({ total: 0, reports: [] }) })
  expect(await screen.findByText(/No reports yet/)).toBeVisible()
})

it('saves the file under a name that says what it is', async () => {
  const saved: string[] = []
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} }))
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push(this.download)
  })
  const { fetch } = openApp({ ...shop, name: 'Tea / House' }, '/reports', {
    '/reports/report-1/file/pdf': () => new Response('%PDF'),
  })
  await userEvent.click(
    within(await row('1 Mar 2026 to 31 Mar 2026')).getByRole('button', { name: /^PDF/ }),
  )
  await waitFor(() => expect(saved).toEqual(['Tea House, 2026-03-01 to 2026-03-31.pdf']))
  expect(fetch).toHaveBeenCalled()
})

it('shows what a new report will say first, and follows the period', async () => {
  const { fetch } = openApp(shop, '/reports')
  const made = await screen.findByRole('region', { name: 'New report' })
  expect(await within(made).findByText('What it will say first')).toBeVisible()
  expect(within(made).getByRole('heading', { level: 3, name: 'Revenue' })).toBeVisible()
  expect(made).toHaveTextContent('Sales Forecasting')
  await userEvent.selectOptions(within(made).getByLabelText('Period'), 'Last 90 days')
  await waitFor(() =>
    expect(
      fetch.mock.calls.some(([request]) => request.url.includes('/metrics/summary?preset=last_90_days')),
    ).toBe(true),
  )
  // The figures of typed dates are known once the report is made.
  await userEvent.selectOptions(within(made).getByLabelText('Period'), 'Choose dates')
  expect(within(made).queryByText('What it will say first')).toBeNull()
})

it('leads from a report to the screens in the same dates', async () => {
  openApp(shop, '/reports')
  const march = await row('1 Mar 2026 to 31 Mar 2026')
  expect(within(march).getByRole('link', { name: /^See these dates/ })).toHaveAttribute(
    'href',
    '/c/shop?period=custom&from=2026-03-01&to=2026-03-31',
  )
  expect(within(await row('All data')).queryByRole('link')).toBeNull()
})
