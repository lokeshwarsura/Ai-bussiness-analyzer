import { keepPreviousData, queryOptions } from '@tanstack/react-query'
import { api, call, download } from './api'
import type { Schemas } from './api'
import { key } from './metrics'

export type Report = Schemas['ReportOut']
export type Format = 'pdf' | 'xlsx'

export const reports = {
  // An import can make a report outdated, so this is asked again with the figures.
  list: (company: string, page: { limit: number; offset: number }) =>
    queryOptions({
      queryKey: key(company, 'reports', page),
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/reports', {
            params: { path: { organisation_id: company }, query: page },
            signal,
          }),
        ),
      staleTime: 0,
      placeholderData: keepPreviousData,
      refetchInterval: ({ state }) =>
        state.data?.reports.some((report) => report.status === 'waiting') ? 2000 : false,
    }),

  make: (company: string, body: Schemas['ReportIn']) =>
    call(
      api.POST('/api/v1/organisations/{organisation_id}/reports', {
        params: { path: { organisation_id: company } },
        body,
      }),
    ),

  remove: (company: string, id: string) =>
    call(
      api.DELETE('/api/v1/organisations/{organisation_id}/reports/{report_id}', {
        params: { path: { organisation_id: company, report_id: id } },
      }),
    ),

  save: (company: { id: string; name: string }, report: Report, format: Format) =>
    download(
      `/api/v1/organisations/${company.id}/reports/${report.id}/file/${format}`,
      fileName(company.name, report, format),
    ),
}

/** Windows and macOS refuse some characters that a company name can have. */
function fileName(company: string, { period }: Report, format: Format) {
  const name = company
    // eslint-disable-next-line no-control-regex
    .replace(/[\\/:*?"<>|\u0000-\u001f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  const dates = period ? `${period.start} to ${period.end}` : 'all data'
  return `${name}, ${dates}.${format}`
}
