import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Reason } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Pager } from '../../components/page'
import { HowItWorks } from '../../components/working'
import { analyses } from '../../lib/analyses'
import { count, percent } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const SIZE = 10
const TITLE = 'Bought together'

export function PairsPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const page = Math.max(1, Number(scope.params.get('pairs')) || 1)
  const pairs = useQuery(
    analyses.pairs(company.id, { ...scope.period, limit: SIZE, offset: (page - 1) * SIZE }),
  )
  const { data } = pairs
  return (
    <Panel title={TITLE} aside={data && <HowItWorks label={TITLE} provenance={data.provenance} />}>
      {pairs.isPending && <Loading shape="rows" lines={6} />}
      {pairs.isError && <ErrorBox error={pairs.error} retry={() => void pairs.refetch()} />}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && data.pairs.length > 0 && (
        <div className={pairs.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
          <table>
            <thead>
              <tr>
                <th scope="col">Products</th>
                <th scope="col" className="number">
                  Orders with both
                </th>
                <th scope="col" className="number">
                  Expected by chance
                </th>
                <th scope="col">How often</th>
              </tr>
            </thead>
            <tbody>
              {data.pairs.map((pair) => {
                const first = pair.first_name ?? pair.first
                const second = pair.second_name ?? pair.second
                return (
                  <tr key={`${pair.first} ${pair.second}`}>
                    <th scope="row">
                      {first} and {second}
                    </th>
                    <td className="number">{count(pair.together)}</td>
                    <td className="number">{count(pair.by_chance)}</td>
                    <td className="long-text">
                      <ul className="reasons">
                        <li>
                          {percent(pair.share_of_first, 0)} of orders with {first} also have {second}
                        </li>
                        <li>
                          {percent(pair.share_of_second, 0)} of orders with {second} also have{' '}
                          {first}
                        </li>
                      </ul>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <Pager
          label="Pages of products bought together"
          page={page}
          size={SIZE}
          total={data.total}
          turn={(next) => scope.change({ pairs: String(next) })}
        />
      )}
    </Panel>
  )
}
