import { useMutation, useQueryClient } from '@tanstack/react-query'
import { isOwner, useCompany } from '../../app/company'
import { Button, Empty, Panel, Problem } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { assistant } from '../../lib/assistant'

type State = Schemas['Assistant']

const WHO = {
  google: { company: 'Google', model: 'Gemini' },
  anthropic: { company: 'Anthropic', model: 'Claude' },
}

export const whose = (state: Pick<State, 'provider'>) => WHO[state.provider]

/** What a person must know before a question leaves this app. */
export function WhatIsSent({ state }: { state: State }) {
  const { company, model } = whose(state)
  return (
    <div className="sent">
      <p>
        {model}, an AI model from {company} ({state.model}), writes the answers, analyses and
        drafts. The app looks up the figures, and never shows a number that it did not look up.
        {state.backup_models.length > 0 &&
          ` While this model is busy, ${state.backup_models.join(' or ')} from ${company} writes instead.`}
      </p>
      <dl>
        <dt>Sent to {company}</dt>
        <dd>
          The question, and up to six earlier questions and answers of the same person, or the notes
          for a draft. Today’s date and your currency. Totals, and the names and totals of products,
          categories, regions, channels, campaigns, salespeople, payment methods and customer types.
          Words that stand out in reviews.
        </dd>
        <dt>Not sent, unless somebody types it in</dt>
        <dd>
          Customer IDs, single orders and whole reviews. The company’s name, file names and email
          addresses.
        </dd>
        <dt>What {company} does with it</dt>
        <dd>{state.provider === 'google' ? <Google free={state.free} /> : <Anthropic />}</dd>
        <dt>Who can use it</dt>
        <dd>
          Everyone in the company. Each person sees only their own questions, analyses and drafts.
        </dd>
      </dl>
    </div>
  )
}

function Google({ free }: { free: boolean }) {
  if (free) {
    return (
      <>
        <strong>This server uses a free key.</strong> Google states that it uses what it gets with a
        free key to improve its products, and that people may read it. Google asks not to send
        confidential information that way. With a paid key it does neither.
      </>
    )
  }
  return (
    <>
      Google states that it does not use this to improve its products, and that it keeps it for 55
      days, only to find misuse.
    </>
  )
}

function Anthropic() {
  return (
    <>
      Anthropic states that it deletes this within 30 days, keeps what breaks its rules for up to
      two years, and does not train models on it without permission.
    </>
  )
}

/** Instead of everything that needs the model, as long as it cannot be used. */
export function NotReady({ state }: { state: State }) {
  const company = useCompany()
  const { company: maker, model } = whose(state)
  if (!state.set_up) {
    return (
      <Empty title="The AI is not set up">
        <p>
          This server has no key for {model}, the AI model from {maker}. Whoever runs the server can
          add one. Every other screen works without it.
        </p>
      </Empty>
    )
  }
  if (isOwner(company)) return <AssistantSwitch title="Turn on the AI" state={state} />
  return (
    <Empty title="The AI is off">
      <p>
        {model} answers questions about your figures, analyses them and drafts texts. An owner can
        turn it on in Settings.
      </p>
    </Empty>
  )
}

type SwitchProps = { title: string; anchor?: string; state: State }

/** For owners: what turning it on means, next to the button that does it. */
export function AssistantSwitch({ title, anchor, state }: SwitchProps) {
  const company = useCompany()
  const queries = useQueryClient()
  const turn = useMutation({
    mutationFn: () => assistant.turn(company.id, !state.on),
    onSuccess: () =>
      Promise.all([
        queries.invalidateQueries({ queryKey: ['assistant', company.id] }),
        queries.invalidateQueries({ queryKey: ['activity', company.id] }),
      ]),
  })
  return (
    <Panel title={title} anchor={anchor}>
      <div className="panel-body form">
        {state.agreed_before && (
          <p className="notice notice-warn">
            It was on for another AI provider or under other terms. Read what is different, and turn
            it on again if you agree.
          </p>
        )}
        <WhatIsSent state={state} />
        {!state.set_up && (
          <p>This server has no key for {whose(state).model} yet, so nothing can be written.</p>
        )}
        {turn.error && <Problem>{turn.error.message}</Problem>}
        <div className="form-actions">
          <Button
            look={state.on ? 'plain' : 'main'}
            busy={turn.isPending}
            onClick={() => turn.mutate()}
          >
            {state.on ? 'Turn off' : 'Turn on'}
          </Button>
          <span className="soft">{state.on ? 'The AI is on.' : 'The AI is off.'}</span>
        </div>
      </div>
    </Panel>
  )
}
