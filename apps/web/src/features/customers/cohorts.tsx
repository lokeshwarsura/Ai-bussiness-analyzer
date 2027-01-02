import type { CSSProperties } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useCompany } from '../../app/company'
import { Reason } from '../../components/analysis'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { HowItWorks } from '../../components/working'
import { customers } from '../../lib/customers'
import { count, longMonth, percent } from '../../lib/format'
import type { Scope } from '../../lib/scope'

const TITLE = 'Coming back'

export function CohortsPanel({ scope }: { scope: Scope }) {
  const company = useCompany()
  const cohorts = useQuery(customers.cohorts(company.id, scope.period))
  const { data } = cohorts
  return (
    <Panel title={TITLE} aside={data && <HowItWorks label={TITLE} provenance={data.provenance} />}>
      {cohorts.isPending && <Loading shape="rows" lines={12} />}
      {cohorts.isError && <ErrorBox error={cohorts.error} retry={() => void cohorts.refetch()} />}
      {data && <Reason reason={data.reason} needs={data.needs_upload} />}
      {data && data.months.length > 0 && (
        <>
          <p className="panel-body soft">
            Of the customers who first bought in a month, the share who bought again within so many
            days. &ldquo;Too early&rdquo; means that some of them have not had that many days yet.
          </p>
          <div className={cohorts.isPlaceholderData ? 'table-wrap old' : 'table-wrap'}>
            <table>
              <thead>
                <tr>
                  <th scope="col">First purchase</th>
                  <th scope="col" className="number">
                    Customers
                  </th>
                  {data.windows.map((days) => (
                    <th key={days} scope="col" className="number">
                      Within {days} days
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.months.map((row) => (
                  <tr key={row.month}>
                    <th scope="row" className="date">
                      {longMonth(row.month)}
                    </th>
                    <td className="number">{count(row.customers)}</td>
                    {row.came_back.map((share, index) =>
                      share === null ? (
                        <td key={data.windows[index]} className="number soft">
                          Too early
                        </td>
                      ) : (
                        <td
                          key={data.windows[index]}
                          className="number heat"
                          style={{ '--share': share } as CSSProperties}
                        >
                          {percent(share)}
                        </td>
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Panel>
  )
}
