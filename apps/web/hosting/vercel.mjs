// Puts the built pages into the form that Vercel takes, with the same protection as
// on our own web server (nginx.conf.template). Run by `npm run build:vercel`.
// The form: https://vercel.com/docs/build-output-api/v3
import { cp, mkdir, rm, writeFile } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'

/** @param {string} name @param {string | undefined} address */
function origin(name, address) {
  if (!address) throw new Error(`Set ${name}. See docs/deployment.md.`)
  const { protocol, origin } = new URL(address)
  if (protocol !== 'https:') throw new Error(`${name} has to start with https.`)
  return origin
}

/**
 * @typedef {{ src?: string, handle?: string, dest?: string, status?: number,
 *   continue?: boolean, headers?: Record<string, string> }} Route
 * @param {Record<string, string | undefined>} env
 * @returns {{ version: number, routes: Route[] }}
 */
export function vercelOutput(env) {
  const calls = [origin('VITE_API_URL', env.VITE_API_URL), origin('VITE_AUTH_URL', env.VITE_AUTH_URL)]
  if (!env.VITE_AUTH_KEY) throw new Error('Set VITE_AUTH_KEY. See docs/deployment.md.')
  const headers = {
    'Content-Security-Policy':
      `default-src 'self'; connect-src 'self' ${calls.join(' ')}; img-src 'self' data:; ` +
      "font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; " +
      "frame-ancestors 'none'",
    'Referrer-Policy': 'same-origin',
    'X-Content-Type-Options': 'nosniff',
    'Permissions-Policy': 'camera=(), geolocation=(), microphone=(), payment=(), usb=()',
    'Cross-Origin-Opener-Policy': 'same-origin',
    'Strict-Transport-Security': 'max-age=31536000',
  }
  return {
    version: 3,
    routes: [
      { src: '/(.*)', headers, continue: true },
      { src: '/\\..*', status: 404 },
      { src: '/.*/\\..*', status: 404 },
      { handle: 'filesystem' },
      { src: '/assets/.*', status: 404 },
      { src: '/.*', dest: '/index.html' },
      // Built files carry a hash in their name, so they never change.
      { handle: 'hit' },
      {
        src: '/assets/.*',
        headers: { 'Cache-Control': 'public, max-age=31536000, immutable' },
        continue: true,
      },
    ],
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const config = vercelOutput(process.env)
  await rm('.vercel/output', { recursive: true, force: true })
  await mkdir('.vercel/output', { recursive: true })
  await cp('dist', '.vercel/output/static', { recursive: true })
  await writeFile('.vercel/output/config.json', JSON.stringify(config, null, 2))
  console.log('Ready for: npx vercel deploy --prebuilt --prod')
}
