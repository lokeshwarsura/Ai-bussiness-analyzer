import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Reason, Share } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { HowItWorks } from '../../components/working'
import type { Schemas } from '../../lib/api'
import { count, money, percent, times } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import type { Scope } from '../../lib/scope'

const SIZE = 20
const MISSING = <span className="soft">Not available</span>

type Props = { scope: Scope; revenue: boolean }

export function ChannelsPanel({ scope, revenue }: Props) {
  const company = useCompany()
  const page = Math.max(1, Number(scope.params.get('page')) || 1)
  const channels = useQuery(
    metrics.channels(company.id, { ...scope.period, limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = channels
  return (
    <Panel
      title="By channel"
      aside={data && <HowItWorks label="By channel" provenance={data.provenance} />}
    >
      {channels.isPending && <Loading shape="rows" lines={4} />}
      {channels.isError && (
        <ErrorBox error={channels.error} retry={() => void channels.refetch()} />
      )}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && data.channels.length > 0 && (
        <div className={channels.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          {revenue && (
            <p className="panel-body soft">
              Attributed revenue is what your files credit to a channel. We cannot see which orders
              that is about, and two channels can both count the same one.
            </p>
          )}
          <table>
            <thead>
              <tr>
                <th scope="col">Channel</th>
                <th scope="col" className="number">
                  Spend
                </th>
                <th scope="col">Share of spend</th>
                <th scope="col" className="number">
                  Clicks
                </th>
                {revenue && (
                  <>
                    <th scope="col" className="number">
                      Attributed revenue
                    </th>
                    <th scope="col" className="number">
                      Return
                    </th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {data.channels.map((channel) => (
                <tr key={channel.channel}>
                  <th scope="row" className="long-name">
                    {channel.channel}
                  </th>
                  <td className="number">{money(channel.spend, data.currency)}</td>
                  <td className="share">
                    <Share value={channel.share} />
                  </td>
                  <td className="number">
                    {channel.clicks === null ? MISSING : count(channel.clicks)}
                    {channel.clicks !== null && !channel.clicks_complete && <NotEveryRow />}
                  </td>
                  {revenue && (
                    <>
                      <td className="number">
                        {channel.attributed_revenue === null
                          ? MISSING
                          : money(channel.attributed_revenue, data.currency)}
                        {channel.attributed_revenue !== null && !channel.revenue_complete && (
                          <NotEveryRow />
                        )}
                      </td>
                      <td className="number">
                        <Return channel={channel} />
                      </td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label="Pages of channels"
          page={page}
          size={SIZE}
          total={data.reason ? 0 : data.total}
          turn={(next) => scope.change({ page: String(next) })}
        />
      )}
    </Panel>
  )
}

const NotEveryRow = () => <span className="cell-note">Empty in some rows</span>

function Return({ channel }: { channel: Schemas['ChannelOut'] }) {
  if (channel.attributed_revenue === null) return MISSING
  if (channel.return_on_ad_spend === null) {
    if (Number(channel.spend) === 0) return <span className="soft">Nothing spent</span>
    return (
      <>
        {MISSING}
        <span className="cell-note">No spend in the rows with revenue</span>
      </>
    )
  }
  return (
    <>
      {times(channel.return_on_ad_spend)}
      {channel.coverage !== null && (
        <span className="cell-note">For {percent(channel.coverage)} of its spend</span>
      )}
      {Number(channel.return_on_ad_spend) < 1 && (
        <span className="cell-note bad">Less than was spent</span>
      )}
    </>
  )
}
