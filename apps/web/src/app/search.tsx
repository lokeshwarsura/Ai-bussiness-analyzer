import { useEffect, useId, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { skipToken, useQuery } from '@tanstack/react-query'
import { useNavigate, useSearchParams } from 'react-router'
import { Search } from 'lucide-react'
import { Dialog } from '../components/basics'
import type { Company } from '../lib/api'
import { ApiError } from '../lib/api'
import { customers } from '../lib/customers'
import { longDay, money, orderName } from '../lib/format'
import { metrics } from '../lib/metrics'
import { keepPeriod } from '../lib/scope'
import { companyPath, customerPath } from './company'
import { SCREENS } from './screens'

const EACH = 5
/** Shorter than this, nearly everything would be found. */
const ENOUGH = 2
const PAUSE = 250

type Found = { key: string; name: string; note?: string; to: string }
type Group = { name: string; items: Found[] }

/** The button, and Ctrl K from anywhere. */
export function SearchBox({ company }: { company: Company }) {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const press = (event: globalThis.KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k') return
      // The browser would open its own search.
      event.preventDefault()
      setOpen(true)
    }
    document.addEventListener('keydown', press)
    return () => document.removeEventListener('keydown', press)
  }, [])
  return (
    <>
      <button type="button" className="top-search" onClick={() => setOpen(true)}>
        <Search size={18} aria-hidden="true" />
        <span>Search</span>
        <kbd aria-hidden="true">Ctrl K</kbd>
      </button>
      {open && (
        <Dialog title="Search" look="search" close={() => setOpen(false)}>
          <Finder company={company} close={() => setOpen(false)} />
        </Dialog>
      )}
    </>
  )
}

/** What was typed, once the typing stops. */
function useSettled(text: string) {
  const [settled, setSettled] = useState(text)
  useEffect(() => {
    const wait = setTimeout(() => setSettled(text), PAUSE)
    return () => clearTimeout(wait)
  }, [text])
  return settled
}

const ALL = { preset: 'all' } as const

/** Screens by name, and customers, products and orders in the company's own data. */
function useFound(company: Company, typed: string) {
  const [params] = useSearchParams()
  const settled = useSettled(typed)
  const wanted = settled.length >= ENOUGH
  const people = customers.list(company.id, { ...ALL, search: settled, sort: 'revenue', limit: EACH, offset: 0 })
  const things = metrics.breakdown(company.id, 'product', { ...ALL, search: settled, limit: EACH })
  const order = metrics.order(company.id, settled)
  const asked = [
    useQuery({ ...people, queryFn: wanted ? people.queryFn : skipToken, placeholderData: undefined }),
    useQuery({ ...things, queryFn: wanted ? things.queryFn : skipToken, placeholderData: undefined }),
    useQuery({ ...order, queryFn: wanted ? order.queryFn : skipToken }),
  ] as const
  const [who, what, which] = asked

  const word = typed.toLowerCase()
  const groups: Group[] = [
    {
      name: 'Screens',
      items: SCREENS.filter(({ name }) => name.toLowerCase().includes(word)).map(
        ({ path, name, period }) => ({
          key: name,
          name,
          to: companyPath(company, path) + (period ? keepPeriod(params) : ''),
        }),
      ),
    },
    {
      name: 'Customers',
      items: (who.data?.customers ?? []).map((row) => ({
        key: row.customer_id,
        name: row.customer_id,
        note: `${money(row.revenue, who.data!.currency)} so far`,
        to: customerPath(company, row.customer_id),
      })),
    },
    {
      name: 'Products',
      items: (what.data?.groups ?? []).map((row) => ({
        key: row.key ?? '',
        name: row.name ?? row.key ?? 'Not recorded',
        note: money(row.revenue, what.data!.currency),
        to: companyPath(company, `/sales?period=all&product=${encodeURIComponent(row.key ?? '')}`),
      })),
    },
    {
      name: 'Order',
      items: which.data
        ? [
            {
              key: which.data.order_id,
              name: orderName(which.data.order_id),
              note: longDay(which.data.order_date),
              to: companyPath(
                company,
                `/sales/order?id=${encodeURIComponent(which.data.order_id)}`,
              ),
            },
          ]
        : [],
    },
  ]
  // That there is no such order is an answer, not a fault.
  const failed = asked.find(
    ({ error }) => error && !(error instanceof ApiError && error.status === 404),
  )?.error
  return {
    groups: groups.filter((group) => group.items.length > 0),
    busy: typed !== settled || asked.some((query) => query.isLoading),
    failed,
  }
}

function Finder({ company, close }: { company: Company; close: () => void }) {
  const [text, setText] = useState('')
  const [at, setAt] = useState(0)
  const navigate = useNavigate()
  const id = useId()
  const typed = text.trim()
  const { groups, busy, failed } = useFound(company, typed)
  const all = groups.flatMap((group) => group.items)
  const here = Math.min(at, all.length - 1)
  const optionId = (index: number) => `${id}-${index}`

  function open(item: Found | undefined) {
    if (!item) return
    close()
    void navigate(item.to)
  }

  function press(event: KeyboardEvent) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
    if (event.key === 'Enter') {
      event.preventDefault()
      open(all[here])
    } else if (step && all.length > 0) {
      event.preventDefault()
      const next = (here + step + all.length) % all.length
      setAt(next)
      document.getElementById(optionId(next))?.scrollIntoView({ block: 'nearest' })
    }
  }

  return (
    <div className="finder">
      <input
        type="search"
        role="combobox"
        aria-label="Search"
        aria-expanded={all.length > 0}
        aria-controls={id}
        aria-autocomplete="list"
        aria-activedescendant={all.length > 0 ? optionId(here) : undefined}
        placeholder="A screen, a customer, a product or an order number"
        autoComplete="off"
        maxLength={200}
        // The dialog was opened to type here.
        // eslint-disable-next-line jsx-a11y/no-autofocus
        autoFocus
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setAt(0)
        }}
        onKeyDown={press}
      />
      <div className="finder-list" id={id} role="listbox" aria-label="Found">
        {groups.map((group) => (
          <div key={group.name} role="group" aria-labelledby={`${id}${group.name}`}>
            <p id={`${id}${group.name}`}>{group.name}</p>
            {group.items.map((item) => {
              const index = all.indexOf(item)
              return (
                // The keyboard stays in the field above and chooses from there.
                // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/interactive-supports-focus
                <div
                  key={item.key}
                  id={optionId(index)}
                  role="option"
                  aria-selected={index === here}
                  className="finder-item"
                  onClick={() => open(item)}
                  onMouseMove={() => setAt(index)}
                >
                  <span>{item.name}</span>
                  {item.note && <span className="soft">{item.note}</span>}
                </div>
              )
            })}
          </div>
        ))}
      </div>
      <p className="soft" role="status">
        {failed
          ? `Your data could not be searched. ${failed.message}`
          : busy && typed.length >= ENOUGH
            ? 'Searching your data'
            : typed !== '' && all.length === 0
              ? `Nothing found for “${typed}”.`
              : typed.length < ENOUGH
                ? 'Type at least two letters to search your customers, products and orders too.'
                : ''}
      </p>
    </div>
  )
}
