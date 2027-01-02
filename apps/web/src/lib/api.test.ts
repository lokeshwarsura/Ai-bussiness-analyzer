import { afterEach, expect, it, vi } from 'vitest'
import { api, call, messageFrom } from './api'
import { server } from './server'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('shows the message the API wrote', () => {
  expect(messageFrom({ detail: 'There is no such order.' }, 404)).toBe('There is no such order.')
})

it('names the field that is wrong', () => {
  const body = { detail: [{ loc: ['body', 'date_format'], msg: 'Value error, choose one' }] }
  expect(messageFrom(body, 422)).toBe('Check the date format: choose one')
})

it('explains replies that come from the web server and not from the API', () => {
  const page = '<html>nginx</html>'
  expect(messageFrom(page, 413)).toBe('This file is too large.')
  expect(messageFrom(page, 429)).toMatch(/Wait a few seconds/)
  expect(messageFrom(page, 502)).not.toContain('nginx')
})

// The host answers 502 or 503 itself while the server behind it restarts, and the browser
// often hides that answer from the page.
it.each([
  ['no answer', () => Promise.reject(new TypeError('Failed to fetch')), 'lost'],
  ['502 from the host', () => Promise.resolve(new Response('', { status: 502 })), 'lost'],
  ['503 from the host', () => Promise.resolve(new Response('', { status: 503 })), 'lost'],
  ['an answer', () => Promise.resolve(new Response('{}')), 'heard'],
  ['a refusal by the API', () => Promise.resolve(new Response('{}', { status: 403 })), 'heard'],
] as const)('remembers after %s whether the server is there', async (_, answer, then) => {
  vi.stubGlobal('fetch', vi.fn(answer))
  const told = { heard: vi.spyOn(server, 'heard'), lost: vi.spyOn(server, 'lost') }
  await call(api.GET('/api/v1/me')).catch(() => {})
  expect(told[then]).toHaveBeenCalledTimes(1)
  expect(told[then === 'lost' ? 'heard' : 'lost']).not.toHaveBeenCalled()
})

it('says when the server cannot be reached', async () => {
  await expect(call(Promise.reject(new TypeError('Failed to fetch')))).rejects.toThrow(
    'We could not reach the server.',
  )
})
