// Values arrive as exact decimal strings and are formatted as strings, so the
// screen never shows a rounding error the database did not have.

type Decimal = Intl.StringNumericLiteral

const cache = new Map<string, Intl.NumberFormat>()

function formatter(locale: string, options: Intl.NumberFormatOptions) {
  const key = JSON.stringify([locale, options])
  let found = cache.get(key)
  if (!found) {
    // What is written as nothing has no minus: 0.0, not -0.0.
    found = new Intl.NumberFormat(locale, { signDisplay: 'negative', ...options })
    cache.set(key, found)
  }
  return found
}

// The screens are in English, so numbers are too: a full stop before decimals
// and commas between groups, whatever language the browser is set to. Only the
// grouping differs: 1,23,456 for rupees and for readers in India.
const localeFor = (currency: string) => (currency === 'INR' ? 'en-IN' : 'en')
const READER = navigator.language.endsWith('-IN') ? 'en-IN' : 'en'

export function money(value: string, currency: string) {
  return formatter(localeFor(currency), { style: 'currency', currency }).format(value as Decimal)
}

/** Short form for chart axes only. */
export function shortMoney(value: number, currency: string) {
  return formatter(localeFor(currency), {
    style: 'currency',
    currency,
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value)
}

/** An estimate, without digits that nobody can know. */
export function roughly(value: string, currency: string) {
  return formatter(localeFor(currency), {
    style: 'currency',
    currency,
    maximumSignificantDigits: 3,
  }).format(value as Decimal)
}

export function count(value: string | number) {
  return formatter(READER, { maximumFractionDigits: 3 }).format(value as Decimal)
}

export function percent(value: string, digits = 1) {
  return formatter(READER, {
    style: 'percent',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value as Decimal)
}

/** Amounts as the API sends them, added up without rounding. */
export function addUp(amounts: string[]) {
  const places = Math.max(0, ...amounts.map((amount) => amount.split('.')[1]?.length ?? 0))
  const whole = amounts.reduce((sum, amount) => {
    const [units, rest = ''] = amount.split('.')
    return sum + BigInt(units + rest.padEnd(places, '0'))
  }, 0n)
  const digits = String(whole < 0n ? -whole : whole).padStart(places + 1, '0')
  const at = digits.length - places
  return `${whole < 0n ? '-' : ''}${digits.slice(0, at)}${places ? `.${digits.slice(at)}` : ''}`
}

/** One count as a part of another, or nothing when there is nothing to divide by. */
export const shareOf = (part: number, whole: number) =>
  whole > 0 ? (part / whole).toFixed(6) : null

export function points(value: string) {
  return `${formatter(READER, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(Number(value) * 100)} points`
}

/** How many times over something came back, such as 3.24×. */
export function times(value: string) {
  return `${formatter(READER, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(
    value as Decimal,
  )}×`
}

export type Unit = 'money' | 'count' | 'ratio' | 'multiple'

export function figure(value: string, unit: Unit, currency: string | null) {
  if (unit === 'money') return money(value, currency ?? 'INR')
  if (unit === 'multiple') return times(value)
  return unit === 'ratio' ? percent(value) : count(value)
}

// Dates such as 2026-03-01 have no time zone. Reading them as UTC and writing
// them as UTC keeps the same day everywhere.
function parseDay(day: string) {
  return new Date(`${day}T00:00:00Z`)
}

export function longDay(day: string) {
  return parseDay(day).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export function shortDay(day: string) {
  return parseDay(day).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  })
}

export function monthYear(day: string) {
  return parseDay(day).toLocaleDateString('en-GB', {
    month: 'short',
    year: '2-digit',
    timeZone: 'UTC',
  })
}

export function longMonth(day: string) {
  return parseDay(day).toLocaleDateString('en-GB', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export function days(start: string, end: string) {
  return Math.round((parseDay(end).getTime() - parseDay(start).getTime()) / 86_400_000) + 1
}

export function range(start: string, end: string) {
  return start === end ? longDay(start) : `${longDay(start)} to ${longDay(end)}`
}

export function moment(at: string) {
  return new Date(at).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

const listing = new Intl.ListFormat('en-GB', { type: 'conjunction' })

/** "Region, Channel and Product". */
export function listed(names: string[]) {
  return listing.format(names)
}

/** A sentence that goes on after other words. Names in it keep their capitals. */
export const goesOn = (sentence: string) => sentence.charAt(0).toLowerCase() + sentence.slice(1)

export function plural(number: number, one: string, many: string) {
  return `${count(number)} ${number === 1 ? one : many}`
}

export function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} bytes`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

// A sale from a file without order numbers has a long code made by the server.
const NO_NUMBER = /^without number ([0-9a-f]{6})[0-9a-f]{10}$/

/** An order as a list shows it. */
export function orderName(id: string) {
  const code = NO_NUMBER.exec(id)?.[1]
  return code ? `No number, ${code}` : id
}

export function orderTitle(id: string) {
  return NO_NUMBER.test(id) ? 'Sale without an order number' : `Order ${id}`
}
