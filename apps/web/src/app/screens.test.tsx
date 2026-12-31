import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { apiFor, demo, json, shop } from '../test-data'
import type { Path } from '../test-data'
import { openApp } from '../test-app'
import { routes } from './router'

type Route = { path?: string; children?: Route[] }

function find(list: Route[], path: string): Route | undefined {
  for (const route of list) {
    const found = route.path === path ? route : find(route.children ?? [], path)
    if (found) return found
  }
}

// Read from the router, so a screen added later is checked without being listed.
const DETAILS: Record<string, string> = {
  'sales/order': 'sales/order?id=INV-1',
  'customers/customer': 'customers/customer?id=C1',
  'data/new': 'data/new?dataset=sales',
  'data/uploads/:uploadId': 'data/uploads/file-1',
}
const leaves = (route: Route): Route[] => route.children?.flatMap(leaves) ?? [route]
const screens = leaves(find(routes, '/c/:companyId')!).map(({ path = '' }) =>
  path ? `/${DETAILS[path] ?? path}` : '',
)

const everything = (reply: () => Response) =>
  new Proxy({} as Partial<Record<Path, () => Response>>, {
    get: (_, path) => (path === '/me' ? undefined : reply),
  })

it('finds the screens', () => {
  expect(screens.length).toBeGreaterThanOrEqual(10)
})

describe.each(screens)('screen "%s"', (path) => {
  it('is labelled as invented in the demo company', async () => {
    openApp(demo, path)
    expect(await screen.findByText('Demo company.')).toBeVisible()
    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
  })

  it('has no demo label in a real company', async () => {
    openApp(shop, path)
    await screen.findByRole('heading', { level: 1 })
    expect(screen.queryByText('Demo company.')).toBeNull()
  })

  it('says what went wrong and offers another try', async () => {
    openApp(shop, path, everything(() => json({}, 500)))
    const [problem] = await screen.findAllByRole('alert')
    expect(problem).toHaveTextContent('Something went wrong on our side')
    expect(screen.getAllByRole('button', { name: 'Try again' })[0]).toBeVisible()
  })
})

it('does not open a company the person is not a member of', async () => {
  const { router } = openApp(shop)
  await screen.findByRole('heading', { level: 1 })
  await router.navigate('/c/another')
  expect(await screen.findByText('You cannot open this company')).toBeVisible()
})

it('has a test reply for every path a screen asks for', () => {
  expect(() => apiFor(shop)(new Request('http://localhost/api/v1/unknown'))).toThrow('no reply')
})
