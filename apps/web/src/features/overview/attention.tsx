import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import type { Company, Schemas } from '../../lib/api'
import { figure } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

type ActionProps = { item: Schemas['AttentionItem']; company: Company; scope: Scope }

function Action({ item, company, scope }: ActionProps) {
  if (item.action === 'open_product') {
    const search = keepPeriod(scope.params, { product: item.product ?? '' })
    return <Link to={companyPath(company, `/sales${search}`)}>See its sales</Link>
  }
  if (item.action === 'open_data') {
    return <Link to={companyPath(company, '/data')}>See your files</Link>
  }
  if (!canImport(company)) return null
  return <Link to={companyPath(company, '/data/new?dataset=products')}>Add products</Link>
}

export function Attention({ scope }: { scope: Scope }) {
  const company = useCompany()
  const attention = useQuery(metrics.attention(company.id, scope.period))
  return (
    <Panel title="Needs attention">
      {attention.isPending && <Loading shape="rows" />}
      {attention.isError && (
        <ErrorBox error={attention.error} retry={() => void attention.refetch()} />
      )}
      {attention.data?.length === 0 && (
        <p className="panel-body soft">
          Nothing for this period. Loss-making products and gaps in your data would appear here.
        </p>
      )}
      {attention.data && attention.data.length > 0 && (
        <ul className={attention.isPlaceholderData ? 'rows old' : 'rows'}>
          {attention.data.map((item) => (
            <li key={item.key}>
              <div>
                <strong>{item.title}</strong>
                <p className="soft">
                  {item.value != null &&
                    item.unit &&
                    `${figure(item.value, item.unit, company.currency)}. `}
                  {item.detail}
                </p>
              </div>
              <Action item={item} company={company} scope={scope} />
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
