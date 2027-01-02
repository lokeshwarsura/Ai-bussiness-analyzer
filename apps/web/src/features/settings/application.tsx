import { queryOptions, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { api, call } from '../../lib/api'
import { count } from '../../lib/format'
import { PRODUCT } from '../../lib/product'
import { uploadLimits } from '../../lib/uploads'
import type { Part } from './profile'

const STATES: Record<string, string> = {
  ok: 'Working',
  worker_silent: 'Figures can be read, but imports, reports and texts wait for now',
  queue_stuck: 'Working, but something has waited for more than 15 minutes',
}

/** A server that is partly down says so with an error and the same field. */
const state = queryOptions({
  queryKey: ['server-state'],
  queryFn: async ({ signal }) => {
    const reply = await api.GET('/api/v1/status', { signal })
    const found = (reply.data ?? (reply.error as unknown)) as { status?: string } | undefined
    const says = STATES[found?.status ?? '']
    return says ?? call(Promise.resolve(reply)).then(() => 'Working')
  },
  refetchInterval: 60_000,
})

export function Application({ anchor, title }: Part) {
  const company = useCompany()
  const server = useQuery(state)
  const largest = useQuery(uploadLimits)
  const failed = [server, largest].find((query) => query.isError)
  return (
    <Panel title={title} anchor={anchor}>
      {failed?.error && <ErrorBox error={failed.error} retry={() => void failed.refetch()} />}
      {!failed && (server.isPending || largest.isPending) && <Loading />}
      {server.data && largest.data && (
        <dl className="listing">
          <div>
            <dt>Name</dt>
            <dd>{PRODUCT}</dd>
          </div>
          <div>
            <dt>Server</dt>
            <dd>{server.data}</dd>
          </div>
          <div>
            <dt>Largest file</dt>
            <dd>
              {largest.data.megabytes} MB and {count(largest.data.rows)} rows
            </dd>
          </div>
          <div>
            <dt>How it works things out</dt>
            <dd>
              <Link to={companyPath(company, '/models')}>Model Performance</Link> shows how right its
              predictions were, and <Link to={companyPath(company, '/help')}>Help & Support</Link>{' '}
              what each file unlocks.
            </dd>
          </div>
        </dl>
      )}
    </Panel>
  )
}
