import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { Sparkles } from 'lucide-react'
import { companyPath, isOwner, useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { Button, ErrorBox, Loading, Panel, Problem } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { assistant } from '../../lib/assistant'
import { range } from '../../lib/format'
import { ordersIn } from '../../lib/scope'
import { whose } from './about'
import { OCCUPIED, useWrite, WritingBody } from './writing'

type Period = Schemas['PeriodOut']

/** What the model makes of one period. Nothing is sent before somebody asks for it. */
export function AnalysisPanel({ period }: { period: Period }) {
  const company = useCompany()
  const state = useQuery(assistant.state(company.id))
  const ready = state.data?.on === true && state.data.set_up
  return (
    <CompanyWorking orders={(dates) => ordersIn(dates)}>
      <Panel
        title={state.data ? `Analysis by ${whose(state.data).model}` : 'Written analysis'}
        aside={<Sparkles size={18} className="spark" aria-hidden="true" />}
      >
        {state.isPending && <Loading />}
        {state.isError && <ErrorBox error={state.error} retry={() => void state.refetch()} />}
        {state.data && !ready && <NotYet state={state.data} />}
        {state.data && ready && <Written state={state.data} period={period} />}
      </Panel>
    </CompanyWorking>
  )
}

function NotYet({ state }: { state: Schemas['Assistant'] }) {
  const company = useCompany()
  const { model } = whose(state)
  return (
    <div className="panel-body answer">
      <p>
        {model} can read the figures of these dates and write down what happened, what stands out
        and what to look at next.{' '}
        {!state.set_up && 'This server has no key for it yet. Whoever runs the server can add one.'}
        {state.set_up && !isOwner(company) && 'An owner can turn it on in Settings.'}
      </p>
      {state.set_up && isOwner(company) && (
        <div>
          <Link className="button button-main" to={companyPath(company, '/assistant')}>
            See what is sent and turn it on
          </Link>
        </div>
      )}
    </div>
  )
}

function Written({ state, period }: { state: Schemas['Assistant']; period: Period }) {
  const company = useCompany()
  const texts = useQuery(assistant.writings(company.id))
  const write = useWrite()
  const { model } = whose(state)
  if (texts.isPending) return <Loading />
  if (texts.isError) return <ErrorBox error={texts.error} retry={() => void texts.refetch()} />
  const busy = write.isPending || texts.data.some((text) => text.status === 'waiting')
  const found = texts.data.find(
    (text) =>
      text.task === 'analysis' &&
      text.period?.start === period.start &&
      text.period.end === period.end,
  )
  const ask = () => write.mutate({ task: 'analysis', preset: 'custom', ...period })
  return (
    <>
      {found ? (
        <WritingBody writing={found} model={model} again={busy ? undefined : ask} />
      ) : (
        <div className="panel-body answer">
          <p>
            {model} reads the figures from {range(period.start, period.end)} and writes down what
            happened, what stands out and what to look at next. Every number in it comes from your
            data.
          </p>
          <div className="form-actions">
            <Button look="main" busy={busy} onClick={ask}>
              <Sparkles size={16} aria-hidden="true" />
              Analyse these figures
            </Button>
            {busy && <span className="soft">{OCCUPIED}</span>}
          </div>
        </div>
      )}
      {write.error && (
        <div className="panel-body">
          <Problem>{write.error.message}</Problem>
        </div>
      )}
    </>
  )
}
