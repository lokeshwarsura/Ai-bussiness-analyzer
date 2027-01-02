import { useSyncExternalStore } from 'react'

/**
 * Where the API is. With `VITE_API_URL` it has an address of its own, on a host
 * that lets it sleep when nobody uses it. Without, it is behind this page's address.
 */
const elsewhere = import.meta.env.VITE_API_URL?.replace(/\/$/, '') || undefined
export const SERVER = elsewhere ?? window.location.origin

const MAY_SLEEP_AFTER = 10 * 60_000
const ASK_EVERY = 2_500
const GIVE_UP_AFTER = 150_000

export class ServerAsleep extends Error {
  constructor() {
    super('The server did not start. Try again in a minute.')
  }
}

type Ask = (url: string, options: RequestInit) => Promise<Response>

/** Exported for the tests. The app uses the one below. */
export function createServer(address: string | undefined, ask: Ask) {
  let lastHeard = -Infinity
  let asking: Promise<void> | undefined
  let waking = false
  const listeners = new Set<() => void>()

  function show(next: boolean) {
    if (waking === next) return
    waking = next
    listeners.forEach((listener) => listener())
  }

  async function answers() {
    try {
      const signal = AbortSignal.timeout(30_000)
      const answer = await ask(`${address}/api/v1/health`, { signal })
      await answer.text() // or the browser keeps the request open until its time is over
      return answer.ok
    } catch {
      return false // a sleeping server also answers in a way that the page may not see
    }
  }

  async function wake() {
    const started = Date.now()
    const slow = setTimeout(() => show(true), ASK_EVERY)
    try {
      while (!(await answers())) {
        if (Date.now() - started > GIVE_UP_AFTER) throw new ServerAsleep()
        await new Promise((done) => setTimeout(done, ASK_EVERY))
      }
      lastHeard = Date.now()
    } finally {
      clearTimeout(slow)
      show(false)
      asking = undefined
    }
  }

  return {
    /** Resolves once the server answers. Called before every request. */
    async ready() {
      if (address && Date.now() - lastHeard > MAY_SLEEP_AFTER) await (asking ??= wake())
    },
    heard() {
      lastHeard = Date.now()
    },
    /** A request got no answer, so the next one first asks whether the server is there. */
    lost() {
      if (navigator.onLine) lastHeard = -Infinity
    },
    waking: () => waking,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => void listeners.delete(listener)
    },
  }
}

export const server = createServer(elsewhere, (url, options) => fetch(url, options))

export const useWaking = () => useSyncExternalStore(server.subscribe, server.waking)
