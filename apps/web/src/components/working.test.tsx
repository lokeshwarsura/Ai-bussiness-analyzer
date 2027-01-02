import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, it } from 'vitest'
import type { Figure, Schemas } from '../lib/api'
import { profit, revenue } from '../test-data'
import { Change, FigureView, WorkingProvider } from './working'

const show = (figure: Figure, addLink?: (dataset: string) => string) =>
  render(
    <MemoryRouter>
      <WorkingProvider ordersLink={() => '/orders'} uploadLink={(id) => `/files/${id}`} addLink={addLink}>
        <FigureView figure={figure} />
      </WorkingProvider>
    </MemoryRouter>,
  )

const open = () => userEvent.click(screen.getByRole('button', { name: /see how this was/ }))

it('says a missing figure is not available, why, and what to add', () => {
  show(profit, (dataset) => `/add/${dataset}`)
  expect(screen.getByText('Not available')).toBeVisible()
  expect(screen.getByText('None of these sales has a unit cost.')).toBeVisible()
  expect(screen.getByRole('link', { name: 'Add products' })).toHaveAttribute('href', '/add/products')
  expect(document.body).not.toHaveTextContent(/₹|\b0\b/)
})

it('says next to a file whether its amounts include tax', async () => {
  const uploads: Schemas['SourceUpload'][] = [
    { id: 'a', filename: 'shop.csv', version: 1, tax: 'included', typed: {} },
    { id: 'b', filename: 'old.csv', version: 2, tax: 'unknown', typed: {} },
  ]
  show({ ...revenue, provenance: { ...revenue.provenance, uploads } })
  await open()
  const files = screen.getAllByRole('listitem').map((item) => item.textContent)
  expect(files).toContain('shop.csv, import 1, amounts with tax')
  expect(files).toContain('old.csv, import 2')
})

it('says what was typed for a file instead of read from it', async () => {
  const typed = { Channel: 'Shop' }
  const uploads = [{ id: 'a', filename: 'shop.csv', version: 1, typed }]
  show({ ...revenue, provenance: { ...revenue.provenance, uploads } })
  await open()
  expect(screen.getByText('Channel typed by hand for this file: Shop')).toBeVisible()
})

it('does not offer adding files to someone who may not', () => {
  show(profit)
  expect(screen.queryByRole('link')).toBeNull()
})

it('explains a figure completely: meaning, dates, rows, files and time', async () => {
  show(revenue)
  await open()
  const panel = within(screen.getByRole('dialog', { name: 'How this was worked out' }))
  expect(panel.getByText('₹4,450.50')).toBeVisible()
  expect(panel.getByText('4450.5 INR')).toBeVisible()
  expect(panel.getByText('Sum of line amounts, after discounts.')).toBeVisible()
  expect(panel.getByText('1 Mar 2026 to 31 Mar 2026')).toBeVisible()
  expect(panel.getByText('5 order lines')).toBeVisible()
  expect(panel.getByText('Rows skipped during import: 2')).toBeVisible()
  expect(panel.getByRole('link', { name: 'march sales.csv' })).toHaveAttribute(
    'href',
    '/files/file-1',
  )
  expect(panel.getByText(/1 Apr 2026/)).toBeVisible()
  expect(panel.getByRole('link', { name: 'See the orders behind it' })).toBeVisible()
})

it('shows a change with its sign and what it is compared with', () => {
  const period = { start: '2025-03-01', end: '2025-03-31' }
  const compared = { period, value: '5000', change_unit: 'ratio', reason: null } as const
  show({
    ...revenue,
    comparisons: [
      { ...compared, basis: 'previous_period', change: null, value: null, reason: 'No orders.' },
      { ...compared, basis: 'last_year', change: '-0.1099' },
    ],
  })
  expect(screen.getByText('-11.0%')).toBeVisible()
  expect(screen.getByText(/on last year/)).toBeVisible()
  expect(screen.queryByText(/the period before/)).toBeNull()
})

it('shows the earlier value when no percentage can be given', () => {
  const period = { start: '2025-03-01', end: '2025-03-31' }
  const reason = 'There is no percentage of a negative amount.'
  const compared = { period, change: null, change_unit: 'ratio', reason } as const
  show({
    ...revenue,
    comparisons: [
      { ...compared, basis: 'previous_period', value: null },
      { ...compared, basis: 'last_year', value: '-61000' },
    ],
  })
  expect(screen.getByText('Was -₹61,000.00 last year')).toBeVisible()
  expect(screen.queryByText(/No earlier period/)).toBeNull()
})

it('does not judge a change that is neither good nor bad', () => {
  const comparison = {
    basis: 'last_year',
    period: { start: '2025-03-01', end: '2025-03-31' },
    value: '5000',
    change: '-0.1099',
    change_unit: 'ratio',
    reason: null,
  } as const
  show({ ...revenue, key: 'spend', label: 'Spend', comparisons: [comparison] })
  expect(screen.getByText('-11.0%')).toHaveClass('change', { exact: true })
})

it.each(['0.0004', '-0.0004', '0'])('does not judge a change of %s, which is written as 0.0', (change) => {
  render(<Change change={change} unit="points" of="gross_margin" />)
  const shown = screen.getByText('0.0 points')
  expect(shown).toHaveClass('change', { exact: true })
  expect(shown.querySelector('svg')).toBeNull()
})

it('writes the part after the point smaller, and never leaves it out', () => {
  show(revenue)
  const value = screen.getByRole('button', { name: '₹4,450.50, see how this was worked out' })
  expect(value.querySelector('.fraction')).toHaveTextContent(/^\.50$/)
})

it('keeps the one decimal of a percentage in the same size', () => {
  show({ ...revenue, key: 'gross_margin', unit: 'ratio', currency: null, value: '0.475' })
  const value = screen.getByRole('button', { name: '47.5%, see how this was worked out' })
  expect(value.querySelector('.fraction')).toBeNull()
})
