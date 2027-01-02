import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { PenLine } from 'lucide-react'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { Button, ErrorBox, Field, Loading, Panel, Problem } from '../../components/basics'
import { Page, PeriodPicker } from '../../components/page'
import type { Schemas } from '../../lib/api'
import { assistant } from '../../lib/assistant'
import { range } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { ordersIn, useScope } from '../../lib/scope'
import type { Scope } from '../../lib/scope'
import { NotReady, whose } from './about'
import { draftName, DRAFTS, OCCUPIED, useWrite, WritingBody } from './writing'

type State = Schemas['Assistant']
type Actions = Schemas['Actions']

export function Drafts() {
  const company = useCompany()
  const scope = useScope()
  const state = useQuery(assistant.state(company.id))
  const found = useQuery(metrics.actions(company.id, scope.period))
  const ready = state.data?.on === true && state.data.set_up
  const failed = [state, found].find((query) => query.isError)
  return (
    <Page
      title="AI Drafts"
      lead={
        <p>
          Texts to send on, written from your own figures. You check and change them before anybody
          else reads them.
        </p>
      }
      aside={ready && <PeriodPicker scope={scope} shown={found.data?.period} />}
    >
      {failed?.error && <ErrorBox error={failed.error} retry={() => void failed.refetch()} />}
      {!failed && (state.isPending || found.isPending) && (
        <div className="panel">
          <Loading shape="rows" lines={6} />
        </div>
      )}
      {!failed && state.data && !ready && (
        <div className="column">
          <NotReady state={state.data} />
        </div>
      )}
      {!failed && state.data && ready && found.data && (
        <CompanyWorking orders={(dates) => ordersIn(dates)}>
          <Written state={state.data} scope={scope} found={found.data} />
        </CompanyWorking>
      )}
    </Page>
  )
}

function Written({ state, scope, found }: { state: State; scope: Scope; found: Actions }) {
  const company = useCompany()
  const texts = useQuery(assistant.writings(company.id))
  const write = useWrite()
  const { model } = whose(state)
  const drafts = texts.data?.filter((text) => text.task !== 'analysis') ?? []
  const waiting = texts.data?.some((text) => text.status === 'waiting') ?? false
  const busy = waiting || write.isPending
  return (
    <>
      <NewDraft
        model={model}
        busy={busy}
        found={found}
        problem={write.error?.message}
        write={(body) => write.mutate({ ...scope.period, ...body })}
      />
      {texts.isPending && (
        <div className="panel">
          <Loading />
        </div>
      )}
      {texts.isError && <ErrorBox error={texts.error} retry={() => void texts.refetch()} />}
      {drafts.map((text) => {
        const { task, period, action, notes } = text
        const dates = period && range(period.start, period.end)
        return (
          <Panel key={text.id} title={[draftName(task), dates].filter(Boolean).join(', ')}>
            {(action ?? notes) && (
              <p className="panel-body soft">
                {[action, notes && `Notes: ${notes}`].filter(Boolean).join('. ')}
              </p>
            )}
            <WritingBody
              writing={text}
              model={model}
              again={
                busy
                  ? undefined
                  : () =>
                      write.mutate({
                        task,
                        action,
                        notes,
                        ...(period ? { preset: 'custom', ...period } : { preset: 'all' }),
                      })
              }
            />
          </Panel>
        )
      })}
    </>
  )
}

type NewProps = {
  model: string
  busy: boolean
  found: Actions
  problem: string | undefined
  write: (body: Pick<Schemas['WritingIn'], 'task' | 'action' | 'notes'>) => void
}

/** Other screens lead here with `?write=` and, for a plan, `&for=`. */
function NewDraft({ model, busy, found, problem, write }: NewProps) {
  const [params] = useSearchParams()
  const wished = DRAFTS.find((item) => item.task === params.get('write'))?.task
  const [task, setTask] = useState(wished ?? 'summary')
  const [notes, setNotes] = useState('')
  const titles = found.actions.map((action) => action.title)
  const [picked, setPicked] = useState(params.get('for') ?? '')
  // Other dates have other recommendations.
  const action = titles.includes(picked) ? picked : (titles[0] ?? '')
  const plan = task === 'plan'
  return (
    <Panel title="Write a draft">
      <form
        className="panel-body form"
        onSubmit={(event) => {
          event.preventDefault()
          write({ task, action: plan ? action : null, notes: notes.trim() || null })
        }}
      >
        <fieldset className="kinds">
          <legend className="legend">What do you need?</legend>
          {DRAFTS.map((item) => (
            <label key={item.task} className="choice" htmlFor={`draft-${item.task}`}>
              <input
                id={`draft-${item.task}`}
                type="radio"
                name="task"
                checked={task === item.task}
                onChange={() => setTask(item.task)}
              />
              <strong>{item.name}</strong>
              <span className="soft">{item.says}</span>
            </label>
          ))}
        </fieldset>
        {plan &&
          (titles.length > 0 ? (
            <Field label="Recommendation">
              {(field) => (
                <select
                  {...field}
                  value={action}
                  onChange={(event) => setPicked(event.target.value)}
                >
                  {titles.map((title) => (
                    <option key={title}>{title}</option>
                  ))}
                </select>
              )}
            </Field>
          ) : (
            <p>There is no recommendation for these dates. Choose other dates above.</p>
          ))}
        <Field
          label="What should it mention?"
          optional
          hint="For example an event, a name or the tone. It goes to the AI as you write it."
        >
          {(field) => (
            <textarea
              {...field}
              rows={2}
              maxLength={500}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
            />
          )}
        </Field>
        {problem && <Problem>{problem}</Problem>}
        <div className="form-actions">
          <Button type="submit" look="main" busy={busy} disabled={plan && titles.length === 0}>
            <PenLine size={16} aria-hidden="true" />
            Write it
          </Button>
          <span className="soft">{busy ? OCCUPIED : `${model} writes it. Only you see it.`}</span>
        </div>
      </form>
    </Panel>
  )
}
