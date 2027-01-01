import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { Button, ErrorBox, Loading } from '../../components/basics'
import type { Company, Schemas } from '../../lib/api'
import { figure } from '../../lib/format'
import { metrics } from '../../lib/metrics'
import { keepPeriod } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

const SHOWN = 3

type ActionProps = { item: Schemas['AttentionItem']; company: Company; scope: Scope }

function Action({ item, company, scope }: ActionProps) {
  if (item.action === 'open_product') {
    const search = keepPeriod(scope.params, { product: item.product ?? '' })
    return <Link to={companyPath(company, `/sales${search}`)}>See its sales</Link>
  }
  if (item.action === 'open_data') {
    return <Link to={companyPath(company, '/data')}>See your files</Link>
  }
  if (item.action === 'open_upload') {
    return <Link to={companyPath(company, `/data/uploads/${item.upload}`)}>Open the import</Link>
  }
  if (!canImport(company)) return null
  return <Link to={companyPath(company, '/data/new?dataset=products')}>Add products</Link>
}

/** About all sales of the period, also while only some of them are shown. */
export function Attention({ scope }: { scope: Scope }) {
  const company = useCompany()
  const attention = useQuery(metrics.attention(company.id, scope.period))
  const id = useId()
  const [all, setAll] = useState(false)
  const { data } = attention
  return (
    <section className="attention" aria-labelledby={id}>
      <header className="panel-head">
        <h2 id={id}>Needs attention</h2>
      </header>
      {attention.isPending && <Loading shape="rows" />}
      {attention.isError && (
        <ErrorBox error={attention.error} retry={() => void attention.refetch()} />
      )}
      {data?.length === 0 && (
        <p className="panel-body soft">
          Nothing for this period. Loss-making products and gaps in your data would appear here.
        </p>
      )}
      {data && data.length > 0 && (
        <ul className={attention.isPlaceholderData ? 'attention-items old' : 'attention-items'}>
          {(all ? data : data.slice(0, SHOWN)).map((item) => (
            <li key={item.key}>
              <strong>{item.title}</strong>
              <p className="soft">
                {item.value != null &&
                  item.unit &&
                  `${figure(item.value, item.unit, company.currency)}. `}
                {item.detail}
              </p>
              <Action item={item} company={company} scope={scope} />
            </li>
          ))}
        </ul>
      )}
      {data && data.length > SHOWN && (
        <div className="panel-body">
          <Button look="quiet" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? `Show the first ${SHOWN}` : `Show all ${data.length}`}
          </Button>
        </div>
      )}
    </section>
  )
}
