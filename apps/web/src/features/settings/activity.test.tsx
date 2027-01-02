import { screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { openApp } from '../../test-app'
import { json, shop } from '../../test-data'

afterEach(() => vi.unstubAllGlobals())

it('says in words what was done with reports', async () => {
  const event = (id: number, action: string, detail = {}) => ({
    id,
    action,
    detail: { report: 'report-1', ...detail },
    email: 'owner@example.test',
    created_at: '2026-04-01T09:30:00Z',
  })
  openApp({ ...shop, role: 'owner' }, '/settings', {
    '/activity': () =>
      json([
        event(3, 'report_deleted'),
        event(2, 'report_downloaded', { format: 'xlsx' }),
        event(1, 'report_made'),
      ]),
  })
  expect(await screen.findByRole('cell', { name: 'Downloaded a report as Excel' })).toBeVisible()
  expect(screen.getByRole('cell', { name: 'Made a report' })).toBeVisible()
  expect(screen.getByRole('cell', { name: 'Deleted a report' })).toBeVisible()
})

it('says when the assistant was turned on or off', async () => {
  const event = (id: number, action: string) => ({
    id,
    action,
    detail: {},
    email: 'owner@example.test',
    created_at: '2026-04-01T09:30:00Z',
  })
  openApp(shop, '/settings', {
    '/activity': () => json([event(2, 'assistant_off'), event(1, 'assistant_on')]),
  })
  expect(await screen.findByRole('cell', { name: 'Turned the assistant on' })).toBeVisible()
  expect(screen.getByRole('cell', { name: 'Turned the assistant off' })).toBeVisible()
})
