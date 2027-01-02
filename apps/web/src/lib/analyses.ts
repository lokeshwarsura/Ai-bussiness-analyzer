import { keepPreviousData, queryOptions } from '@tanstack/react-query'
import { api, call } from './api'
import type { Schemas } from './api'
import { key } from './metrics'
import type { PeriodQuery } from './scope'

export type AnalysisKind = 'churn_risk' | 'review_themes' | 'forecast'
export const MOODS = {
  happy: 'Happy',
  mixed: 'Mixed',
  unhappy: 'Unhappy',
  not_judged: 'Not judged',
} as const
export type Mood = keyof typeof MOODS

type Page = { limit: number; offset: number }
type Running = { state: Schemas['Started']['state'] }

/** An analysis takes a few seconds after an import. Look again until it is done. */
const untilReady = (data: Running | undefined) => (data?.state === 'waiting' ? 2000 : false)

export const analyses = {
  churnRisk: (company: string, query: Page & { level?: 'all' | Schemas['RiskLevel']['level'] }) =>
    queryOptions({
      queryKey: key(company, 'analyses', 'churn_risk', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/analyses/churn-risk', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
      refetchInterval: ({ state }) => untilReady(state.data),
    }),

  reviews: (company: string) =>
    queryOptions({
      queryKey: key(company, 'analyses', 'review_themes'),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/analyses/reviews', {
            params: { path: { organisation_id: company } },
            signal,
          }),
        ),
      refetchInterval: ({ state }) => untilReady(state.data),
    }),

  singleReviews: (
    company: string,
    query: Page & { mood?: Mood; product?: string; search?: string },
  ) =>
    queryOptions({
      queryKey: key(company, 'analyses', 'single_reviews', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/analyses/reviews/list', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
      refetchInterval: ({ state }) => untilReady(state.data),
    }),

  forecast: (company: string) =>
    queryOptions({
      queryKey: key(company, 'analyses', 'forecast'),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/analyses/forecast', {
            params: { path: { organisation_id: company } },
            signal,
          }),
        ),
      refetchInterval: ({ state }) => untilReady(state.data),
    }),

  pairs: (company: string, query: PeriodQuery & { limit: number; offset: number }) =>
    queryOptions({
      queryKey: key(company, 'analyses', 'pairs', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/analyses/pairs', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  start: (company: string, kind: AnalysisKind) =>
    call(
      api.POST('/api/v1/organisations/{organisation_id}/analyses/{kind}/start', {
        params: { path: { organisation_id: company, kind } },
      }),
    ),
}
