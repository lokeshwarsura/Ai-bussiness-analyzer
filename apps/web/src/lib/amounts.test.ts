import { expect, it } from 'vitest'
import amounts from './amounts.json'
import { figure, roughly } from './format'
import type { Unit } from './format'

// The reports are written by the API, whose tests read the same list. So a
// report and a screen write every one of these the same way.
it.each(amounts)('writes $value $currency as $text', ({ kind, value, currency, text }) => {
  const shown =
    kind === 'estimate' ? roughly(value, currency!) : figure(value, kind as Unit, currency)
  expect(shown).toBe(text)
})
