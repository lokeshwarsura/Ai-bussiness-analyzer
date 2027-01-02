import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { preferences, useLook, usePreferences } from './preferences'

const KEY = 'analyzer-preferences'

beforeEach(() => {
  localStorage.clear()
  preferences.reload()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  delete document.documentElement.dataset.theme
})

/** A browser whose own setting can change while the page is open. */
function systemIs(light: boolean) {
  let tell = () => {}
  const query = {
    matches: light,
    addEventListener: (_: string, listener: () => void) => (tell = listener),
    removeEventListener: () => {},
  }
  vi.stubGlobal('matchMedia', () => query)
  return (next: boolean) => {
    query.matches = next
    tell()
  }
}

describe('preferences', () => {
  it('starts dark, with the menu as wide as the window allows', () => {
    expect(preferences.get()).toMatchObject({ theme: 'dark', side: null, bell: true })
  })

  it('keeps a choice for the next visit', () => {
    preferences.set({ theme: 'light' })
    preferences.reload()
    expect(preferences.get().theme).toBe('light')
  })

  it('tells everything on screen', () => {
    const { result } = renderHook(usePreferences)
    act(() => preferences.set({ side: 'narrow' }))
    expect(result.current.side).toBe('narrow')
  })

  it('ignores notes it cannot read', () => {
    localStorage.setItem(KEY, '{"theme":"pink","side":7,"hidden":"x","seen":[],"bell":"no"')
    preferences.reload()
    expect(preferences.get().theme).toBe('dark')
    localStorage.setItem(KEY, '{"theme":"pink","side":7,"hidden":"x","seen":[1],"bell":"no"}')
    preferences.reload()
    expect(preferences.get()).toEqual({
      theme: 'dark',
      side: null,
      bell: true,
      hidden: [],
      seen: {},
    })
  })

  it('still works for this visit when the browser keeps no notes', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('blocked', 'SecurityError')
    })
    preferences.set({ theme: 'light' })
    expect(preferences.get().theme).toBe('light')
  })

  it('hears of a choice made in another window', () => {
    const { result } = renderHook(usePreferences)
    act(() => {
      localStorage.setItem(KEY, JSON.stringify({ theme: 'light' }))
      window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
    })
    expect(result.current.theme).toBe('light')
  })
})

describe('the look of the page', () => {
  it('follows the choice', () => {
    renderHook(useLook)
    expect(document.documentElement.dataset.theme).toBe('dark')
    act(() => preferences.set({ theme: 'light' }))
    expect(document.documentElement.dataset.theme).toBe('light')
  })

  it('follows the computer when that was chosen, also when it changes', () => {
    const change = systemIs(true)
    preferences.set({ theme: 'system' })
    renderHook(useLook)
    expect(document.documentElement.dataset.theme).toBe('light')
    act(() => change(false))
    expect(document.documentElement.dataset.theme).toBe('dark')
  })
})
