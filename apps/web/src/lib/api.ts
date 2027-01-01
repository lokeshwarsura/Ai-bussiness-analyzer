import createClient from 'openapi-fetch'
import type { components, paths } from './api-types'
import { SERVER, server, ServerAsleep } from './server'
import { auth } from './session'

export type Schemas = components['schemas']
export type Company = Schemas['Company']
export type Role = Schemas['Role']
export type Figure = Schemas['Figure']
export type Upload = Schemas['UploadOut']
export type UploadDetail = Schemas['UploadDetail']
export type Dataset = Schemas['DatasetOut']

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

export const api = createClient<paths>({
  baseUrl: SERVER,
  fetch: async (request) => {
    await server.ready()
    const response = await fetch(request)
    server.heard()
    return response
  },
})

api.use({
  async onRequest({ request }) {
    const { data } = await auth.getSession()
    if (data.session) request.headers.set('Authorization', `Bearer ${data.session.access_token}`)
    return request
  },
  async onResponse({ response }) {
    if (response.status === 401) await auth.signOut({ scope: 'local' })
  },
})

export function messageFrom(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | undefined)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    const field = String(first.loc?.at(-1) ?? 'form').replaceAll('_', ' ')
    return `Check the ${field}: ${(first.msg ?? 'it is not valid').replace(/^Value error, /, '')}`
  }
  if (status === 413) return 'This file is too large.'
  if (status === 429) return 'Too many requests at once. Wait a few seconds and try again.'
  return 'Something went wrong on our side. Try again in a moment.'
}

/** Returns the data, or throws an error with a message fit for the screen. */
export async function call<T>(
  request: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result
  try {
    result = await request
  } catch (problem) {
    if (problem instanceof ServerAsleep) throw new ApiError(problem.message, 0)
    throw new ApiError('We could not reach the server. Check your connection.', 0)
  }
  if (!result.response.ok) {
    throw new ApiError(messageFrom(result.error, result.response.status), result.response.status)
  }
  return result.data as T
}

/** Saves a file that needs the sign-in token, which a plain link cannot send. */
export async function download(path: string, filename: string) {
  const { data } = await auth.getSession()
  await server.ready()
  const response = await fetch(SERVER + path, {
    headers: { Authorization: `Bearer ${data.session?.access_token ?? ''}` },
  })
  if (!response.ok) throw new ApiError('The download failed. Try again.', response.status)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
