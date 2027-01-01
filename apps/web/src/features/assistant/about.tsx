import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Button, Panel, Problem } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { assistant } from '../../lib/assistant'

type State = Schemas['Assistant']

/** What a person must know before a question leaves this app. */
export function WhatIsSent({ model }: { model: string }) {
  return (
    <div className="sent">
      <p>
        An AI model from Anthropic ({model}) writes the answers. The app looks up the figures, and
        throws away any answer with a number that it did not look up.
      </p>
      <dl>
        <dt>Sent to Anthropic</dt>
        <dd>
          The question, and up to six earlier questions and answers of the same person. Today’s
          date and your currency. Totals, and the names and totals of products, categories, regions,
          channels, campaigns, salespeople, payment methods and customer types. Words that stand out in reviews.
        </dd>
        <dt>Not sent, unless somebody types it into a question</dt>
        <dd>
          Customer IDs, single orders and whole reviews. The company’s name, file names and email
          addresses.
        </dd>
        <dt>How long Anthropic keeps it</dt>
        <dd>
          Anthropic states that it deletes this within 30 days, keeps what breaks its rules for up
          to two years, and does not train models on it without permission.
        </dd>
        <dt>Who can use it</dt>
        <dd>Everyone in the company. Each person sees only their own questions.</dd>
      </dl>
    </div>
  )
}

/** For owners: what turning it on means, next to the button that does it. */
export function AssistantSwitch({ title, state }: { title: string; state: State }) {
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
    <Panel title={title}>
      <div className="panel-body form">
        <WhatIsSent model={state.model} />
        {!state.set_up && (
          <p>This server has no key for Anthropic yet, so questions cannot be answered.</p>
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
          <span className="soft">{state.on ? 'The assistant is on.' : 'The assistant is off.'}</span>
        </div>
      </div>
    </Panel>
  )
}
