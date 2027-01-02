import { queryOptions } from '@tanstack/react-query'
import { api, call } from './api'
import type { Schemas } from './api'

export type Question = Schemas['QuestionOut']
export type Reply = Schemas['Reply']

const at = (company: string) => ({ params: { path: { organisation_id: company } } })

export const assistant = {
  /** The state, and your own questions. Asked again until the last one is answered. */
  state: (company: string) =>
    queryOptions({
      queryKey: ['assistant', company],
      queryFn: ({ signal }) =>
        call(api.GET('/api/v1/organisations/{organisation_id}/assistant', { ...at(company), signal })),
      staleTime: 0,
      refetchInterval: ({ state }) =>
        state.data?.questions.some((question) => question.status === 'waiting') ? 1000 : false,
    }),

  turn: (company: string, on: boolean) =>
    call(
      api.PUT('/api/v1/organisations/{organisation_id}/assistant', { ...at(company), body: { on } }),
    ),

  ask: (company: string, question: string) =>
    call(
      api.POST('/api/v1/organisations/{organisation_id}/assistant/questions', {
        ...at(company),
        body: { question },
      }),
    ),

  removeAll: (company: string) =>
    call(api.DELETE('/api/v1/organisations/{organisation_id}/assistant/questions', at(company))),
}
