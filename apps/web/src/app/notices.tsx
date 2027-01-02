import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bell } from 'lucide-react'
import { AttentionLink } from '../components/attention'
import { ErrorBox, Loading } from '../components/basics'
import { Dropdown } from '../components/dropdown'
import type { Company, Schemas } from '../lib/api'
import { count, figure } from '../lib/format'
import { metrics } from '../lib/metrics'
import { preferences, usePreferences } from '../lib/preferences'
import { readScope } from '../lib/scope'

const A_WHILE = 10 * 60_000
const PERIOD = readScope(new URLSearchParams()).period

/** What the company should look at, from the same rules as the Overview. Which of it
 * somebody has seen is kept in this browser only. */
export function Notices({ company }: { company: Company }) {
  const { bell, seen } = usePreferences()
  const found = useQuery({ ...metrics.attention(company.id, PERIOD), staleTime: A_WHILE })
  const { data } = found
  const known = seen[company.id] ?? []
  const fresh = bell ? (data ?? []).filter(({ key }) => !known.includes(key)).length : 0
  return (
    <Dropdown
      label="Notices"
      says={fresh > 0 ? `Notices, ${count(fresh)} new` : undefined}
      button={
        <>
          <Bell size={18} aria-hidden="true" />
          {fresh > 0 && (
            <span className="bell-count" aria-hidden="true">
              {fresh}
            </span>
          )}
        </>
      }
    >
      {(close) => (
        <>
          <h2>Notices</h2>
          {found.isPending && <Loading shape="rows" />}
          {found.isError && <ErrorBox error={found.error} retry={() => void found.refetch()} />}
          {data?.length === 0 && (
            <p className="soft">Nothing needs your attention in the last 12 months of your data.</p>
          )}
          {data && data.length > 0 && <List items={data} company={company} close={close} />}
        </>
      )}
    </Dropdown>
  )
}

type ListProps = { items: Schemas['AttentionItem'][]; company: Company; close: () => void }

function List({ items, company, close }: ListProps) {
  const keys = JSON.stringify(items.map(({ key }) => key))
  // On screen is seen, also for what arrives while the card is open.
  useEffect(() => {
    const { seen } = preferences.get()
    preferences.set({ seen: { ...seen, [company.id]: JSON.parse(keys) as string[] } })
  }, [company.id, keys])
  return (
    <ul className="notices">
      {items.map((item) => (
        <li key={item.key}>
          <strong>{item.title}</strong>
          <p className="soft">
            {item.value != null &&
              item.unit &&
              `${figure(item.value, item.unit, company.currency)}. `}
            {item.detail}
          </p>
          <AttentionLink item={item} company={company} onClick={close} />
        </li>
      ))}
    </ul>
  )
}
