// Runs before anything is drawn, so that the light look never starts as a dark page.
// What the choices are, and where they are kept, is decided in src/lib/preferences.ts.
try {
  const { theme } = JSON.parse(localStorage.getItem('analyzer-preferences') || '{}')
  const device = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  document.documentElement.dataset.theme =
    theme === 'system' ? device : theme === 'light' ? 'light' : 'dark'
} catch {
  // Without notes the page starts dark.
}
