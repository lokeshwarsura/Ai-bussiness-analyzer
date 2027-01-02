import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import { vercelOutput } from '../hosting/vercel.mjs'

const output = vercelOutput({
  VITE_API_URL: 'https://server.test',
  VITE_AUTH_URL: 'https://sign-in.test/auth/v1',
  VITE_AUTH_KEY: 'public',
})
const headers = output.routes[0]?.headers ?? {}

it('protects the pages on Vercel as on our own web server', () => {
  const nginx = readFileSync('nginx.conf.template', 'utf8')
  const names = [...nginx.matchAll(/^ {4}add_header (\S+) "([^"]*)" always;$/gm)]
  expect(names.length).toBeGreaterThan(5)
  const calls = /connect-src [^;]*;/
  for (const [, name, value] of names) {
    if (!name || !value || value.startsWith('${')) continue
    expect(headers[name]?.replace(calls, ''), name).toBe(value.replace(calls, ''))
  }
  expect(headers['Strict-Transport-Security']).toMatch(/max-age=\d{8}/)
})

it('lets the page call our server and the sign-in service, and nobody else', () => {
  expect(headers['Content-Security-Policy']).toContain(
    "connect-src 'self' https://server.test https://sign-in.test;",
  )
})

it('has no page for a hidden file or a file of an older version', () => {
  const answer = (path: string) =>
    output.routes.find(
      ({ src, continue: more }) => src && !more && new RegExp(`^${src}$`).test(path),
    )
  expect(answer('/.env')?.status).toBe(404)
  expect(answer('/.git/config')?.status).toBe(404)
  expect(answer('/assets/old-1234.js')?.status).toBe(404)
  expect(answer('/c/some-company/sales')?.dest).toBe('/index.html')
})

it('refuses to build without the addresses', () => {
  expect(() => vercelOutput({ VITE_API_URL: 'https://server.test' })).toThrow('VITE_AUTH_URL')
  expect(() =>
    vercelOutput({ VITE_API_URL: 'http://server.test', VITE_AUTH_URL: 'https://a.test', VITE_AUTH_KEY: 'x' }),
  ).toThrow('https')
})
