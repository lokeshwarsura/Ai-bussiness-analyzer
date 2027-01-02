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
  coverage_of: 'revenue',
  provenance: {
    definition: 'Sum of line amounts, after discounts.',
    period: march,
    records_used: 5,
    record_name: 'order lines',
    excluded: [{ reason: 'Rows skipped during import', count: 2 }],
    uploads: [{ id: 'file-1', filename: 'march sales.csv', version: 1, typed: {} }],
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

const ads: Figure = {
  ...revenue,
  coverage_of: 'spend',
  provenance: { ...revenue.provenance, record_name: 'marketing rows', excluded: [] },
}

export const marketing: Schemas['MarketingSummary'] = {
  currency: 'INR',
  data: march,
  period: march,
  sold: null,
  figures: [
    { ...ads, key: 'spend', label: 'Spend', value: '500' },
    { ...ads, key: 'clicks', label: 'Clicks', unit: 'count', currency: null, value: '90' },
    {
      ...ads,
      key: 'attributed_revenue',
      label: 'Attributed revenue',
      value: '375.8',
      coverage: '0.5003',
    },
    {
      ...ads,
      key: 'return_on_ad_spend',
      label: 'Return on ad spend',
      unit: 'multiple',
      currency: null,
      value: '1.502299',
      coverage: '0.5003',
      provenance: { ...ads.provenance, definition: 'Attributed revenue divided by spend.' },
    },
  ],
}

const channel: Schemas['ChannelOut'] = {
  channel: 'Search',
  spend: '300.1',
  share: '0.6002',
  clicks: '80',
  clicks_complete: true,
  attributed_revenue: '300.3',
  revenue_complete: false,
  return_on_ad_spend: '3',
  coverage: '0.333555',
}

export const channels: Schemas['ChannelList'] = {
  reason: null,
  needs_upload: null,
  provenance: ads.provenance,
  currency: 'INR',
  total: 4,
  channels: [
    channel,
    {
      ...channel,
      channel: 'Social',
      spend: '150.05',
      share: '0.3001',
      clicks: null,
      clicks_complete: false,
      attributed_revenue: '0',
      revenue_complete: true,
      return_on_ad_spend: '0',
      coverage: null,
    },
    {
      ...channel,
      channel: 'Print',
      spend: '49.85',
      share: '0.0997',
      clicks: null,
      clicks_complete: false,
      attributed_revenue: null,
      return_on_ad_spend: null,
      coverage: null,
    },
    {
      ...channel,
      channel: 'Email',
      spend: '0',
      share: '0',
      clicks: '10',
      attributed_revenue: '75.5',
      revenue_complete: true,
      return_on_ad_spend: null,
      coverage: null,
    },
  ],
}

const cause = (key: string, label: string, unit: Figure['unit'], value: string): Figure => ({
  ...revenue,
  key,
  label,
  unit,
  value,
  currency: unit === 'money' ? 'INR' : null,
})

const rule = (
  key: Schemas['Rule']['key'],
  looks_for: string,
  more: Partial<Schemas['Rule']> = {},
): Schemas['Rule'] => ({
  key,
  looks_for,
  found: 0,
  reason: 'Nothing matches in this period.',
  needs_upload: null,
  waiting: false,
  can_start: null,
  ...more,
})

export const actions: Schemas['Actions'] = {
  currency: 'INR',
  period: march,
  actions: [
    {
      rule: 'below_cost_discounted',
      title: 'Give smaller discounts on Big mug',
      evidence: [
        cause('gross_profit', 'Gross profit', 'money', '-60'),
        cause('gross_margin', 'Gross margin', 'ratio', '-0.333333'),
        cause('discount_rate', 'Discount', 'ratio', '0.4'),
        cause('discount_rate_all', 'Discount on all sales', 'ratio', '0.208333'),
      ],
      link: { screen: 'sales', product: 'MUG', category: null },
    },
    {
      rule: 'channel_below_spend',
      title: 'Review what you spend on Social',
      evidence: [
        cause('spend', 'Spend', 'money', '2800'),
        cause('attributed_revenue', 'Attributed revenue', 'money', '1680'),
        cause('return_on_ad_spend', 'Return on ad spend', 'multiple', '0.6'),
      ],
      link: { screen: 'marketing', product: null, category: null },
    },
  ],
  rules: [
    rule('below_cost_discounted', 'A category or product sold for less than it cost.', {
      found: 1,
      reason: null,
    }),
    rule('below_cost', 'A product sold for less than it cost, and discounts are not why.'),
    rule('channel_below_spend', 'A marketing channel that brought in less than was spent on it.', {
      found: 1,
      reason: null,
    }),
    rule('overdue', 'Customers who have not bought for longer than their usual gap.'),
    rule('may_cancel', 'Subscribers who are most likely to cancel.', {
      reason: 'Upload your subscriptions to see who may cancel.',
      needs_upload: 'subscriptions',
    }),
    rule('unhappy_reviews', 'A product with more unhappy reviews than the others.'),
    rule('bought_together', 'Two products that are bought together.'),
  ],
}

const report: Schemas['ReportOut'] = {
  id: 'report-1',
  status: 'ready',
  period: march,
  failure: null,
  created_at: '2026-04-01T09:30:00Z',
  finished_at: '2026-04-01T09:30:20Z',
  outdated: false,
}

export const reports: Schemas['ReportOut'][] = [
  report,
  {
    ...report,
    id: 'report-2',
    period: { start: '2026-02-01', end: '2026-02-28' },
    outdated: true,
  },
  {
    ...report,
    id: 'report-3',
    status: 'failed',
    period: null,
    failure: 'Something went wrong on our side. Nothing was changed. Please try again.',
  },
]

/** Who asks sees the newest question first. The API sends the oldest first. */
export const questions: Schemas['QuestionOut'][] = [
  {
    id: 'question-1',
    question: 'Which region sells the most?',
    status: 'answered',
    failure: null,
    created_at: '2026-04-01T09:30:00Z',
    answer: {
      paragraphs: [
        {
          kind: 'text',
          parts: [
            { text: 'North brought in ', figure: null },
            { text: '₹700.00', figure: 0 },
            { text: '.', figure: null },
          ],
        },
        { kind: 'item', parts: [{ text: 'South brought in less.', figure: null }] },
        { kind: 'item', parts: [{ text: 'So did the East.', figure: null }] },
      ],
      figures: [{ text: '₹700.00', label: 'Revenue, North', provenance: revenue.provenance }],
      sources: [{ title: 'Sales by region', screen: 'sales', period: march, only: [] }],
      left_out: 0,
    },
  },
  {
    id: 'question-2',
    question: 'And how much mint tea?',
    status: 'answered',
    failure: null,
    created_at: '2026-04-01T09:31:00Z',
    answer: {
      paragraphs: [{ kind: 'text', parts: [{ text: 'That is not available.', figure: null }] }],
      figures: [],
      sources: [
        {
          title: 'Sales figures',
          screen: 'sales',
          period: march,
          only: [{ kind: 'product', name: 'Mint tea', key: 'TEA-2' }],
        },
        { title: 'Reviews', screen: 'products', period: null, only: [] },
      ],
      left_out: 0,
    },
  },
]
export const assistant: Schemas['Assistant'] = {
  on: true,
  set_up: true,
  provider: 'google',
  free: true,
  agreed_before: false,
  model: 'gemini-3.8-flash',
  backup_models: ['gemini-3.5-flash-lite'],
  questions,
}

export const writings: Schemas['WritingOut'][] = [
  {
    id: 'writing-2',
    task: 'analysis',
    period: march,
    action: null,
    notes: null,
    status: 'answered',
    failure: null,
    created_at: '2026-04-02T09:30:00Z',
    outdated: false,
    answer: {
      paragraphs: [
        { kind: 'heading', parts: [{ text: 'What happened', figure: null }] },
        {
          kind: 'text',
          parts: [
            { text: 'Revenue was ', figure: null },
            { text: '₹4,450.50', figure: 0 },
            { text: '.', figure: null },
          ],
        },
        { kind: 'heading', parts: [{ text: 'What to look at next', figure: null }] },
        { kind: 'item', parts: [{ text: 'The price of mint tea.', figure: null }] },
        { kind: 'item', parts: [{ text: 'The East.', figure: null }] },
      ],
      figures: [{ text: '₹4,450.50', label: 'Revenue', provenance: revenue.provenance }],
      sources: [{ title: 'Sales figures', screen: 'sales', period: march, only: [] }],
      left_out: 0,
    },
  },
  {
    id: 'writing-1',
    task: 'team',
    period: march,
    action: null,
    notes: 'Mention the picnic.',
    status: 'answered',
    failure: null,
    created_at: '2026-04-01T09:30:00Z',
    outdated: false,
    answer: {
      paragraphs: [
        { kind: 'text', parts: [{ text: 'Subject: A good month', figure: null }] },
        { kind: 'text', parts: [{ text: 'Thank you all.', figure: null }] },
      ],
      figures: [],
      sources: [],
      left_out: 0,
    },
  },
]

export const salesFile: Schemas['DatasetOut'] = {
  key: 'sales',
  label: 'Sales',
  description: 'One row for each line of an order.',
  unlocks: ['Overview', 'Sales'],
  fields: [
    { key: 'order_id', label: 'Order ID', required: true, help: '', money: false, one_value: false },
    { key: 'amount', label: 'Line amount', required: false, help: '', money: true, one_value: false },
    { key: 'unit_price', label: 'Unit price', required: false, help: '', money: true, one_value: false },
    { key: 'status', label: 'Order status', required: false, help: '', money: false, one_value: false },
    { key: 'channel', label: 'Channel', required: false, help: '', money: false, one_value: true },
  ],
  one_of: [['amount', 'unit_price']],
  order_fields: null,
  sale_fields: null,
  uses_currency: true,
}

export const customerFile: Schemas['DatasetOut'] = {
  key: 'customers',
  label: 'Customers',
  description: 'One row for each customer.',
  unlocks: ['Customer details'],
  fields: [
    { key: 'customer_id', label: 'Customer ID', required: true, help: '', money: false, one_value: false },
  ],
  one_of: [],
  order_fields: null,
  sale_fields: null,
  uses_currency: false,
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
  heading_row: 1,
  top_rows: [{ row: 1, text: 'Invoice No, Total, Notes' }],
  guesses: [{ dataset: 'sales', missing: [], fits: true }],
  unclear: {},
  started_from: null,
  fixed_values: {},
  columns: ['Invoice No', 'Total', 'Notes'],
  sample: [['INV-1', '1,250.50', 'gift']],
  mapping: { order_id: 'Invoice No', amount: 'Total' },
  date_format: null,
  decimal_mark: null,
  answers: {},
  tax: null,
  questions: [],
  preview: [{ label: 'Revenue', value: '4450.50', unit: 'money', currency: 'INR' }],
  warnings: [],
  already_imported: false,
  now_readable: [],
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

const origin = { reason: null, needs_upload: null, provenance: revenue.provenance }

export const segments: Schemas['Segments'] = {
  ...origin,
  currency: 'INR',
  limits: {
    recent_days: 45,
    quiet_days: 120,
    purchases_low: 1,
    purchases_high: 3,
    revenue_low: '1500',
    revenue_high: '9000',
  },
  segments: [
    { key: 'best', customers: 20, share: '0.2', revenue: '60000', revenue_share: '0.6' },
    { key: 'slipping', customers: 80, share: '0.8', revenue: '40000', revenue_share: '0.4' },
  ],
}

export const lapsed: Schemas['LapsingOut'] = {
  customer_id: 'C1',
  last_purchase: '2026-01-04',
  quiet_days: 86,
  usual_gap: 30,
  basis: 'own',
  why: 'No purchase for 86 days. Their longest gap between purchases was 30 days.',
  purchases: 5,
  revenue: '9100',
}

export const subscribers: Figure = {
  ...revenue,
  key: 'subscribers',
  label: 'Subscribers',
  unit: 'count',
  currency: null,
  value: '349',
  provenance: { ...revenue.provenance, record_name: 'subscriptions' },
}

export const churn: Schemas['Churn'] = {
  known_until: march.end,
  figures: [
    subscribers,
    {
      ...subscribers,
      key: 'churn',
      label: 'Churn in March 2026',
      unit: 'ratio',
      value: '0.05',
      provenance: { ...subscribers.provenance, definition: 'Cancelled divided by subscribers.' },
    },
  ],
  months: [{ month: march.start, subscribers: 340, cancelled: 17, rate: '0.05' }],
}

export const risk: Schemas['ChurnRisk'] = {
  ...origin,
  state: 'ready',
  as_of: march.end,
  horizon_days: 90,
  test: {
    start: '2025-12-31',
    end: march.end,
    subscribers: 349,
    cancelled: 46,
    picked: 35,
    found: 15,
    found_at_random: '4.6',
    better_than_random: true,
  },
  already_ending: 2,
  predicted: 347,
  levels: [
    { level: 'high', at_least: '0.5', subscribers: 12, tested: 20, cancelled: 11 },
    { level: 'medium', at_least: '0.2', subscribers: 60, tested: 80, cancelled: 20 },
    { level: 'low', at_least: '0', subscribers: 275, tested: 249, cancelled: 15 },
  ],
  spread: [180, 95, 30, 18, 12, 6, 4, 2, 0, 0].map((subscribers, index) => ({
    start: (index / 10).toFixed(1),
    end: ((index + 1) / 10).toFixed(1),
    subscribers,
  })),
  total: 1,
  customers: [
    {
      customer_id: 'C1',
      chance: '0.52',
      plan: 'Monthly',
      since: '2026-03-01',
      reasons: ['Subscribed for 30 days, shorter than most.'],
    },
  ],
}

export const customer: Schemas['CustomerDetail'] = {
  customer_id: 'C1',
  currency: 'INR',
  until: march.end,
  signup_date: '2025-06-01',
  region: 'North',
  segment_in_file: 'Trade',
  orders: 6,
  purchases: 5,
  first_purchase: '2025-06-03',
  last_purchase: '2026-01-04',
  revenue: '9100',
  orders_in_other_currencies: 0,
  scores: { recency: 2, frequency: 3, value: 3, segment: 'regular', limits: segments.limits! },
  no_scores_reason: null,
  gap: lapsed,
  lapsing: true,
  subscribed: false,
  subscriptions: [],
  risk: null,
  suggestion: { title: 'Contact them personally', because: [lapsed.why] },
}

export const reviews: Schemas['ReviewThemes'] = {
  ...origin,
  state: 'ready',
  reviews: 100,
  rating_scale: 5,
  rated: 90,
  estimated: 8,
  not_judged: 2,
  unclear_ratings: 0,
  happy: 70,
  mixed: 18,
  unhappy: 10,
  happy_share: '0.714286',
  mixed_share: '0.183673',
  unhappy_share: '0.102041',
  compared: 80,
  agreed: 64,
  unhappy_themes: [
    {
      term: 'arrived chipped',
      reviews: 4,
      share: '0.4',
      quotes: [
        {
          product: 'TEA',
          text: 'It arrived chipped.',
          cut: false,
          rating: '1',
          scale: 5,
          day: '2026-03-02',
        },
      ],
    },
  ],
  happy_themes: [],
  reviewed_products: 1,
  products: [
    {
      product: 'TEA',
      name: 'Assam tea',
      reviews: 100,
      average_rating: '4.21',
      judged: 98,
      unhappy: 10,
      unhappy_share: '0.102',
    },
  ],
  months: [
    { month: '2026-02-01', happy: 30, mixed: 8, unhappy: 2, not_judged: 1 },
    { month: '2026-03-01', happy: 40, mixed: 10, unhappy: 8, not_judged: 1 },
  ],
}

export const singleReviews: Schemas['Reviews'] = {
  state: 'ready',
  total: 2,
  reviews: [
    {
      product: 'TEA',
      name: 'Assam tea',
      text: 'It arrived chipped.',
      cut: false,
      rating: '1',
      scale: 5,
      day: '2026-03-02',
      mood: 'unhappy',
      from_words: false,
    },
    {
      product: 'MUG',
      name: null,
      text: 'Lovely, keeps the tea warm',
      cut: true,
      rating: null,
      scale: null,
      day: null,
      mood: 'happy',
      from_words: true,
    },
  ],
}

/** Weeks from Monday 1 September 2025, `from` weeks later. */
const weeks = (from: number, number: number) =>
  Array.from({ length: number }, (_, index) => {
    const monday = Date.UTC(2025, 8, 1 + 7 * (from + index))
    const day = (at: number) => new Date(at).toISOString().slice(0, 10)
    return { start: day(monday), end: day(monday + 6 * 86_400_000) }
  })

export const forecast: Schemas['Forecast'] = {
  ...origin,
  provenance: { ...revenue.provenance, records_used: 30, record_name: 'full weeks of sales' },
  state: 'ready',
  currency: 'INR',
  history: weeks(0, 30).map((week, index) => ({ ...week, revenue: `${100_000 + index}.5` })),
  weeks: weeks(30, 5).map((week, index) => ({
    ...week,
    expected: `${102_469 + 1000 * index}.13`,
    low: `${90_123 - 1000 * index}`,
    high: `${114_815 + 2000 * index}`,
  })),
  total: { expected: '522345.67', low: '449999.99', high: '594691.34' },
  method: 'smoothing',
  better: true,
  gap: null,
  partial_weeks: 1,
  test: {
    error: '0.082',
    simple: 'average',
    simple_error: '0.121',
    too_low: 1,
    too_high: 2,
    inside: 41,
    weeks: 50,
    rounds: [
      { ...weeks(15, 1)[0]!, expected: '505000', actual: '500000', difference: '0.01' },
      { ...weeks(16, 1)[0]!, expected: '450000', actual: '500000', difference: '-0.1' },
      { ...weeks(17, 1)[0]!, expected: '450000', actual: '0', difference: null },
    ],
    methods: [
      {
        key: 'smoothing',
        name: 'Exponential smoothing',
        how: 'Follows the level and the trend.',
        simple: false,
        expects: '522345.67',
        error: '0.082',
        closer: 3,
      },
      {
        key: 'average',
        name: 'Average of the last 8 weeks',
        how: 'The same amount for every week.',
        simple: true,
        expects: null,
        error: '0.121',
        closer: 0,
      },
    ],
  },
}

const replies = {
  '/me': (company: Company): Schemas['Me'] => ({
    id: 'person',
    email: 'owner@example.test',
    companies: [company],
    invitations: [],
  }),
  '/status': (): Record<string, string> => ({ status: 'ok' }),
  '/upload-limits': (): Schemas['UploadLimits'] => ({ megabytes: 10, rows: 50_000 }),
  '/datasets': (): Schemas['DatasetOut'][] => [salesFile, customerFile],
  '/metrics/summary': (): Schemas['Summary'] => ({
    currency: 'INR',
    data: march,
    period: march,
    figures: [revenue, profit],
  }),
  '/metrics/over-time': (): Schemas['OverTime'] => ({
    currency: 'INR',
    grain: 'month',
    grains: ['week', 'month'],
    buckets: [{ ...march, partial: false, revenue: '4450.5', orders: 4 }],
    whole_orders: 0,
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
        quantity_complete: true,
        share: '1',
        gross_profit: null,
        gross_margin: null,
        fully_costed: false,
        change: null,
      },
    ],
    whole_orders: 0,
    reason: null,
    needs_upload: null,
  }),
  '/metrics/filters': (): Schemas['FilterOptions'] => ({
    category: [],
    region: ['North', null],
    channel: [],
    campaign: [],
    salesperson: [],
    payment_method: [],
    customer_type: [],
  }),
  '/metrics/splits': (): Schemas['Splits'] => ({
    currency: 'INR',
    splits: [
      {
        dimension: 'region',
        groups: [{ key: 'North', revenue: '4450.5', orders: 4, share: '1' }],
        others: null,
        without_products: null,
        total: '4450.5',
      },
    ],
    not_recorded: [],
  }),
  '/metrics/orders': (): Schemas['Orders'] => ({ currency: 'INR', total: 1, orders: [order] }),
  '/metrics/order': (): Schemas['OrderDetail'] => ({
    ...order,
    campaign: null,
    salesperson: [],
    payment_method: [],
    customer_type: [],
    currency: 'INR',
    cancelled_on: null,
    whole: false,
    lines: [
      {
        line_number: null,
        product: 'TEA',
        product_name: 'Assam tea',
        category: null,
        quantity: '2',
        amount: '1250.5',
        status: null,
        counts: true,
        unit_cost: '300',
        total_cost: null,
        cost_from: { id: 'file-2', filename: 'products.csv', version: 1, typed: {} },
        discount: null,
        upload_id: 'file-1',
        filename: 'march sales.csv',
        version: 1,
        row_number: 2,
      },
    ],
  }),
  '/customers/summary': (): Schemas['CustomerSummary'] => ({
    data: march,
    period: march,
    figures: [
      { ...revenue, key: 'customers', label: 'Customers', unit: 'count', currency: null, value: '100' },
    ],
  }),
  '/customers/segments': (): Schemas['Segments'] => segments,
  '/customers/list': (): Schemas['CustomerList'] => ({
    currency: 'INR',
    reason: null,
    needs_upload: null,
    total: 1,
    customers: [
      {
        customer_id: 'C1',
        first_purchase: '2025-06-03',
        last_purchase: '2026-01-04',
        purchases: 5,
        revenue: '9100',
        segment: 'regular',
      },
    ],
  }),
  '/customers/lapsing': (): Schemas['LapsingCustomers'] => ({
    ...origin,
    currency: 'INR',
    total: 1,
    revenue: '9100',
    subscribers_left_out: 3,
    customers: [lapsed],
  }),
  '/customers/cohorts': (): Schemas['Cohorts'] => ({
    ...origin,
    windows: [30, 90],
    months: [{ month: march.start, customers: 40, came_back: ['0.25', null] }],
  }),
  '/customers/churn': (): Schemas['Churn'] => churn,
  '/customers/customer': (): Schemas['CustomerDetail'] => customer,
  '/analyses/churn-risk': (): Schemas['ChurnRisk'] => risk,
  '/analyses/pairs': (): Schemas['Pairs'] => ({
    ...origin,
    total: 1,
    pairs: [
      {
        first: 'MUG',
        first_name: 'Stoneware mug',
        second: 'TEA',
        second_name: 'Assam tea',
        together: 300,
        by_chance: '160.2',
        share_of_first: '0.75',
        share_of_second: '0.748130',
      },
    ],
  }),
  '/analyses/reviews': (): Schemas['ReviewThemes'] => reviews,
  '/analyses/reviews/list': (): Schemas['Reviews'] => singleReviews,
  '/analyses/forecast': (): Schemas['Forecast'] => forecast,
  '/analyses/forecast/start': (): Schemas['Started'] => ({ state: 'waiting' }),
  '/analyses/churn_risk/start': (): Schemas['Started'] => ({ state: 'waiting' }),
  '/analyses/review_themes/start': (): Schemas['Started'] => ({ state: 'waiting' }),
  '/metrics/marketing/summary': (): Schemas['MarketingSummary'] => marketing,
  '/metrics/marketing/channels': (): Schemas['ChannelList'] => channels,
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
  '/actions': (): Schemas['Actions'] => actions,
  '/reports': (): Schemas['ReportList'] => ({ total: reports.length, reports }),
  '/assistant': (): Schemas['Assistant'] => assistant,
  '/assistant/questions': (): Schemas['QuestionOut'] => questions[0]!,
  '/assistant/writings': (): Schemas['WritingOut'][] => writings,
  '/people': (): Schemas['People'] => ({
    members: [
      { user_id: 'person', email: 'owner@example.test', role: 'owner' },
    ],
    invitations: [],
  }),
  '/activity': (): Schemas['Activity'][] => [],
}

export type Path =
  | keyof typeof replies
  | '/invitations'
  | '/reports/report-1/file/pdf'
  | '/analyses/review_themes/start'

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

export type Changed = Partial<Record<Path, (asked: URLSearchParams) => Response | Promise<Response>>>

/** A stand-in for fetch that answers as the API would for one company. */
export function apiFor(company: Company, changed: Changed = {}) {
  return (request: Request) => {
    // A download asks with an address, everything else with a request.
    const address = typeof request === 'string' ? request : request.url
    const { pathname, searchParams } = new URL(address, 'http://localhost')
    const path = pathname
      .replace('/api/v1', '')
      .replace(`/organisations/${company.id}`, '') as Path
    const other = changed[path]
    if (other) return Promise.resolve(other(searchParams))
    if (/^\/(reports|assistant\/writings)\/./.test(path))
      return Promise.resolve(new Response(null, { status: 204 }))
    const reply = replies[path as keyof typeof replies]
    // A path no test knows about must fail loudly, not look like an empty screen.
    if (!reply) throw new Error(`The test has no reply for ${path}`)
    return Promise.resolve(json(reply(company)))
  }
}

export { json }
