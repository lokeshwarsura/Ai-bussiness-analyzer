import { describe, expect, it } from 'vitest'
import { addUp, count, days, figure, longDay, money, percent, range, roughly } from './format'
import { keepPeriod, readScope } from './scope'
import { ticks } from './ticks'

const plain = (text: string) => text.replaceAll('\u00a0', ' ')

describe('format', () => {
  it('keeps digits a float would lose', () => {
    expect(money('90071992547409931.25', 'USD')).toContain('90,071,992,547,409,931.25')
  })

  it('groups rupees the Indian way', () => {
    expect(plain(money('1234567.5', 'INR'))).toBe('₹12,34,567.50')
  })

  it('writes the same number for every reader outside India', () => {
    expect(plain(money('1234.5', 'EUR'))).toBe('€1,234.50')
    expect(count('12345.678')).toBe('12,345.678')
  })

  it('formats by unit', () => {
    expect(figure('0.600034', 'ratio', null)).toBe('60.0%')
    expect(count('0.5')).toBe('0.5')
    expect(percent('-0.156106')).toBe('-15.6%')
  })

  it('writes a return as a multiple', () => {
    expect(figure('3.2387', 'multiple', null)).toBe('3.24×')
    expect(figure('-0.25', 'multiple', null)).toBe('-0.25×')
    expect(figure('1200', 'multiple', null)).toBe('1,200.00×')
  })

  it('never shifts a day because of the time zone', () => {
    expect(longDay('2026-03-01')).toBe('1 Mar 2026')
    expect(days('2026-03-01', '2026-03-31')).toBe(31)
    expect(range('2026-03-01', '2026-03-01')).toBe('1 Mar 2026')
  })
})

describe('roughly', () => {
  it('keeps three figures of an estimate, whatever its size', () => {
    expect(roughly('4201234.56', 'INR')).toBe('₹42,00,000')
    expect(roughly('812.345', 'USD')).toBe('$812')
    expect(roughly('-1234.5', 'USD')).toBe('-$1,230')
    expect(roughly('0', 'INR')).toBe('₹0')
  })
})

describe('ticks', () => {
  it('covers the data and includes zero', () => {
    expect(ticks(0, 97)).toEqual([0, 25, 50, 75, 100])
    expect(ticks(-30, 60)).toEqual([-50, -25, 0, 25, 50, 75])
    expect(ticks(0, 0)).toEqual([0, 1])
  })
})

describe('scope', () => {
  it('uses custom dates only when both are there', () => {
    const half = readScope(new URLSearchParams('period=custom&from=2026-01-01'))
    expect(half.query).toEqual({ preset: 'last_12_months' })
    const full = readScope(new URLSearchParams('period=custom&from=2026-01-01&to=2026-01-31'))
    expect(full.query).toEqual({ preset: 'custom', start: '2026-01-01', end: '2026-01-31' })
  })

  it('carries the period to another screen without the filters', () => {
    const here = new URLSearchParams('period=all&region=North&page=3')
    expect(keepPeriod(here)).toBe('?period=all')
    expect(keepPeriod(here, { product: 'A&B' })).toBe('?period=all&product=A%26B')
    expect(keepPeriod(new URLSearchParams('region=North'))).toBe('')
  })

  it('keeps "not recorded" apart from "no filter"', () => {
    expect(readScope(new URLSearchParams('region=')).filters).toEqual({ region: '' })
    expect(readScope(new URLSearchParams('')).filters).toEqual({})
  })

  it('ignores a period that does not exist', () => {
    const scope = readScope(new URLSearchParams('period=nonsense'))
    expect(scope.period).toEqual({ preset: 'last_12_months' })
  })
})

it('adds amounts up without rounding', () => {
  expect(addUp(['0.1', '0.2'])).toBe('0.3')
  expect(addUp(['102469.13', '103469.13', '1'])).toBe('205939.26')
  expect(addUp(['-5.05', '5'])).toBe('-0.05')
  expect(addUp(['7', '-7'])).toBe('0')
  expect(addUp([])).toBe('0')
})
