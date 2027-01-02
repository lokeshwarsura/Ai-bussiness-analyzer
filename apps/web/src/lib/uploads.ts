import { queryOptions } from '@tanstack/react-query'
import { api, call } from './api'
import type { Upload } from './api'

const working = (upload: Upload | undefined) =>
  upload?.status === 'checking' || upload?.status === 'committing'

export const datasets = queryOptions({
  queryKey: ['datasets'],
  queryFn: ({ signal }) => call(api.GET('/api/v1/datasets', { signal })),
  staleTime: Infinity,
})

export const uploadLimits = queryOptions({
  queryKey: ['upload-limits'],
  queryFn: ({ signal }) => call(api.GET('/api/v1/upload-limits', { signal })),
  staleTime: Infinity,
})

/** How long to wait before looking again for the files of a demo company: often for
 * half a minute, then less often for ten more, because a small server is slow. */
export const demoChecks = (looks: number) => (looks < 30 ? 1000 : looks < 150 ? 5000 : false)

// Everything here starts with 'uploads', so one import can refresh it all.
export const uploads = {
  list: (company: string) =>
    queryOptions({
      queryKey: ['uploads', company, 'list'],
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/uploads', {
            params: { path: { organisation_id: company } },
            signal,
          }),
        ),
      refetchInterval: (query) => (query.state.data?.some(working) ? 2000 : false),
    }),

  one: (company: string, id: string) =>
    queryOptions({
      queryKey: ['uploads', company, 'one', id],
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/uploads/{upload_id}', {
            params: { path: { organisation_id: company, upload_id: id } },
            signal,
          }),
        ),
      refetchInterval: (query) => (working(query.state.data) ? 1000 : false),
    }),

  errors: (company: string, id: string) =>
    queryOptions({
      queryKey: ['uploads', company, 'errors', id],
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/uploads/{upload_id}/errors', {
            params: { path: { organisation_id: company, upload_id: id } },
            signal,
          }),
        ),
      // A second check of the same upload can find other problems.
      staleTime: 0,
    }),

  completeness: (company: string) =>
    queryOptions({
      queryKey: ['uploads', company, 'completeness'],
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/completeness', {
            params: { path: { organisation_id: company } },
            signal,
          }),
        ),
    }),
}
