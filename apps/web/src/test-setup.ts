import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

afterEach(cleanup)

// The first test of a file also waits until the file of its screen is read.
configure({ asyncUtilTimeout: 4000 })

// Always signed in. The sign-in service itself is tested by hand and in CI.
vi.mock('./lib/session', () => {
  const session = { access_token: 'token', user: { id: 'person', email: 'owner@example.test' } }
  return {
    signInProblem: () => 'Sign-in failed.',
    auth: {
      getSession: () => Promise.resolve({ data: { session } }),
      signOut: () => Promise.resolve({ error: null }),
      onAuthStateChange: (tell: (event: string, next: typeof session) => void) => {
        tell('INITIAL_SESSION', session)
        return { data: { subscription: { unsubscribe: () => {} } } }
      },
    },
  }
})

// jsdom has no layout, so these parts of the browser are missing in tests.
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
}
Element.prototype.scrollIntoView ??= () => {}
window.scrollTo = () => {}
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.open = true
}
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.open = false
  this.dispatchEvent(new Event('close'))
}
