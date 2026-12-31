import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { isOwner, useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import {
  Button,
  Dialog,
  Empty,
  ErrorBox,
  Field,
  Loading,
  Panel,
  Problem,
} from '../../components/basics'
import { Page } from '../../components/page'
import type { Schemas } from '../../lib/api'
import { assistant } from '../../lib/assistant'
import { AssistantSwitch, WhatIsSent } from './about'
import { QuestionPanel } from './answer'

type State = Schemas['Assistant']

export function Assistant() {
  const company = useCompany()
  const state = useQuery(assistant.state(company.id))
  const [asking, setAsking] = useState(false)
  const some = state.data !== undefined && state.data.questions.length > 0
  return (
    <Page
      title="Assistant"
      aside={
        some && (
          <Button look="quiet" onClick={() => setAsking(true)}>
            Delete questions
          </Button>
        )
      }
    >
      {state.isPending && <Loading />}
      {state.isError && <ErrorBox error={state.error} retry={() => void state.refetch()} />}
      {state.data && (
        <div className="column">
          <Questions state={state.data} />
        </div>
      )}
      {asking && <Confirm close={() => setAsking(false)} />}
    </Page>
  )
}

function Questions({ state }: { state: State }) {
  const company = useCompany()
  const queries = useQueryClient()
  // Focus goes to the question that a button asked, because the button is gone then.
  const [arrived, setArrived] = useState<string | null>(null)
  const ask = useMutation({
    mutationFn: (question: string) => assistant.ask(company.id, question),
    onSettled: () => queries.invalidateQueries({ queryKey: ['assistant', company.id] }),
  })
  const newest = [...state.questions].reverse()
  const waiting = newest.some((question) => question.status === 'waiting')
  const ready = state.on && state.set_up
  const busy = waiting || ask.isPending
  const askNow = (question: string) =>
    ask.mutate(question, { onSuccess: ({ id }) => setArrived(id) })
  return (
    <CompanyWorking>
      {ready ? (
        <Ask
          model={state.model}
          busy={busy}
          problem={ask.error?.message}
          ask={(question, done) => ask.mutate(question, { onSuccess: done })}
        />
      ) : (
        <NotReady state={state} />
      )}
      <News last={state.questions.at(-1)} />
      {ready && newest.length === 0 && <Examples busy={busy} ask={askNow} />}
      {newest.map((question) => (
        <QuestionPanel
          key={question.id}
          question={question}
          again={ready && !busy ? () => askNow(question.question) : undefined}
          arrive={question.id === arrived}
        />
      ))}
    </CompanyWorking>
  )
}

function NotReady({ state }: { state: State }) {
  const company = useCompany()
  if (!state.set_up) {
    return (
      <Empty title="The assistant is not set up">
        <p>
          This server has no key for Anthropic, whose AI model writes the answers. Whoever runs the
          server can add one. Every other screen works without it.
        </p>
      </Empty>
    )
  }
  if (isOwner(company)) return <AssistantSwitch title="Turn on the assistant" state={state} />
  return (
    <Empty title="The assistant is off">
      <p>It answers questions with figures from your data. An owner can turn it on in Settings.</p>
    </Empty>
  )
}

type AskProps = {
  model: string
  busy: boolean
  problem: string | undefined
  ask: (question: string, done: () => void) => void
}

function Ask({ model, busy, problem, ask }: AskProps) {
  const [text, setText] = useState('')
  const [explaining, setExplaining] = useState(false)
  const question = text.trim()
  function send() {
    if (question && !busy) ask(question, () => setText(''))
  }
  function onKeyDown(event: KeyboardEvent) {
    // Enter also confirms a word in some languages' keyboards. That is not sending.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    send()
  }
  return (
    <Panel title="Ask about your figures">
      <form
        className="panel-body form"
        onSubmit={(event) => {
          event.preventDefault()
          send()
        }}
      >
        <Field label="Your question">
          {(field) => (
            <textarea
              {...field}
              rows={2}
              maxLength={1000}
              value={text}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={onKeyDown}
            />
          )}
        </Field>
        {problem && <Problem>{problem}</Problem>}
        <div className="form-actions">
          <Button type="submit" look="main" disabled={busy}>
            Ask
          </Button>
          <Button look="quiet" onClick={() => setExplaining(true)}>
            What is sent
          </Button>
        </div>
        <p className="soft narrow">
          An AI model writes the answers and can misunderstand a question. The figures come from
          your data: click one to see how it was worked out. Only you see your questions.
        </p>
      </form>
      {explaining && (
        <Dialog title="What is sent" close={() => setExplaining(false)}>
          <WhatIsSent model={model} />
        </Dialog>
      )}
    </Panel>
  )
}

/** Tells people who cannot see the screen change that something happened. */
function News({ last }: { last: State['questions'][number] | undefined }) {
  // What was there when the screen opened is not news.
  const [known] = useState(last?.status === 'waiting' ? undefined : last?.id)
  let text = ''
  if (last && last.id !== known) {
    if (last.status === 'waiting') text = 'Looking up your figures.'
    else text = last.status === 'answered' ? 'The answer is there.' : 'There is no answer.'
  }
  return (
    <p className="visually-hidden" role="status">
      {text}
    </p>
  )
}

const EXAMPLES = [
  'How did we do in the last 90 days?',
  'Which products earn the least on each sale?',
  'Which region grew the most?',
  'How much will we probably sell in the coming weeks?',
  'What should I look at first?',
]

function Examples({ busy, ask }: { busy: boolean; ask: (question: string) => void }) {
  return (
    <Panel title="Questions to start with">
      <ul className="panel-body examples">
        {EXAMPLES.map((question) => (
          <li key={question}>
            <button
              type="button"
              className="link-button"
              disabled={busy}
              onClick={() => ask(question)}
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function Confirm({ close }: { close: () => void }) {
  const company = useCompany()
  const queries = useQueryClient()
  const remove = useMutation({
    mutationFn: () => assistant.removeAll(company.id),
    onSuccess: async () => {
      await queries.invalidateQueries({ queryKey: ['assistant', company.id] })
      close()
    },
  })
  return (
    <Dialog title="Delete your questions?" close={close}>
      <p>
        Your questions and their answers are removed, and the assistant starts fresh. Your data
        stays as it is.
      </p>
      {remove.error && <Problem>{remove.error.message}</Problem>}
      <div className="form-actions">
        <Button look="danger" busy={remove.isPending} onClick={() => remove.mutate()}>
          Delete questions
        </Button>
        <Button onClick={close}>Keep them</Button>
      </div>
    </Dialog>
  )
}
