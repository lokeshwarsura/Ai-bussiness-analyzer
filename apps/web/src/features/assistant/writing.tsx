import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, LoaderCircle } from 'lucide-react'
import { useCompany } from '../../app/company'
import { Button, Problem } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { assistant, plain } from '../../lib/assistant'
import type { Task, Writing } from '../../lib/assistant'
import { moment, plural } from '../../lib/format'
import { Sources, Text } from './answer'

/** What can be written, in the order of the page. An analysis has its own place. */
export const DRAFTS: { task: Exclude<Task, 'analysis'>; name: string; says: string }[] = [
  {
    task: 'summary',
    name: 'Summary for the management',
    says: 'Half a page: how it went, what changed and what needs a decision.',
  },
  {
    task: 'team',
    name: 'Message to the team',
    says: 'An email: thanks, how it went and what to do in the coming weeks.',
  },
  {
    task: 'plan',
    name: 'Plan for a recommendation',
    says: 'Why, the steps, and how to tell that it worked.',
  },
  {
    task: 'win_back',
    name: 'Message to customers who stopped buying',
    says: 'An email that invites them back. It has none of your figures.',
  },
  {
    task: 'reviews',
    name: 'Reply to unhappy reviews',
    says: 'About what most of these reviews have in common. It has none of your figures.',
  },
]

export const draftName = (task: Task) =>
  DRAFTS.find((item) => item.task === task)?.name ?? 'Analysis'

export function useWrite() {
  const company = useCompany()
  const queries = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['WritingIn']) => assistant.write(company.id, body),
    onSettled: () => queries.invalidateQueries({ queryKey: ['assistant', company.id] }),
  })
}

type Props = {
  writing: Writing
  /** Who writes, such as Gemini. */
  model: string
  /** Left out when nothing can be written now. */
  again?: () => void
}

/** Why a button that asks for a text cannot be used for a moment. */
export const OCCUPIED = 'Another text is being written. This is possible again when it is done.'

/** One text in whatever state it is, with what can be done with it. */
export function WritingBody({ writing, model, again }: Props) {
  const { status, answer, failure, outdated } = writing
  return (
    <div className="panel-body answer">
      {status === 'waiting' && (
        <p className="status" role="status">
          <LoaderCircle size={16} aria-hidden="true" />
          {model} is reading your figures and writing. This can take a minute.
        </p>
      )}
      {status === 'answered' && answer && (
        <>
          {outdated && (
            <p className="notice notice-warn">
              Your data has changed since this was written, so its figures can differ from the other
              screens.
            </p>
          )}
          <Text answer={answer} />
          {answer.left_out > 0 && (
            <p className="soft">
              {plural(answer.left_out, 'line was', 'lines were')} left out, because of a figure that
              did not come from your data.
            </p>
          )}
        </>
      )}
      {status === 'rejected' && (
        <p>
          {model} wrote figures that did not come from your data, so the text is not shown. Trying
          again often helps.
        </p>
      )}
      {status === 'failed' && <p>{failure}</p>}
      {status !== 'waiting' && <Tools writing={writing} again={again} />}
      {status === 'answered' && answer && (
        <details>
          <summary>What it is based on</summary>
          <Sources sources={answer.sources} />
        </details>
      )}
      {status === 'answered' && (
        <p className="soft">
          Written by {model} on {moment(writing.created_at)}. Check it before you rely on it or send
          it.{' '}
          {answer && answer.figures.length > 0 && 'Click a figure to see how it was worked out.'}
        </p>
      )}
    </div>
  )
}

function Tools({ writing, again }: Pick<Props, 'writing' | 'again'>) {
  const company = useCompany()
  const queries = useQueryClient()
  const remove = useMutation({
    mutationFn: () => assistant.remove(company.id, writing.id),
    onSettled: () => queries.invalidateQueries({ queryKey: ['assistant', company.id] }),
  })
  return (
    <>
      <div className="form-actions">
        {writing.status === 'answered' && writing.answer && (
          <CopyText text={plain(writing.answer)} />
        )}
        {again && <Button onClick={again}>Write it again</Button>}
        <Button look="quiet" busy={remove.isPending} onClick={() => remove.mutate()}>
          Delete
        </Button>
      </div>
      {remove.error && <Problem>{remove.error.message}</Problem>}
    </>
  )
}

function CopyText({ text }: { text: string }) {
  const [said, setSaid] = useState<'copied' | 'refused'>()
  return (
    <>
      <Button
        onClick={() =>
          void navigator.clipboard.writeText(text).then(
            () => setSaid('copied'),
            () => setSaid('refused'),
          )
        }
      >
        {said === 'copied' ? (
          <Check size={16} aria-hidden="true" />
        ) : (
          <Copy size={16} aria-hidden="true" />
        )}
        {said === 'copied' ? 'Copied' : 'Copy text'}
      </Button>
      <span className={said === 'refused' ? 'soft' : 'visually-hidden'} role="status">
        {said === 'copied' && 'The text is copied.'}
        {said === 'refused' && 'The browser did not allow it. Select the text and copy it.'}
      </span>
    </>
  )
}
