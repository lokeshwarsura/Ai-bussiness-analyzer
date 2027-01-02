import { keepPreviousData, queryOptions } from '@tanstack/react-query'
import { api, call } from './api'
import type { Schemas } from './api'
import { key } from './metrics'
import type { PeriodQuery } from './scope'

export type SegmentKey = Schemas['SegmentOut']['key']

export const SEGMENTS: Record<SegmentKey, string> = {
  best: 'Best',
  regular: 'Regular',
  new: 'New',
  occasional: 'Occasional',
  slipping: 'Slipping away',
  quiet: 'Quiet',
}

export const CUSTOMER_SORTS = {
  revenue: 'Revenue',
  recent: 'Latest purchase',
  purchases: 'Purchases',
} as const

export type CustomerSort = keyof typeof CUSTOMER_SORTS

type Page = { limit: number; offset: number }

export const customers = {
  summary: (company: string, query: PeriodQuery) =>
    queryOptions({
      queryKey: key(company, 'customers', 'summary', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/summary', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  segments: (company: string, query: PeriodQuery) =>
    queryOptions({
      queryKey: key(company, 'customers', 'segments', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/segments', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  list: (
    company: string,
    query: PeriodQuery & Page & { segment?: SegmentKey; search?: string; sort: CustomerSort },
  ) =>
    queryOptions({
      queryKey: key(company, 'customers', 'list', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/list', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  lapsing: (company: string, query: PeriodQuery & Page) =>
    queryOptions({
      queryKey: key(company, 'customers', 'lapsing', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/lapsing', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  cohorts: (company: string, query: PeriodQuery) =>
    queryOptions({
      queryKey: key(company, 'customers', 'cohorts', query),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/cohorts', {
            params: { path: { organisation_id: company }, query },
            signal,
          }),
        ),
      placeholderData: keepPreviousData,
    }),

  churn: (company: string) =>
    queryOptions({
      queryKey: key(company, 'customers', 'churn'),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/churn', {
            params: { path: { organisation_id: company } },
            signal,
          }),
        ),
    }),

  one: (company: string, id: string) =>
    queryOptions({
      queryKey: key(company, 'customers', 'one', id),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/customers/customer', {
            params: { path: { organisation_id: company }, query: { customer_id: id } },
            signal,
          }),
        ),
    }),
}
