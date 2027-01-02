import { useEffect, useSyncExternalStore } from 'react'

export const THEMES = { dark: 'Dark', light: 'Light', system: 'Same as this device' } as const
export type Theme = keyof typeof THEMES

export type Preferences = {
  theme: Theme
  /** How wide the menu is. Without a choice the width of the window decides. */
  side: 'open' | 'narrow' | null
  /** Whether new notices are counted on the bell. */
  bell: boolean
  /** Columns of the customer table that are not wanted. */
  hidden: string[]
  /** The notices somebody has seen, for each company. */
  seen: Record<string, string[]>
}

const KEY = 'analyzer-preferences'
const START: Preferences = { theme: 'dark', side: null, bell: true, hidden: [], seen: {} }

const texts = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === 'string')

/** Notes from an older version, or changed by hand, may hold anything. */
function read(): Preferences {
  try {
    const kept = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Record<string, unknown>
    const { theme, side, bell, hidden, seen } = kept
    const groups = seen !== null && typeof seen === 'object' && !Array.isArray(seen) ? seen : {}
    return {
      theme: typeof theme === 'string' && theme in THEMES ? (theme as Theme) : START.theme,
      side: side === 'open' || side === 'narrow' ? side : START.side,
      bell: typeof bell === 'boolean' ? bell : START.bell,
      hidden: texts(hidden) ? hidden : START.hidden,
      seen: Object.fromEntries(
        Object.entries(groups).filter((entry): entry is [string, string[]] => texts(entry[1])),
      ),
    }
  } catch {
    return START
  }
}

let current = read()
const listeners = new Set<() => void>()
const tell = () => listeners.forEach((listener) => listener())

/** Choices of one person in one browser. They never leave it. */
export const preferences = {
  get: () => current,

  set(changes: Partial<Preferences>) {
    current = { ...current, ...changes }
    try {
      localStorage.setItem(KEY, JSON.stringify(current))
    } catch {
      // The browser keeps no notes for us. The choice holds until the page is closed.
    }
    tell()
  },

  reload() {
    current = read()
    tell()
  },
}

function subscribe(listener: () => void) {
  const elsewhere = (event: StorageEvent) => {
    if (event.key === KEY) preferences.reload()
  }
  listeners.add(listener)
  window.addEventListener('storage', elsewhere)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', elsewhere)
  }
}

export const usePreferences = () => useSyncExternalStore(subscribe, preferences.get)

/** Whether a media query holds. Where the browser cannot say, it does not. */
export function useMedia(query: string) {
  return useSyncExternalStore(
    (listener) => {
      const list = window.matchMedia?.(query)
      list?.addEventListener('change', listener)
      return () => list?.removeEventListener('change', listener)
    },
    () => window.matchMedia?.(query).matches ?? false,
  )
}

/** Dark or light, as chosen or as the device says. Returns what is shown. */
export function useLook(): 'dark' | 'light' {
  const { theme } = usePreferences()
  const device = useMedia('(prefers-color-scheme: light)') ? 'light' : 'dark'
  const shown = theme === 'system' ? device : theme
  useEffect(() => {
    document.documentElement.dataset.theme = shown
  }, [shown])
  return shown
}
