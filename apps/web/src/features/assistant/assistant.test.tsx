import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import type { Schemas } from '../../lib/api'
import { openApp } from '../../test-app'
import { assistant, json, questions, shop } from '../../test-data'

afterEach(() => vi.unstubAllGlobals())

type State = Schemas['Assistant']
type Question = Schemas['QuestionOut']

const viewer = { ...shop, role: 'viewer' } as const
const block = (name: string) => screen.findByRole('region', { name })
const box = () => screen.findByLabelText('Your question')

const asked = (changes: Partial<Question>): Question => ({
  ...questions[0]!,
  id: 'question-9',
  question: 'How are we doing?',
  answer: null,
  status: 'waiting',
  ...changes,
})

/** The app with an assistant whose state the test can change. */
function open(start: Partial<State> = {}, company: typeof shop = shop) {
  const state: State = { ...assistant, ...start }
  const app = openApp(company, '/assistant', {
    '/assistant': () => json(state),
    '/assistant/questions': () => {
      const question = asked({})
      state.questions = [...state.questions, question]
      return json(question, 201)
    },
  })
  const sent = (method: string) =>
    app.fetch.mock.calls.map(([request]) => request).filter((item) => item.method === method)
  return { ...app, state, sent }
}

// --- Answers -----------------------------------------------------------------

it('shows the answer, with the newest question first', async () => {
  open()
  const answer = await block('Which region sells the most?')
  expect(answer).toHaveTextContent('North brought in ₹700.00')
  expect(within(answer).getAllByRole('listitem')[0]).toHaveTextContent('South brought in less.')
  const titles = screen.getAllByRole('heading', { level: 2 }).map((item) => item.textContent)
  expect(titles.indexOf('And how much mint tea?')).toBeLessThan(
    titles.indexOf('Which region sells the most?'),
  )
})

it('explains a figure of an answer when it is clicked', async () => {
  open()
  const answer = await block('Which region sells the most?')
  await userEvent.click(within(answer).getByRole('button', { name: /₹700.00.*Revenue, North/ }))
  const dialog = screen.getByRole('dialog', { name: 'How this was worked out' })
  expect(dialog).toHaveTextContent('Revenue, North')
  expect(dialog).toHaveTextContent('₹700.00')
  expect(dialog).toHaveTextContent('Sum of line amounts')
  expect(within(dialog).getByRole('link', { name: 'march sales.csv' })).toBeInTheDocument()
})

it('links to the screens that show the same', async () => {
  open()
  const first = await block('Which region sells the most?')
  expect(first).toHaveTextContent('Sales by region, 1 Mar 2026 to 31 Mar 2026')
  expect(within(first).getByRole('link', { name: /Open in Sales/ })).toHaveAttribute(
    'href',
    '/c/shop/sales?period=custom&from=2026-03-01&to=2026-03-31',
  )
  const second = await block('And how much mint tea?')
  expect(second).toHaveTextContent('Sales figures, 1 Mar 2026 to 31 Mar 2026, only Mint tea')
  expect(within(second).getByRole('link', { name: /Open in Sales/ })).toHaveAttribute(
    'href',
    '/c/shop/sales?period=custom&from=2026-03-01&to=2026-03-31&product=TEA-2',
  )
  expect(within(second).getByRole('link', { name: /Open in Products/ })).toHaveAttribute(
    'href',
    '/c/shop/products',
  )
})

it('says when nothing was looked up', async () => {
  const answer = { ...questions[1]!.answer!, sources: [] }
  open({ questions: [asked({ status: 'answered', answer })] })
  expect(await block('How are we doing?')).toHaveTextContent('Nothing was looked up for this.')
})

it('does not show an answer that was refused', async () => {
  const answer = { ...questions[0]!.answer!, paragraphs: [], figures: [] }
  const { sent } = open({ questions: [asked({ status: 'rejected', answer })] })
  const found = await block('How are we doing?')
  expect(found).toHaveTextContent('did not come from your data')
  expect(found).toHaveTextContent('Sales by region')
  await userEvent.click(within(found).getByRole('button', { name: /Ask again/ }))
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
  expect(await sent('POST')[0]!.json()).toEqual({ question: 'How are we doing?' })
})

it('points to no screens when a refused answer looked nothing up', async () => {
  const answer = { paragraphs: [], figures: [], sources: [], left_out: 0 }
  open({ questions: [asked({ status: 'rejected', answer })] })
  const found = await block('How are we doing?')
  expect(found).toHaveTextContent('Nothing was looked up for this.')
  expect(found).not.toHaveTextContent('screens below')
})

it('says why there is no answer', async () => {
  open({ questions: [asked({ status: 'failed', failure: 'The provider is busy.' })] })
  const found = await block('How are we doing?')
  expect(found).toHaveTextContent('The provider is busy.')
  expect(within(found).getByRole('button', { name: /Ask again/ })).toBeEnabled()
})

// --- Asking ------------------------------------------------------------------

it('asks, waits and shows the answer when it is there', async () => {
  const { state, sent } = open({ questions: [] })
  await userEvent.type(await box(), '  How are we doing? ')
  await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
  const waiting = await block('How are we doing?')
  expect(waiting).toHaveTextContent('Looking up your figures')
  expect(await sent('POST')[0]!.json()).toEqual({ question: 'How are we doing?' })
  expect(await box()).toHaveValue('')
  expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
  state.questions = [asked({ status: 'answered', answer: questions[0]!.answer })]
  await waitFor(() => expect(waiting).toHaveTextContent('₹700.00'), { timeout: 3000 })
  expect(screen.getByRole('button', { name: 'Ask' })).toBeEnabled()
  expect(screen.getByText('The answer is there.')).toHaveAttribute('role', 'status')
})

it('sends with Enter and starts a new line with Shift and Enter', async () => {
  const { sent } = open()
  await userEvent.type(await box(), 'One{Shift>}{Enter}{/Shift}more')
  expect(sent('POST')).toHaveLength(0)
  await userEvent.type(await box(), '{Enter}')
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
  expect(await sent('POST')[0]!.json()).toEqual({ question: 'One\nmore' })
})

it('does not send an empty question', async () => {
  const { sent } = open()
  await userEvent.type(await box(), '   {Enter}')
  expect(sent('POST')).toHaveLength(0)
})

it('keeps the text when a question is not taken', async () => {
  openApp(shop, '/assistant', {
    '/assistant/questions': () => json({ detail: 'That is a lot of questions.' }, 429),
  })
  await userEvent.type(await box(), 'Why?{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('That is a lot of questions.')
  expect(await box()).toHaveValue('Why?')
})

it('offers questions to start with', async () => {
  const { sent } = open({ questions: [] })
  const name = 'Which products earn the least on each sale?'
  await userEvent.click(await screen.findByRole('button', { name }))
  await waitFor(() => expect(sent('POST')).toHaveLength(1))
  expect(await sent('POST')[0]!.json()).toEqual({ question: name })
  const answer = await block('How are we doing?')
  await waitFor(() => expect(within(answer).getByRole('heading')).toHaveFocus())
})

it('deletes the questions after asking', async () => {
  const { sent, state } = open()
  await userEvent.click(await screen.findByRole('button', { name: 'Delete questions' }))
  const dialog = screen.getByRole('dialog')
  expect(sent('DELETE')).toHaveLength(0)
  state.questions = []
  await userEvent.click(within(dialog).getByRole('button', { name: 'Delete questions' }))
  await waitFor(() => expect(sent('DELETE')).toHaveLength(1))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(screen.queryByRole('region', { name: 'Which region sells the most?' })).toBeNull()
})

// --- On and off --------------------------------------------------------------

it('says what is sent before an owner turns it on', async () => {
  const { sent, state } = open({ on: false, questions: [] })
  const panel = await block('Turn on the AI')
  expect(panel).toHaveTextContent('Sent to Google')
  expect(panel).toHaveTextContent('Customer IDs, single orders and whole reviews')
  expect(panel).toHaveTextContent('This server uses a free key.')
  expect(panel).toHaveTextContent('people may read it')
  expect(screen.queryByLabelText('Your question')).toBeNull()
  state.on = true
  await userEvent.click(within(panel).getByRole('button', { name: 'Turn on' }))
  expect(await box()).toBeInTheDocument()
  expect(await sent('PUT')[0]!.json()).toEqual({ on: true })
})

it('tells others that an owner can turn it on', async () => {
  open({ on: false, questions: [] }, viewer as typeof shop)
  expect(await screen.findByText('The AI is off')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Turn on' })).toBeNull()
})

it('says when the server has no key', async () => {
  open({ on: true, set_up: false, questions: [] })
  expect(await screen.findByText('The AI is not set up')).toBeInTheDocument()
  expect(screen.queryByLabelText('Your question')).toBeNull()
})

it('is in the settings of an owner, who can turn it off', async () => {
  let on = true
  const { fetch } = openApp(shop, '/settings', { '/assistant': () => json({ ...assistant, on }) })
  const button = await screen.findByRole('button', { name: 'Turn off' })
  const panel = await block('AI')
  expect(panel).toHaveTextContent('Customer IDs, single orders and whole reviews')
  on = false
  await userEvent.click(button)
  expect(await within(panel).findByRole('button', { name: 'Turn on' })).toBeEnabled()
  const put = fetch.mock.calls.map(([request]) => request).find((item) => item.method === 'PUT')
  expect(await put!.json()).toEqual({ on: false })
})

it('says what each provider does with the figures', async () => {
  open({ on: false, free: false, questions: [] })
  const panel = await block('Turn on the AI')
  expect(panel).toHaveTextContent('keeps it for 55 days')
  expect(panel).not.toHaveTextContent('free key')
})

it('names the models that step in when the first is busy', async () => {
  const two = ['gemini-3.6-flash', 'gemini-3.5-flash-lite']
  open({ on: false, backup_models: two })
  expect(
    await screen.findByText(
      /While this model is busy, gemini-3\.6-flash or gemini-3\.5-flash-lite from Google writes/,
    ),
  ).toBeVisible()
})

it('names no other model when there is none', async () => {
  open({ on: false, backup_models: [] })
  expect(await screen.findByText(/gemini-3\.8-flash/)).toBeVisible()
  expect(screen.queryByText(/While this model is busy/)).toBeNull()
})

it('names Anthropic when its model answers', async () => {
  open({ on: false, provider: 'anthropic', free: false, model: 'claude-opus-5-6', questions: [] })
  const panel = await block('Turn on the AI')
  expect(panel).toHaveTextContent('Claude, an AI model from Anthropic (claude-opus-5-6)')
  expect(panel).toHaveTextContent('within 30 days')
  expect(panel).not.toHaveTextContent('Google')
})

it('asks an owner again when the provider has changed', async () => {
  open({ on: false, agreed_before: true, questions: [] })
  expect(await block('Turn on the AI')).toHaveTextContent('It was on for another AI provider')
})
