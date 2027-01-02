import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import { companyPath, useCompany } from '../../app/company'
import { analyses } from '../../lib/analyses'
import { customers } from '../../lib/customers'
import { metrics } from '../../lib/metrics'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'
import { findInsights } from './find'

const ONE = { limit: 1, offset: 0 }

/** The insights of a company about all its sales of the period. `wide` asks for every
 * figure a rule can use. Without it, only for those the Overview shows anyway. */
export function useInsights(scope: Scope, { wide }: { wide: boolean }) {
  const company = useCompany()
  const { period, params } = scope
  const more = { enabled: wide }
  const attention = useQuery(metrics.attention(company.id, period))
  const summary = useQuery(metrics.summary(company.id, period))
  const splits = useQuery(metrics.splits(company.id, period))
  const segments = useQuery(customers.segments(company.id, period))
  const churn = useQuery(customers.churn(company.id))
  const forecast = useQuery(analyses.forecast(company.id))
  const lapsing = useQuery({ ...customers.lapsing(company.id, { ...period, ...ONE }), ...more })
  const risk = useQuery({ ...analyses.churnRisk(company.id, ONE), ...more })
  const reviews = useQuery({ ...analyses.reviews(company.id), ...more })
  const marketing = useQuery({ ...metrics.marketing(company.id, period), ...more })

  const asked: UseQueryResult<unknown>[] = [attention, summary, splits, segments, churn, forecast]
  if (wide) asked.push(lapsing, risk, reviews, marketing)
  const failed = asked.filter((query) => query.isError)
  return {
    insights: findInsights({
      company,
      go: (path, only) => companyPath(company, path + keepPeriod(params, only)),
      attention: attention.data,
      summary: summary.data,
      splits: splits.data,
      segments: segments.data,
      churn: churn.data,
      forecast: forecast.data,
      lapsing: lapsing.data,
      risk: risk.data,
      reviews: reviews.data,
      marketing: marketing.data,
    }),
    period: summary.data?.period ?? null,
    /** There are no sales at all. */
    empty: summary.data !== undefined && !summary.data.data,
    /** The most urgent one comes first, so none is shown before all are known. */
    waiting: asked.some((query) => query.isLoading),
    old: asked.some((query) => query.isPlaceholderData),
    error: failed[0]?.error ?? null,
    retry: () => failed.forEach((query) => void query.refetch()),
  }
}

export type Insights = ReturnType<typeof useInsights>
