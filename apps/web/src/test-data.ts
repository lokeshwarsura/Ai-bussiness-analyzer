// Replies the tests give in place of the API. Typed by the API's own
// description, so a change there breaks the build here.
import type { Company, Figure, Schemas, UploadDetail } from './lib/api'

export const shop: Company = {
  id: 'shop',
  name: 'Tea House',
  currency: 'INR',
  timezone: 'Asia/Kolkata',
  financial_year_start_month: 4,
  is_demo: false,
  role: 'owner',
}
export const demo: Company = { ...shop, id: 'demo', name: 'Harbour & Pine (demo)', is_demo: true }

const march = { start: '2026-03-01', end: '2026-03-31' }

export const revenue: Figure = {
  key: 'revenue',
  label: 'Revenue',
  unit: 'money',
  currency: 'INR',
  value: '4450.5',
  reason: null,
  needs_upload: null,
  coverage: null,
  provenance: {
    definition: 'Sum of line amounts, after discounts.',
    period: march,
    records_used: 5,
    record_name: 'order lines',
    excluded: [{ reason: 'Rows skipped during import', count: 2 }],
    uploads: [{ id: 'file-1', filename: 'march sales.csv', version: 1 }],
    calculated_at: '2026-04-01T09:30:00Z',
  },
  comparisons: [],
}

export const profit: Figure = {
  ...revenue,
  key: 'gross_profit',
  label: 'Gross profit',
  value: null,
  reason: 'None of these sales has a unit cost.',
  needs_upload: 'products',
}

export const salesFile: Schemas['DatasetOut'] = {
  key: 'sales',
  label: 'Sales',
  description: 'One row for each line of an order.',
  unlocks: ['Overview', 'Sales'],
  fields: [
    { key: 'order_id', label: 'Order ID', required: true, help: '' },
    { key: 'amount', label: 'Line amount', required: true, help: '' },
  ],
  one_of: [],
  uses_currency: true,
}

export const upload: UploadDetail = {
  id: 'file-1',
  dataset: 'sales',
  filename: 'march sales.csv',
  file_size: 393,
  status: 'ready',
  version: null,
  currency: 'INR',
  row_count: 7,
  valid_count: 5,
  rejected_count: 2,
  failure: null,
  created_at: '2026-04-01T09:00:00Z',
  committed_at: null,
  undone_at: null,
  sheets: [],
  sheet: null,
  columns: ['Invoice No', 'Total', 'Notes'],
  sample: [['INV-1', '1,250.50', 'gift']],
  mapping: { order_id: 'Invoice No', amount: 'Total' },
  date_format: null,
  decimal_mark: null,
  questions: [],
  preview: [{ label: 'Revenue', value: '4450.50', unit: 'money' }],
  already_imported: false,
}

const order: Schemas['OrderOut'] = {
  order_id: 'INV-1',
  order_date: '2026-03-04',
  customer_id: 'C1',
  region: 'North',
  channel: null,
  lines: 1,
  revenue: '1250.5',
}

const replies = {
  '/me': (company: Company): Schemas['Me'] => ({
    id: 'person',
    email: 'owner@example.test',
    companies: [company],
    invitations: [],
  }),
  '/datasets': (): Schemas['DatasetOut'][] => [salesFile],
  '/metrics/summary': (): Schemas['Summary'] => ({
    currency: 'INR',
    data: march,
    period: march,
    figures: [revenue, profit],
  }),
  '/metrics/over-time': (): Schemas['OverTime'] => ({
    currency: 'INR',
    grain: 'month',
    buckets: [{ ...march, partial: false, revenue: '4450.5', orders: 4 }],
  }),
  '/metrics/breakdown/product': (): Schemas['Breakdown'] => ({
    currency: 'INR',
    dimension: 'product',
    total: 1,
    groups: [
      {
        key: 'TEA',
        name: 'Assam tea',
        revenue: '4450.5',
        orders: 4,
        quantity: '7',
        share: '1',
        gross_profit: null,
        gross_margin: null,
        fully_costed: false,
      },
    ],
    reason: null,
    needs_upload: null,
  }),
  '/metrics/filters': (): Schemas['FilterOptions'] => ({
    category: [],
    region: ['North', null],
    channel: [],
    campaign: [],
  }),
  '/metrics/orders': (): Schemas['Orders'] => ({ currency: 'INR', total: 1, orders: [order] }),
  '/metrics/order': (): Schemas['OrderDetail'] => ({
    ...order,
    campaign: null,
    currency: 'INR',
    lines: [
      {
        line_number: null,
        product: 'TEA',
        product_name: 'Assam tea',
        quantity: '2',
        amount: '1250.5',
        unit_cost: '300',
        cost_from: { id: 'file-2', filename: 'products.csv', version: 1 },
        discount: null,
        upload_id: 'file-1',
        filename: 'march sales.csv',
        version: 1,
        row_number: 2,
      },
    ],
  }),
  '/metrics/attention': (): Schemas['AttentionItem'][] => [],
  '/completeness': (): Schemas['DatasetCompleteness'][] => [
    {
      key: 'sales',
      label: 'Sales',
      unlocks: ['Overview'],
      records: 5,
      first_date: march.start,
      last_date: march.end,
      fields: [{ label: 'Region', filled: 3, total: 4 }],
    },
  ],
  '/uploads': (): Schemas['UploadOut'][] => [upload],
  '/uploads/file-1': (): UploadDetail => upload,
  '/uploads/file-1/errors': (): Schemas['RowErrors'] => ({
    total_rows: 1,
    stored: 1,
    items: [{ row_number: 5, column_name: 'Total', value: 'abc', reason: 'This is not a number' }],
  }),
  '/people': (): Schemas['People'] => ({
    members: [
      { user_id: 'person', email: 'owner@example.test', role: 'owner' },
    ],
    invitations: [],
  }),
  '/activity': (): Schemas['Activity'][] => [],
}

export type Path = keyof typeof replies

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

/** A stand-in for fetch that answers as the API would for one company. */
export function apiFor(company: Company, changed: Partial<Record<Path, () => Response | Promise<Response>>> = {}) {
  return (request: Request) => {
    const path = new URL(request.url).pathname
      .replace('/api/v1', '')
      .replace(`/organisations/${company.id}`, '') as Path
    const other = changed[path]
    if (other) return Promise.resolve(other())
    const reply = replies[path]
    // A path no test knows about must fail loudly, not look like an empty screen.
    if (!reply) throw new Error(`The test has no reply for ${request.method} ${path}`)
    return Promise.resolve(json(reply(company)))
  }
}

export { json }
