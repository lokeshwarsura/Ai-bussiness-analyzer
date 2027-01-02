import { queryOptions } from '@tanstack/react-query'
import { api, call } from './api'
import type { Schemas } from './api'

export type Question = Schemas['QuestionOut']
export type Reply = Schemas['Reply']
export type Writing = Schemas['WritingOut']
export type Task = Writing['task']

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

  /** Your own texts, the newest first. Asked again until the last one is written. */
  writings: (company: string) =>
    queryOptions({
      queryKey: ['assistant', company, 'writings'],
      queryFn: ({ signal }) =>
        call(
          api.GET('/api/v1/organisations/{organisation_id}/assistant/writings', {
            ...at(company),
            signal,
          }),
        ),
      staleTime: 0,
      refetchInterval: ({ state }) =>
        state.data?.some((writing) => writing.status === 'waiting') ? 1500 : false,
    }),

  write: (company: string, body: Schemas['WritingIn']) =>
    call(
      api.POST('/api/v1/organisations/{organisation_id}/assistant/writings', {
        ...at(company),
        body,
      }),
    ),

  remove: (company: string, writing: string) =>
    call(
      api.DELETE('/api/v1/organisations/{organisation_id}/assistant/writings/{writing_id}', {
        params: { path: { organisation_id: company, writing_id: writing } },
      }),
    ),
}

/** A text as somebody pastes it into a mail. */
export function plain({ paragraphs }: Reply) {
  return paragraphs
    .map(({ kind, parts }, index) => {
      const text = (kind === 'item' ? '- ' : '') + parts.map((part) => part.text).join('')
      const close = kind === 'item' && paragraphs[index - 1]?.kind === 'item'
      return index === 0 ? text : `${close ? '\n' : '\n\n'}${text}`
    })
    .join('')
}
