import { keepPreviousData, queryOptions } from '@tanstack/react-query'
import { api, call } from './api'
import type { Schemas } from './api'
import type { Dimension, MetricQuery, PeriodQuery } from './scope'

// Everything here starts with 'metrics', so one import can refresh it all.
export const key = (company: string, ...rest: unknown[]) => ['metrics', company, ...rest]

export const PRODUCT_SORTS = {
  revenue: 'Revenue',
  profit: 'Gross profit',
  lowest_margin: 'Lowest margin',
  quantity: 'Quantity',
} as const

export type ProductSort = keyof typeof PRODUCT_SORTS
export type Grain = NonNullable<Schemas['OverTime']['grain']>

export const metrics = {
  summary: (company: string, query: MetricQuery) =>
    queryOptions({
      queryKey: key(company, 'summary', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/summary', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  overTime: (company: string, query: MetricQuery & { grain?: Grain }) =>
    queryOptions({
      queryKey: key(company, 'over-time', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/over-time', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  breakdown: (
    company: string,
    dimension: Dimension,
    query: MetricQuery & { limit: number; offset?: number; search?: string; sort?: ProductSort },
  ) =>
    queryOptions({
      queryKey: key(company, 'breakdown', dimension, query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/breakdown/{dimension}', {
            params: { path: { organisation_id: company, dimension }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  splits: (company: string, query: MetricQuery) =>
    queryOptions({
      queryKey: key(company, 'splits', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/splits', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  filters: (company: string) =>
    queryOptions({
      queryKey: key(company, 'filters'),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/filters', {
            params: { path: { organisation_id: company } },
            signal,
          }),
        ),
    }),

  orders: (
    company: string,
    query: MetricQuery & { sort: 'newest' | 'largest'; limit: number; offset: number },
  ) =>
    queryOptions({
      queryKey: key(company, 'orders', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/orders', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  order: (company: string, orderId: string) =>
    queryOptions({
      queryKey: key(company, 'order', orderId),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/order', {
            params: { path: { organisation_id: company }, query: { order_id: orderId } },
            signal,
          }),
        ),
    }),

  marketing: (company: string, query: PeriodQuery) =>
    queryOptions({
      queryKey: key(company, 'marketing', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/marketing/summary', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  channels: (company: string, query: PeriodQuery & { limit: number; offset: number }) =>
    queryOptions({
      queryKey: key(company, 'channels', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/marketing/channels', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  actions: (company: string, query: PeriodQuery) =>
    queryOptions({
      queryKey: key(company, 'actions', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/actions', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
      // Some rules wait for an analysis that runs after an import. Every rule is
      // worked out again for this, so ask less often than for a single analysis.
      refetchInterval: ({ state }) =>
        state.data?.rules.some((rule) => rule.waiting) ? 3000 : false,
    }),

  attention: (company: string, query: MetricQuery) =>
    queryOptions({
      queryKey: key(company, 'attention', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/metrics/attention', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),
}
