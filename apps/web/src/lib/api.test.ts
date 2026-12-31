import { expect, it } from 'vitest'
import { call, messageFrom } from './api'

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

it('says when the server cannot be reached', async () => {
  await expect(call(Promise.reject(new TypeError('Failed to fetch')))).rejects.toThrow(
    'We could not reach the server.',
  )
})
