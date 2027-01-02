import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createServer } from './server'

const ok = () => Promise.resolve(new Response('{"status":"ok"}'))
const asleep = () => Promise.resolve(new Response('', { status: 502 }))
// A reply without permission for this page reaches it as a failed request.
const hidden = () => Promise.reject(new TypeError('Failed to fetch'))

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

function server(...answers: (() => Promise<Response>)[]) {
  const ask = vi.fn(() => (answers.shift() ?? ok)())
  const shown: boolean[] = []
  const found = createServer('https://server.test', ask)
  found.subscribe(() => shown.push(found.waking()))
  return { ...found, ask, shown }
}

it('asks the server once whether it is there, for all who wait', async () => {
  const { ready, ask, shown } = server()
  await Promise.all([ready(), ready(), ready()])
  await ready()
  expect(ask).toHaveBeenCalledTimes(1)
  expect(ask).toHaveBeenCalledWith('https://server.test/api/v1/health', expect.anything())
  expect(shown).toEqual([])
})

// A browser keeps a request open until its answer was read, and then reports it as
// failed when the time is over.
it('reads the answer to the end', async () => {
  const answer = new Response('{"status":"ok"}')
  await server(() => Promise.resolve(answer)).ready()
  expect(answer.bodyUsed).toBe(true)
})

it.each([
  ['answers 502', asleep],
  ['gives an answer that the page may not see', hidden],
])('waits for a server that %s while it wakes up', async (_, answer) => {
  const { ready, ask, shown, waking } = server(answer, answer, answer)
  const waiting = ready()
  await vi.advanceTimersByTimeAsync(5_000)
  expect(waking()).toBe(true)
  await vi.advanceTimersByTimeAsync(10_000)
  await waiting
  expect(ask).toHaveBeenCalledTimes(4)
  expect(shown).toEqual([true, false])
})

it('asks again after a long pause, because the server may sleep by then', async () => {
  const { ready, heard, ask } = server()
  await ready()
  await vi.advanceTimersByTimeAsync(9 * 60_000)
  heard()
  await vi.advanceTimersByTimeAsync(9 * 60_000)
  await ready()
  expect(ask).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(11 * 60_000)
  await ready()
  expect(ask).toHaveBeenCalledTimes(2)
})

it('asks again after a request got no answer, because the server may have restarted', async () => {
  const { ready, lost, ask, waking } = server(ok, asleep, asleep)
  await ready()
  lost()
  const waiting = ready()
  await vi.advanceTimersByTimeAsync(3_000)
  expect(waking()).toBe(true)
  await vi.advanceTimersByTimeAsync(5_000)
  await waiting
  expect(ask).toHaveBeenCalledTimes(4)
  expect(waking()).toBe(false)
})

it('does not blame the server when this computer is offline', async () => {
  const { ready, lost, ask } = server()
  await ready()
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  lost()
  await ready()
  expect(ask).toHaveBeenCalledTimes(1)
})

it('gives up in the end, and tries again when it is asked again', async () => {
  const { ready, waking } = server(...Array<typeof asleep>(200).fill(asleep))
  const waiting = expect(ready()).rejects.toThrow('The server did not start.')
  await vi.advanceTimersByTimeAsync(200_000)
  await waiting
  expect(waking()).toBe(false)
  void ready().catch(() => {})
  await vi.advanceTimersByTimeAsync(5_000)
  expect(waking()).toBe(true)
})

it('asks nothing when the server is where the page came from', async () => {
  const ask = vi.fn(ok)
  await createServer(undefined, ask).ready()
  expect(ask).not.toHaveBeenCalled()
})
