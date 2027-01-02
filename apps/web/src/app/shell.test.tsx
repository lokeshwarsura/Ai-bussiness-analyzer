import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { preferences } from '../lib/preferences'
import { auth } from '../lib/session'
import { openApp } from '../test-app'
import { demo, json, shop } from '../test-data'
import { GROUPS, SCREENS } from './screens'
import { RequireSession } from './session'
import { Shell } from './shell'

beforeEach(() => {
  localStorage.clear()
  preferences.reload()
})

const menu = () => screen.findByRole('navigation', { name: 'Main' })

describe('the menu', () => {
  it('has four groups, in the order of the work', async () => {
    openApp(shop)
    const nav = await menu()
    const groups = within(nav)
      .getAllByRole('list')
      .map((list) => [
        document.getElementById(list.getAttribute('aria-labelledby')!)?.textContent,
        ...within(list)
          .getAllByRole('link')
          .map((link) => link.textContent),
      ])
    expect(groups).toEqual([
      [
        'Workspace',
        'Overview',
        'Sales',
        'Customer Analytics',
        'Products',
        'Marketing',
        'Churn Prediction',
        'Sales Forecasting',
        'Customer Segmentation',
        'Sentiment Analysis',
      ],
      ['Intelligence', 'AI Insights', 'Business Recommendations', 'AI Assistant', 'AI Drafts'],
      ['Management', 'Dataset Management', 'Reports', 'Model Performance'],
      ['Preferences', 'Settings', 'Help & Support'],
    ])
    expect(GROUPS.flatMap((group) => group.screens)).toEqual(SCREENS)
  })

  it.each(SCREENS.map(({ name, path }) => [name, path]))(
    'leads to "%s", and that screen has the same name',
    async (name, path) => {
      openApp(shop, path)
      expect(await screen.findByRole('heading', { level: 1, name })).toBeVisible()
      const link = within(await menu()).getByRole('link', { name })
      expect(link).toHaveAttribute('aria-current', 'page')
      expect(link).toHaveAttribute('href', expect.stringContaining(`/c/shop${path}`))
    },
  )

  it('starts narrow where the window is, until somebody decides', async () => {
    openApp(shop)
    await userEvent.click(await screen.findByRole('button', { name: 'Make the menu wide' }))
    expect(screen.getByRole('button', { name: 'Make the menu narrow' })).toBeVisible()
    expect(preferences.get().side).toBe('open')
  })

  it('can be made narrow, keeps its names, and stays so', async () => {
    preferences.set({ side: 'open' })
    openApp(shop)
    await userEvent.click(await screen.findByRole('button', { name: 'Make the menu narrow' }))
    const wider = screen.getByRole('button', { name: 'Make the menu wide' })
    expect(preferences.get().side).toBe('narrow')
    const link = within(await menu()).getByRole('link', { name: 'Reports' })
    expect(screen.queryByRole('tooltip')).toBeNull()
    await userEvent.hover(link)
    expect(screen.getByRole('tooltip')).toHaveTextContent('Reports')
    await userEvent.unhover(link)
    expect(screen.queryByRole('tooltip')).toBeNull()
    // Somebody with a keyboard sees the name too, and can close it.
    act(() => link.focus())
    expect(screen.getByRole('tooltip')).toHaveTextContent('Reports')
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('tooltip')).toBeNull()
    await userEvent.click(wider)
    expect(preferences.get().side).toBe('open')
  })

  it('opens from the top on a phone, and closes when a screen is chosen', async () => {
    openApp(shop)
    await userEvent.click(await screen.findByRole('button', { name: 'Open the menu' }))
    const drawer = screen.getByRole('dialog', { name: 'Menu' })
    await userEvent.click(within(drawer).getByRole('link', { name: 'Settings' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('marks the screen that was chosen while its file is still on the way', async () => {
    const children = [
      { index: true, element: <p>Here</p> },
      { path: 'sales', lazy: () => new Promise<object>(() => {}) },
    ]
    const company = { path: '/c/:companyId', element: <Shell />, children }
    openApp(shop, '', undefined, [{ element: <RequireSession />, children: [company] }])
    const link = await screen.findByRole('link', { name: 'Sales' })
    expect(screen.getByRole('link', { name: 'Overview' })).toHaveClass('active')
    await userEvent.click(link)
    await waitFor(() => expect(link).toHaveClass('active'))
    expect(screen.getByRole('link', { name: 'Overview' })).not.toHaveClass('active')
    expect(screen.getByText('Here')).toBeVisible()
  })

  it('stays when one screen stops working', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    openApp(shop, '/reports', { '/reports': () => json({ total: 1 }) })
    expect(await screen.findByText('This screen stopped working')).toBeVisible()
    expect(screen.getAllByRole('main')).toHaveLength(1)
    await userEvent.click(screen.getByRole('link', { name: 'Overview' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
  })

  it('says which company is open and leads to the others', async () => {
    openApp(shop)
    const link = await screen.findByRole('link', { name: `${shop.name} Switch company` })
    expect(link).toHaveAttribute('href', '/companies')
  })
})

describe('the bar at the top', () => {
  it('says where you are, and leads back from a page below a screen', async () => {
    openApp(shop, '/customers/customer?id=C1')
    const here = await screen.findByRole('navigation', { name: 'Where you are' })
    const links = within(here).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual(['Tea House', 'Customer Analytics'])
    expect(links[1]).toHaveAttribute('href', '/c/shop/customers')
    expect(within(here).getByText('Customer')).toHaveAttribute('aria-current', 'page')
  })

  it('switches between dark and light', async () => {
    openApp(shop)
    await userEvent.click(await screen.findByRole('button', { name: 'Use the light look' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    await userEvent.click(screen.getByRole('button', { name: 'Use the dark look' }))
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('shows who is signed in, with what they may do, and signs out', async () => {
    const out = vi.spyOn(auth, 'signOut')
    openApp(shop)
    const button = await screen.findByRole('button', { name: 'Your account' })
    expect(button).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    const card = screen.getByRole('region', { name: 'Your account' })
    expect(card).toHaveTextContent('owner@example.test')
    expect(card).toHaveTextContent('Owner of Tea House')
    expect(within(card).getByRole('link', { name: 'Settings' })).toHaveAttribute(
      'href',
      '/c/shop/settings',
    )
    await userEvent.keyboard('{Escape}')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(button).toHaveFocus()
    await userEvent.click(button)
    await userEvent.click(document.body)
    expect(button).toHaveAttribute('aria-expanded', 'false')
    await userEvent.click(button)
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(out).toHaveBeenCalledWith({ scope: 'local' })
  })
})

describe('the bell', () => {
  const two = [
    {
      key: 'loss:MUG',
      title: 'Big mug is sold at a loss',
      detail: 'Gross profit in this period, from 3 orders.',
      value: '-60',
      unit: 'money',
      action: 'open_product',
      product: 'MUG',
      upload: null,
    },
    {
      key: 'missing_cost',
      title: '2 lines have no unit cost',
      detail: 'Profit and margin leave these sales out.',
      value: null,
      unit: null,
      action: 'upload_products',
      product: null,
      upload: null,
    },
  ]
  const attention = { '/metrics/attention': () => json(two) }

  it('counts what is new until it was looked at', async () => {
    openApp(shop, '/reports', attention)
    await userEvent.click(await screen.findByRole('button', { name: 'Notices, 2 new' }))
    const card = screen.getByRole('region', { name: 'Notices' })
    expect(card).toHaveTextContent('Big mug is sold at a loss')
    expect(card).toHaveTextContent('-₹60.00')
    expect(within(card).getByRole('link', { name: 'See its sales' })).toHaveAttribute(
      'href',
      '/c/shop/sales?product=MUG',
    )
    expect(await screen.findByRole('button', { name: 'Notices' })).toBeVisible()
    expect(preferences.get().seen.shop).toEqual(['loss:MUG', 'missing_cost'])
  })

  it('does not count when somebody switched that off', async () => {
    preferences.set({ bell: false })
    openApp(shop, '/reports', attention)
    const bell = await screen.findByRole('button', { name: 'Notices' })
    await userEvent.click(bell)
    expect(await screen.findByText('Big mug is sold at a loss')).toBeVisible()
  })

  it('says so when there is nothing', async () => {
    openApp(shop, '/reports')
    await userEvent.click(await screen.findByRole('button', { name: 'Notices' }))
    expect(await screen.findByText(/Nothing needs your attention/)).toBeVisible()
  })
})

describe('the search', () => {
  const open = async () => {
    await screen.findByRole('heading', { level: 1 })
    await userEvent.keyboard('{Control>}k{/Control}')
    return screen.getByRole('combobox', { name: 'Search' })
  }

  it('finds a screen and opens it with the keyboard', async () => {
    const { router } = openApp(shop, '?period=last_90_days')
    const field = await open()
    expect(field).toHaveFocus()
    await userEvent.type(field, 'foreca')
    const found = await screen.findByRole('option', { name: /Sales Forecasting/ })
    expect(found).toHaveAttribute('aria-selected', 'true')
    expect(field).toHaveAttribute('aria-activedescendant', found.id)
    await userEvent.keyboard('{Enter}')
    expect(router.state.location.pathname).toBe('/c/shop/forecast')
    expect(router.state.location.search).toBe('?period=last_90_days')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('finds customers, products and an order in the company’s own data', async () => {
    const { fetch } = openApp(shop, '/reports')
    const field = await open()
    await userEvent.type(field, 'INV-1')
    const options = async (name: string) =>
      within(await screen.findByRole('group', { name })).findAllByRole('option')
    expect((await options('Customers'))[0]).toHaveTextContent('C1')
    expect((await options('Products'))[0]).toHaveTextContent('Assam tea')
    expect((await options('Order'))[0]).toHaveTextContent('INV-1')
    const asked = fetch.mock.calls.map(([request]) => decodeURIComponent(request.url))
    expect(asked.some((url) => url.includes('/customers/list') && url.includes('search=INV-1'))).toBe(true)
    // Half a word is not asked for.
    expect(asked.some((url) => url.endsWith('search=I'))).toBe(false)
  })

  it('says when nothing fits', async () => {
    openApp(shop, '/reports', {
      '/customers/list': () => json({ currency: 'INR', reason: null, needs_upload: null, total: 0, customers: [] }),
      '/metrics/breakdown/product': () => json({ currency: 'INR', dimension: 'product', total: 0, groups: [], whole_orders: 0, reason: null, needs_upload: null }),
      '/metrics/order': () => json({ detail: 'not found' }, 404),
    })
    const field = await open()
    await userEvent.type(field, 'zzz')
    expect(await screen.findByText('Nothing found for “zzz”.')).toBeVisible()
  })

  it('moves through what was found with the arrow keys', async () => {
    openApp(shop, '/reports')
    const field = await open()
    await userEvent.type(field, 's')
    const all = await within(screen.getByRole('listbox', { name: 'Found' })).findAllByRole('option')
    expect(all[0]).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{ArrowDown}')
    expect(all[1]).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{ArrowUp}{ArrowUp}')
    expect(all.at(-1)).toHaveAttribute('aria-selected', 'true')
  })
})

it('labels the demo company on every screen', async () => {
  openApp(demo)
  expect(await screen.findByText('Demo company.')).toBeVisible()
})

it('offers own dates only once there are dates to start from', async () => {
  openApp(shop, '/sales', { '/metrics/summary': () => new Promise<Response>(() => {}) })
  const period = await screen.findByLabelText('Period')
  expect(within(period).getByRole('option', { name: 'Choose dates' })).toBeDisabled()
  expect(within(period).getByRole('option', { name: 'Last 90 days' })).toBeEnabled()
})
