import type { Schemas } from '../../lib/api'
import type { Category, Priority } from '../insights/find'

type Kind = {
  category: Category
  priority: Priority
  /** The screen that shows more about it. Without one, the screen the API names. */
  opens?: { path: string; only?: Record<string, string> }
}

/** How urgent a suggestion is depends on its rule alone, and is written on the screen. */
export const KINDS: Record<Schemas['Rule']['key'], Kind> = {
  below_cost_discounted: { category: 'revenue', priority: 'high' },
  below_cost: { category: 'revenue', priority: 'high' },
  may_cancel: { category: 'retention', priority: 'high', opens: { path: '/churn' } },
  channel_below_spend: { category: 'performance', priority: 'medium' },
  overdue: { category: 'retention', priority: 'medium', opens: { path: '/churn' } },
  unhappy_reviews: {
    category: 'behaviour',
    priority: 'medium',
    opens: { path: '/sentiment', only: { mood: 'unhappy' } },
  },
  bought_together: { category: 'growth', priority: 'low' },
}
