import { attentionLink } from '../../components/attention'
import type { Company, Figure, Schemas } from '../../lib/api'
import { count, money, percent, plural, points, roughly, times } from '../../lib/format'
import { figure as written } from '../../lib/format'

export const CATEGORIES = {
  risk: 'Risks',
  retention: 'Retention',
  revenue: 'Revenue',
  performance: 'Sales performance',
  behaviour: 'Customer behaviour',
  growth: 'Growth',
  data: 'Your data',
} as const
export type Category = keyof typeof CATEGORIES

export const PRIORITIES = {
  high: { name: 'High', means: 'Money is being lost, or customers are leaving.' },
  medium: { name: 'Medium', means: 'Something got worse, or soon may.' },
  low: { name: 'Low', means: 'Good to know.' },
} as const
export type Priority = keyof typeof PRIORITIES

export type Insight = {
  key: string
  category: Category
  priority: Priority
  title: string
  /** What it means, in a sentence. */
  text: string
  evidence: { label: string; value: string }[]
  /** What to do about it. */
  advice: string
  link: { to: string; text: string } | null
}

/** Answers of the API. One that is not there yet, or never will be, is left out. */
export type Answers = {
  company: Company
  /** The address of a screen of this company, in the chosen dates. */
  go: (path: string, only?: Record<string, string>) => string
  summary?: Schemas['Summary']
  splits?: Schemas['Splits']
  segments?: Schemas['Segments']
  lapsing?: Schemas['LapsingCustomers']
  churn?: Schemas['Churn']
  risk?: Schemas['ChurnRisk']
  forecast?: Schemas['Forecast']
  reviews?: Schemas['ReviewThemes']
  marketing?: Schemas['MarketingSummary']
  attention?: Schemas['AttentionItem'][]
}

/** From what size on something is said. Also written out on the screen. */
export const LIMITS = {
  revenue: 0.05,
  revenueHigh: 0.15,
  margin: 0.02,
  marginHigh: 0.05,
  part: 0.5,
  partMedium: 0.75,
  slipping: 0.1,
  slippingHigh: 0.25,
  churn: 0.01,
  forecast: 0.05,
  unhappy: 0.1,
  unhappyHigh: 0.25,
}

const size = (limit: number) => percent(String(limit), 0)

/** What the rules below look at, and from what size on they speak up. */
export const WATCHES: { what: string; when: string }[] = [
  {
    what: 'Revenue',
    when: `Moved by ${size(LIMITS.revenue)} or more on last year, or on the period before where there is no last year.`,
  },
  { what: 'Gross margin', when: `Moved by ${points(String(LIMITS.margin))} or more.` },
  {
    what: 'One category, region or channel',
    when: `Brings in ${size(LIMITS.part)} of revenue or more.`,
  },
  {
    what: 'Customers who are slipping away',
    when: `Stand behind ${size(LIMITS.slipping)} of revenue or more.`,
  },
  { what: 'Customers away longer than usual', when: 'As soon as there is one.' },
  { what: 'Churn', when: `Moved by ${points(String(LIMITS.churn))} or more on the month before.` },
  {
    what: 'Subscribers who may cancel',
    when: 'One has a high chance, and the prediction was better than picking at random.',
  },
  {
    what: 'Sales in the next weeks',
    when: `Always. Called growing or falling from ${size(LIMITS.forecast)} on.`,
  },
  {
    what: 'Reviews',
    when: `Always. Called unhappy when ${size(LIMITS.unhappy)} or more of them are.`,
  },
  { what: 'Advertising', when: 'Always. Called a loss when it brought in less than it cost.' },
  { what: 'Products sold at a loss, and gaps in your data', when: 'As soon as there is one.' },
]

const BASIS = { previous_period: 'the period before', last_year: 'last year' } as const

/** Last year says more than the period before, because shops have seasons. */
function compared(figure: Figure | undefined) {
  const usable = (figure?.comparisons ?? []).filter((item) => item.value != null && item.change != null)
  const found = usable.find((item) => item.basis === 'last_year') ?? usable[0]
  if (!figure?.value || !found) return null
  const show = (value: string) => written(value, figure.unit, figure.currency)
  return {
    change: Number(found.change),
    size: found.change!.replace('-', ''),
    than: BASIS[found.basis],
    evidence: [
      { label: 'These dates', value: show(figure.value) },
      { label: sentence(BASIS[found.basis]), value: show(found.value!) },
    ],
  }
}

const sentence = (words: string) => words[0]!.toUpperCase() + words.slice(1)

type Found = Insight | false | null | undefined
const figureOf = (figures: Figure[] | undefined, key: string) =>
  figures?.find((figure) => figure.key === key)

function revenue({ summary, go }: Answers): Found {
  const now = compared(figureOf(summary?.figures, 'revenue'))
  if (!now || Math.abs(now.change) < LIMITS.revenue) return null
  const up = now.change > 0
  return {
    key: 'revenue',
    category: up ? 'growth' : 'revenue',
    priority: up ? 'low' : -now.change >= LIMITS.revenueHigh ? 'high' : 'medium',
    title: `Revenue ${up ? 'grew' : 'fell'} ${percent(now.size)} on ${now.than}`,
    text: `You sold ${up ? 'more' : 'less'} than in the same number of days of ${now.than}.`,
    evidence: now.evidence,
    advice: up
      ? 'See which products and regions grew, and keep them in stock.'
      : 'See which products and regions sold less.',
    link: { to: go('/sales'), text: 'See the sales' },
  }
}

function margin({ summary, go }: Answers): Found {
  const now = compared(figureOf(summary?.figures, 'gross_margin'))
  if (!now || Math.abs(now.change) < LIMITS.margin) return null
  const up = now.change > 0
  return {
    key: 'margin',
    category: up ? 'growth' : 'revenue',
    priority: up ? 'low' : -now.change >= LIMITS.marginHigh ? 'high' : 'medium',
    title: `Gross margin ${up ? 'rose' : 'fell'} ${points(now.size)} on ${now.than}`,
    text: `You keep ${up ? 'more' : 'less'} of each sale after the cost of the goods.`,
    evidence: now.evidence,
    advice: up
      ? 'See which products earn the most.'
      : 'Check the prices, discounts and costs of the products with the lowest margin.',
    link: { to: go('/products', { sort: up ? 'profit' : 'lowest_margin' }), text: 'See the products' },
  }
}

const WATCHED = ['category', 'region', 'channel']

function concentration({ splits, go }: Answers): Found {
  const parts = (splits?.splits ?? [])
    .filter((split) => WATCHED.includes(split.dimension) && split.groups.length > 1)
    .flatMap((split) => split.groups.map((group) => ({ ...group, split })))
    .filter((group) => group.key && Number(group.share ?? 0) >= LIMITS.part)
    .sort((a, b) => Number(b.share) - Number(a.share))
  const most = parts[0]
  if (!splits || !most) return null
  return {
    key: 'part',
    category: 'performance',
    priority: Number(most.share) >= LIMITS.partMedium ? 'medium' : 'low',
    title: `${most.key} brings in ${percent(most.share!)} of revenue`,
    text: 'Much of what you earn depends on this one part of your sales.',
    evidence: [
      { label: 'Revenue', value: money(most.revenue, splits.currency) },
      { label: 'Of all revenue', value: money(most.split.total, splits.currency) },
    ],
    advice: 'Look here first when revenue changes, and help a second one grow.',
    link: { to: go('/sales', { [most.split.dimension]: most.key! }), text: 'See these sales' },
  }
}

const segment = ({ segments }: Answers, key: string) =>
  segments?.segments.find((row) => row.key === key && row.customers > 0)

function slipping(answers: Answers): Found {
  const row = segment(answers, 'slipping')
  const share = Number(row?.revenue_share ?? 0)
  if (!row || share < LIMITS.slipping) return null
  return {
    key: 'slipping',
    category: 'retention',
    priority: share >= LIMITS.slippingHigh ? 'high' : 'medium',
    title: `Customers behind ${percent(row.revenue_share!)} of revenue are slipping away`,
    text: 'They bought often or for much money, and have not bought for a long time.',
    evidence: [
      { label: 'Customers', value: count(row.customers) },
      { label: 'Revenue', value: money(row.revenue, answers.segments!.currency) },
    ],
    advice: 'Contact them, the ones with the most revenue first.',
    link: { to: answers.go('/customers', { segment: 'slipping' }), text: 'See these customers' },
  }
}

function best(answers: Answers): Found {
  const row = segment(answers, 'best')
  if (!row?.share || !row.revenue_share) return null
  return {
    key: 'best',
    category: 'behaviour',
    priority: 'low',
    title: `${percent(row.share)} of customers bring in ${percent(row.revenue_share)} of revenue`,
    text: 'These are your best customers: they bought recently, often and for the most money.',
    evidence: [
      { label: 'Customers', value: count(row.customers) },
      { label: 'Revenue', value: money(row.revenue, answers.segments!.currency) },
    ],
    advice: 'Look after them: tell them first about what is new.',
    link: { to: answers.go('/customers', { segment: 'best' }), text: 'See these customers' },
  }
}

function away({ lapsing, go }: Answers): Found {
  if (!lapsing || lapsing.total === 0) return null
  return {
    key: 'away',
    category: 'retention',
    priority: 'medium',
    title: `${plural(lapsing.total, 'customer is', 'customers are')} away longer than usual`,
    text: 'Each of them has not bought for longer than their own usual gap.',
    evidence: [
      { label: 'Brought in so far', value: money(lapsing.revenue ?? '0', lapsing.currency) },
    ],
    advice: 'Contact them. The list says why each one is on it.',
    link: { to: go('/churn'), text: 'See who they are' },
  }
}

function churned({ churn, go }: Answers): Found {
  const figure = figureOf(churn?.figures, 'churn')
  const before = figure?.comparisons?.find((item) => item.value != null && item.change != null)
  if (!figure?.value || !before || Math.abs(Number(before.change)) < LIMITS.churn) return null
  const up = Number(before.change) > 0
  return {
    key: 'churn',
    category: up ? 'retention' : 'growth',
    priority: up ? 'high' : 'low',
    title: `Churn ${up ? 'rose' : 'fell'} to ${percent(figure.value)}`,
    text: `${up ? 'More' : 'Fewer'} of your subscribers cancelled than before.`,
    evidence: [
      { label: figure.label, value: percent(figure.value) },
      { label: sentence(BASIS[before.basis]), value: percent(before.value!) },
    ],
    advice: up
      ? 'See who may cancel next, and talk to them first.'
      : 'See what changed, so that it can stay this way.',
    link: { to: go('/churn'), text: 'See the churn' },
  }
}

function mayCancel({ risk, go }: Answers): Found {
  const high = risk?.levels?.find((level) => level.level === 'high')
  if (!risk?.test?.better_than_random || !high || high.subscribers === 0) return null
  return {
    key: 'may_cancel',
    category: 'risk',
    priority: 'high',
    title: `${plural(high.subscribers, 'subscriber has', 'subscribers have')} a high chance of cancelling`,
    text: `An estimate for the ${plural(risk.horizon_days ?? 90, 'day', 'days')} after the last day of your data. They have not cancelled.`,
    evidence: [
      {
        label: 'In the test, of subscribers with such a chance',
        value: `${count(high.cancelled)} of ${count(high.tested)} cancelled`,
      },
    ],
    advice: 'Ask them what they need before they decide.',
    link: { to: go('/churn', { level: 'high' }), text: 'See who they are' },
  }
}

function ahead({ forecast, go }: Answers): Found {
  const { total, test, history, weeks, currency } = forecast ?? {}
  if (!total || !test || !history || !weeks || !currency || history.length < weeks.length) return null
  // An estimate, set against a rounded amount. It needs no exact sum.
  const sold = history.slice(-weeks.length).reduce((sum, week) => sum + Number(week.revenue), 0)
  if (sold <= 0) return null
  const change = Number(total.expected) / sold - 1
  const way = change >= LIMITS.forecast ? 1 : change <= -LIMITS.forecast ? -1 : 0
  const next = plural(weeks.length, 'week', 'weeks')
  return {
    key: 'forecast',
    category: way > 0 ? 'growth' : 'revenue',
    priority: way < 0 ? 'medium' : 'low',
    title: `Sales may ${['fall', 'stay about the same', 'grow'][way + 1]} in the next ${next}`,
    text: 'A forecast from your own sales. It knows nothing of what you plan.',
    evidence: [
      { label: 'Expected', value: `about ${roughly(total.expected, currency)}` },
      {
        label: 'Likely',
        value: `${roughly(total.low, currency)} to ${roughly(total.high, currency)}`,
      },
      { label: `Sold in the last ${next}`, value: roughly(String(sold), currency) },
      { label: 'Off in tests on single weeks', value: percent(test.error) },
    ],
    advice:
      way < 0
        ? 'Look at the same weeks of last year before you order stock.'
        : 'Plan your stock with the lower end of the range in mind.',
    link: { to: go('/forecast'), text: 'See the forecast' },
  }
}

function reviewed({ reviews, go }: Answers): Found {
  if (!reviews?.unhappy_share || !reviews.happy_share) return null
  const judged = reviews.happy + reviews.mixed + reviews.unhappy
  const share = Number(reviews.unhappy_share)
  const theme = reviews.unhappy_themes[0]
  if (share < LIMITS.unhappy) {
    return {
      key: 'reviews',
      category: 'behaviour',
      priority: 'low',
      title: `${percent(reviews.happy_share)} of reviews are happy`,
      text: 'Most people who wrote a review liked what they bought.',
      evidence: [{ label: 'Happy', value: `${count(reviews.happy)} of ${count(judged)} reviews` }],
      advice: 'Show what they praise where you sell it.',
      link: { to: go('/sentiment'), text: 'See the reviews' },
    }
  }
  return {
    key: 'reviews',
    category: 'behaviour',
    priority: share >= LIMITS.unhappyHigh ? 'high' : 'medium',
    title: `${percent(reviews.unhappy_share)} of reviews are unhappy`,
    text: 'People who were disappointed buy less often, and tell others.',
    evidence: [
      { label: 'Unhappy', value: `${count(reviews.unhappy)} of ${count(judged)} reviews` },
      ...(theme
        ? [{ label: 'Stands out', value: `“${theme.term}” in ${count(theme.reviews)} of them` }]
        : []),
    ],
    advice: 'Read them, starting with the words that stand out.',
    link: { to: go('/sentiment', { mood: 'unhappy' }), text: 'Read the unhappy reviews' },
  }
}

function advertising({ marketing, go }: Answers): Found {
  const back = figureOf(marketing?.figures, 'return_on_ad_spend')
  if (!back?.value) return null
  const loss = Number(back.value) < 1
  const amounts = ['spend', 'attributed_revenue'].flatMap((key) => {
    const figure = figureOf(marketing?.figures, key)
    return figure?.value
      ? [{ label: figure.label, value: written(figure.value, figure.unit, figure.currency) }]
      : []
  })
  return {
    key: 'advertising',
    category: loss ? 'risk' : 'performance',
    priority: loss ? 'high' : 'low',
    title: loss
      ? 'Advertising brought in less than it cost'
      : `Advertising brought in ${times(back.value)} what it cost`,
    text: 'By what your advertising accounts say. Two accounts can count the same order.',
    evidence: [
      ...amounts,
      ...(back.coverage
        ? [{ label: 'Covers', value: `${percent(back.coverage)} of ${back.coverage_of}` }]
        : []),
    ],
    advice: loss
      ? 'Spend less on the channels that bring in the least.'
      : 'Compare the channels before you spend more.',
    link: { to: go('/marketing'), text: 'See the channels' },
  }
}

const SERIOUS = ['costs_do_not_fit', 'mixed_tax']

/** What the Overview and the bell name as well. */
function needsAttention({ attention, company, go }: Answers): Insight[] {
  return (attention ?? []).map((item) => {
    const loss = item.key.startsWith('loss:')
    const link = attentionLink(item, company)
    return {
      key: item.key,
      category: loss ? 'risk' : 'data',
      priority: loss ? 'high' : SERIOUS.includes(item.key) ? 'medium' : 'low',
      title: item.title,
      text: item.detail,
      evidence:
        item.value != null && item.unit
          ? [
              {
                label: loss ? 'Gross profit' : 'Amount',
                value: written(item.value, item.unit, company.currency),
              },
            ]
          : [],
      advice: loss
        ? 'Check its price, its discounts and its cost.'
        : 'Your figures become more complete when you correct this.',
      link: loss ? { to: go('/sales', { product: item.product ?? '' }), text: 'See its sales' } : link,
    }
  })
}

const ORDER: Priority[] = ['high', 'medium', 'low']

/** What stands out in the figures of a company. Fixed rules, each with the figures it is
 * based on: the same figures always give the same insights. */
export function findInsights(answers: Answers): Insight[] {
  const found = [
    ...needsAttention(answers),
    ...[mayCancel, churned, slipping, away, revenue, margin, advertising, reviewed]
      .concat(ahead, concentration, best)
      .map((rule) => rule(answers)),
  ]
  return found
    .filter((item): item is Insight => Boolean(item))
    .sort((a, b) => ORDER.indexOf(a.priority) - ORDER.indexOf(b.priority))
}
