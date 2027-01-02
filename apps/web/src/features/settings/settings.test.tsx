import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { preferences } from '../../lib/preferences'
import { openApp } from '../../test-app'
import { json, revenue, shop } from '../../test-data'
import type { Path } from '../../test-data'

const viewer = { ...shop, role: 'viewer' } as const
const block = (name: string | RegExp) => screen.findByRole('region', { name })
const fact = (panel: HTMLElement, name: string) =>
  within(panel).getByText(name, { selector: 'dt' }).nextElementSibling

afterEach(() => {
  preferences.set({ theme: 'dark', side: null, bell: true })
  localStorage.clear()
  vi.unstubAllGlobals()
})

describe('for everybody', () => {
  it('says who is signed in, what the role allows, and where to change the password', async () => {
    openApp(viewer as typeof shop, '/settings')
    const profile = await block('Profile')
    await waitFor(() => expect(fact(profile, 'Email')).toHaveTextContent('owner@example.test'))
    expect(fact(profile, 'Role')).toHaveTextContent('Viewer. Sees figures, files and reports')
    expect(profile).toHaveTextContent('An owner can change your role')
    expect(within(profile).getByRole('link', { name: 'Change password' })).toHaveAttribute(
      'href',
      '/new-password',
    )
  })

  it('shows the company to people who cannot change it', async () => {
    openApp(viewer as typeof shop, '/settings')
    const company = await block('Company')
    expect(fact(company, 'Name')).toHaveTextContent('Tea House')
    expect(fact(company, 'Currency')).toHaveTextContent('INR, Indian Rupee')
    expect(fact(company, 'Time zone')).toHaveTextContent('Asia/Kolkata')
    expect(fact(company, 'Financial year starts in')).toHaveTextContent('April')
    expect(within(company).queryByRole('textbox')).toBeNull()
    for (const name of ['People', 'AI', 'Data management', 'Activity'])
      expect(screen.queryByRole('region', { name })).toBeNull()
  })

  it('changes the look at once and keeps it', async () => {
    openApp(viewer as typeof shop, '/settings')
    const panel = await block('Appearance')
    expect(within(panel).getByRole('radio', { name: 'Dark' })).toBeChecked()
    await userEvent.click(within(panel).getByRole('radio', { name: 'Light' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(JSON.parse(localStorage.getItem('analyzer-preferences')!)).toMatchObject({
      theme: 'light',
    })
  })

  it('makes the menu narrow', async () => {
    openApp(viewer as typeof shop, '/settings')
    const panel = await block('Appearance')
    expect(within(panel).getByRole('radio', { name: /As the window allows/ })).toBeChecked()
    await userEvent.click(within(panel).getByRole('radio', { name: /Only symbols/ }))
    expect(preferences.get().side).toBe('narrow')
  })

  it('stops counting notices on the bell', async () => {
    openApp(viewer as typeof shop, '/settings')
    const panel = await block('Notifications')
    await userEvent.click(within(panel).getByRole('checkbox', { name: /Count new notices/ }))
    expect(preferences.get().bell).toBe(false)
  })
})

describe('the application', () => {
  it('says that the server works, and how large a file can be', async () => {
    openApp(viewer as typeof shop, '/settings')
    const panel = await block('About this application')
    await waitFor(() => expect(fact(panel, 'Server')).toHaveTextContent('Working'))
    expect(fact(panel, 'Largest file')).toHaveTextContent('10 MB and 50,000 rows')
  })

  it.each([
    ['worker_silent', 'Figures can be read, but imports, reports and texts wait'],
    ['queue_stuck', 'Working, but something has waited for more than 15 minutes'],
  ])('says what does not work when it is %s', async (status, words) => {
    openApp(viewer as typeof shop, '/settings', { '/status': () => json({ status }, 503) })
    const panel = await block('About this application')
    await waitFor(() => expect(fact(panel, 'Server')).toHaveTextContent(words))
  })

  it('offers another try when nothing answers', async () => {
    openApp(viewer as typeof shop, '/settings', { '/status': () => json({}, 500) })
    const panel = await block('About this application')
    expect(await within(panel).findByRole('button', { name: 'Try again' })).toBeVisible()
  })
})

describe('for owners', () => {
  it('has every part, and a list that leads to each', async () => {
    openApp(shop, '/settings')
    const list = await screen.findByRole('navigation', { name: 'Parts of the settings' })
    const names = [
      'Profile',
      'Company',
      'People',
      'Appearance',
      'Notifications',
      'AI',
      'Data management',
      'Activity',
      'About this application',
    ]
    const links = within(list).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual(names)
    for (const link of links) {
      const part = await block(link.textContent)
      expect(link).toHaveAttribute('href', expect.stringMatching(new RegExp(`#${part.id}$`)))
      expect(part.id).not.toBe('')
    }
  })

  it('lets the owner change the company', async () => {
    openApp(shop, '/settings')
    expect(within(await block('Company')).getByLabelText('Company name')).toHaveValue('Tea House')
    expect(await block('Profile')).not.toHaveTextContent('An owner can change your role')
  })

  // Another currency or time zone changes what a figure is, not only how it looks.
  it('shows no figure from before a change of the company', async () => {
    const month = { start: '2026-03-01', end: '2026-03-31' }
    let changed = false
    const { router } = openApp(shop, '', {
      '/metrics/summary': () =>
        changed
          ? new Promise<Response>(() => {})
          : json({ currency: 'INR', data: month, period: month, figures: [revenue] }),
      ['' as Path]: () => {
        changed = true
        return json(shop)
      },
    })
    const old = { name: /^₹4,450.50, see how/ }
    expect(await screen.findByRole('button', old)).toBeVisible()
    await act(() => router.navigate(`/c/${shop.id}/settings`))
    await userEvent.click(
      within(await block('Company')).getByRole('button', { name: 'Save changes' }),
    )
    await waitFor(() => expect(changed).toBe(true))
    await act(() => router.navigate(`/c/${shop.id}`))
    expect(await screen.findByRole('heading', { level: 1, name: 'Overview' })).toBeVisible()
    expect(screen.queryByRole('button', old)).toBeNull()
  })
})
