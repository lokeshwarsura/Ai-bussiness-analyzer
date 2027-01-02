import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import type { Schemas } from '../../lib/api'
import { plain } from '../../lib/assistant'
import { openApp } from '../../test-app'
import { assistant, json, shop, writings } from '../../test-data'

afterEach(() => vi.unstubAllGlobals())

type Writing = Schemas['WritingOut']

const viewer = { ...shop, role: 'viewer' } as const
const block = (name: string | RegExp) => screen.findByRole('region', { name })
const [analysis, team] = writings as [Writing, Writing]

/** The app with texts that the test can change. */
function open(at: string, start: Writing[], changes: Partial<Schemas['Assistant']> = {}, who = shop) {
  const state = { texts: start }
  const app = openApp(who, at, {
    '/assistant': () => json({ ...assistant, ...changes }),
    '/assistant/writings': () => json(state.texts),
  })
  const sent = (method: string) =>
    app.fetch.mock.calls.map(([request]) => request).filter((item) => item.method === method)
  return { ...app, state, sent }
}

// --- The analysis of a period ------------------------------------------------

it('sends nothing before somebody asks for an analysis', async () => {
  const { sent } = open('/insights', [])
  const panel = await block('Analysis by Gemini')
  const button = await within(panel).findByRole('button', { name: 'Analyse these figures' })
  expect(sent('POST')).toHaveLength(0)
  await userEvent.click(button)
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
  expect(await sent('POST')[0]!.json()).toEqual({
    task: 'analysis',
    preset: 'custom',
    start: '2026-03-01',
    end: '2026-03-31',
  })
})

it('shows the analysis with headings, and explains its figures', async () => {
  open('/insights', writings)
  const panel = await block('Analysis by Gemini')
  expect(
    await within(panel).findByRole('heading', { level: 3, name: 'What happened' }),
  ).toBeVisible()
  expect(within(panel).getAllByRole('listitem')[0]).toHaveTextContent('The price of mint tea.')
  await userEvent.click(within(panel).getByRole('button', { name: /₹4,450.50, Revenue/ }))
  expect(screen.getByRole('dialog', { name: 'How this was worked out' })).toBeVisible()
})

it('does not show the analysis of other dates', async () => {
  const other = { ...analysis, period: { start: '2026-02-01', end: '2026-02-28' } }
  open('/insights', [other])
  const panel = await block('Analysis by Gemini')
  expect(await within(panel).findByRole('button', { name: /Analyse these/ })).toBeEnabled()
  expect(panel).not.toHaveTextContent('What to look at next.The')
})

it('waits for the text and then shows it', async () => {
  const { state } = open('/insights', [{ ...analysis, status: 'waiting', answer: null }])
  const panel = await block('Analysis by Gemini')
  expect(await within(panel).findByText(/Gemini is reading your figures/)).toBeVisible()
  state.texts = [analysis]
  expect(
    await within(panel).findByText('What happened', undefined, { timeout: 4000 }),
  ).toBeVisible()
})

it('says when the data has changed and what was left out', async () => {
  const answer = { ...analysis.answer!, left_out: 2 }
  open('/insights', [{ ...analysis, outdated: true, answer }])
  const panel = await block('Analysis by Gemini')
  expect(await within(panel).findByText(/Your data has changed since/)).toBeVisible()
  expect(panel).toHaveTextContent('2 lines were left out')
})

it.each([
  ['rejected', null, 'did not come from your data'],
  ['failed', 'The provider is busy.', 'The provider is busy.'],
] as const)('says why a text that is %s is missing', async (status, failure, words) => {
  const answer = status === 'rejected' ? { ...analysis.answer!, paragraphs: [] } : null
  const { sent } = open('/insights', [{ ...analysis, status, failure, answer }])
  const panel = await block('Analysis by Gemini')
  expect(await within(panel).findByText(new RegExp(words))).toBeVisible()
  await userEvent.click(within(panel).getByRole('button', { name: 'Write it again' }))
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
})

it('leads an owner to where it is turned on', async () => {
  const { sent } = open('/insights', [], { on: false })
  const panel = await block('Analysis by Gemini')
  expect(within(panel).getByRole('link', { name: /turn it on/ })).toHaveAttribute(
    'href',
    '/c/shop/assistant',
  )
  expect(sent('GET').some((request) => request.url.endsWith('/writings'))).toBe(false)
})

it('tells others who can turn it on, and everybody when there is no key', async () => {
  open('/insights', [], { on: false }, viewer as typeof shop)
  expect(await block('Analysis by Gemini')).toHaveTextContent('An owner can turn it on in Settings')
})

it('says when the server has no key', async () => {
  open('/insights', [], { on: false, set_up: false })
  expect(await block('Analysis by Gemini')).toHaveTextContent('This server has no key for it yet')
})

// --- Drafts ------------------------------------------------------------------

it('writes a draft with notes', async () => {
  const { sent } = open('/drafts?period=last_90_days', [])
  const form = await block('Write a draft')
  await userEvent.click(within(form).getByRole('radio', { name: /Message to the team/ }))
  await userEvent.type(within(form).getByLabelText(/What should it mention/), ' The picnic ')
  await userEvent.click(within(form).getByRole('button', { name: 'Write it' }))
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
  expect(await sent('POST')[0]!.json()).toEqual({
    task: 'team',
    preset: 'last_90_days',
    action: null,
    notes: 'The picnic',
  })
})

it('comes from a recommendation with a plan for it', async () => {
  const { router, sent } = open('/actions', [])
  const [link] = await screen.findAllByRole('link', { name: /Draft a plan/ })
  const title = within(link!.closest('section')!).getByRole('heading', { level: 2 }).textContent
  await userEvent.click(link!)
  const form = await block('Write a draft')
  expect(router.state.location.pathname).toBe('/c/shop/drafts')
  expect(within(form).getByRole('radio', { name: /Plan for a recommendation/ })).toBeChecked()
  expect(within(form).getByLabelText('Recommendation')).toHaveValue(title)
  await userEvent.click(within(form).getByRole('button', { name: 'Write it' }))
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
  expect(await sent('POST')[0]!.json()).toMatchObject({ task: 'plan', action: title })
})

it('says why it cannot write another text yet', async () => {
  open('/drafts', [{ ...team, status: 'waiting', answer: null }])
  const form = await block('Write a draft')
  await waitFor(() => expect(form).toHaveTextContent('Another text is being written'))
  expect(within(form).getByRole('button', { name: 'Write it' })).toBeDisabled()
})

it('says the same where an analysis could be asked for', async () => {
  open('/insights', [{ ...team, status: 'waiting', answer: null }])
  const panel = await block('Analysis by Gemini')
  expect(await within(panel).findByText(/Another text is being written/)).toBeVisible()
})

it('explains the figures of a text that has some', async () => {
  open('/insights', [analysis])
  const panel = await block('Analysis by Gemini')
  expect(await within(panel).findByText(/Click a figure/)).toBeVisible()
})

it('does not speak of figures in a text without any', async () => {
  open('/drafts', [team])
  const draft = await block(/Message to the team/)
  expect(draft).toHaveTextContent('Written by Gemini')
  expect(draft).not.toHaveTextContent('Click a figure')
})

it('copies and deletes a draft', async () => {
  const copied = vi.fn().mockResolvedValue(undefined)
  const { state, sent } = open('/drafts', writings)
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: copied } })
  const draft = await block('Message to the team, 1 Mar 2026 to 31 Mar 2026')
  expect(draft).toHaveTextContent('Notes: Mention the picnic.')
  expect(screen.queryByRole('region', { name: /^Analysis/ })).toBeNull()
  within(draft).getByRole('button', { name: 'Copy text' }).click()
  expect(await within(draft).findByText('The text is copied.')).toBeInTheDocument()
  expect(copied).toHaveBeenCalledWith('Subject: A good month\n\nThank you all.')
  state.texts = [analysis]
  within(draft).getByRole('button', { name: 'Delete' }).click()
  await waitFor(() => expect(sent('DELETE')).toHaveLength(1))
  await waitFor(() => expect(draft).not.toBeInTheDocument())
})

it('writes one at a time', async () => {
  open('/drafts', [{ ...team, status: 'waiting', answer: null }])
  const form = await block('Write a draft')
  await waitFor(() =>
    expect(within(form).getByRole('button', { name: /Write it/ })).toBeDisabled(),
  )
})

it('says why a draft was not taken', async () => {
  let reply = () => json([])
  openApp(shop, '/drafts', { '/assistant/writings': () => reply() })
  const form = await block('Write a draft')
  await waitFor(() => expect(screen.queryByRole('status', { name: /Loading/ })).toBeNull())
  reply = () => json({ detail: 'That is a lot.' }, 429)
  await userEvent.click(within(form).getByRole('button', { name: 'Write it' }))
  expect(await within(form).findByRole('alert')).toHaveTextContent('That is a lot.')
})

it('asks an owner first', async () => {
  open('/drafts', [], { on: false })
  expect(await block('Turn on the AI')).toHaveTextContent('This server uses a free key.')
  expect(screen.queryByRole('region', { name: 'Write a draft' })).toBeNull()
})

it('copies lists and headings as plain text', () => {
  expect(plain(analysis.answer!)).toBe(
    'What happened\n\nRevenue was ₹4,450.50.\n\nWhat to look at next\n\n- The price of mint tea.\n- The East.',
  )
})
