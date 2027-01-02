import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Link,
  NavLink,
  Outlet,
  ScrollRestoration,
  useLocation,
  useNavigation,
  useParams,
  useSearchParams,
} from 'react-router'
import {
  ChartLine,
  ChevronsUpDown,
  Ellipsis,
  FileSpreadsheet,
  FileText,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Megaphone,
  MessageCircleQuestionMark,
  Package,
  ReceiptText,
  Settings,
  Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Button, Empty, ErrorBox, Loading } from '../components/basics'
import { Brand } from '../components/brand'
import { keepPeriod } from '../lib/scope'
import { auth } from '../lib/session'
import type { Company } from '../lib/api'
import { CompanyContext, companyPath, meQuery } from './company'
import { useSession } from './session'

type Screen = {
  path: string
  name: string
  icon: LucideIcon
  period: boolean
  gap?: boolean
}

/** `gap` starts a new group: what happened, what to do, and the company's own
 * files and settings. */
const SCREENS: Screen[] = [
  { path: '', name: 'Overview', icon: LayoutDashboard, period: true },
  { path: '/sales', name: 'Sales', icon: ReceiptText, period: true },
  { path: '/customers', name: 'Customers', icon: Users, period: true },
  { path: '/products', name: 'Products', icon: Package, period: true },
  { path: '/marketing', name: 'Marketing', icon: Megaphone, period: true },
  { path: '/forecast', name: 'Forecast', icon: ChartLine, period: true, gap: true },
  { path: '/actions', name: 'Actions', icon: ListChecks, period: true },
  { path: '/assistant', name: 'Assistant', icon: MessageCircleQuestionMark, period: false },
  { path: '/reports', name: 'Reports', icon: FileText, period: true },
  { path: '/data', name: 'Data', icon: FileSpreadsheet, period: false, gap: true },
  { path: '/settings', name: 'Settings', icon: Settings, period: false },
]
/** How many of them fit in the bar at the bottom of a phone. */
const IN_BAR = 4

function Navigation({ company }: { company: Company }) {
  const [params] = useSearchParams()
  const here = useLocation()
  // The screen that was chosen is marked at once, also while it is on its way.
  const { location: next } = useNavigation()
  const { pathname } = next ?? here
  const [open, setOpen] = useState(false)
  const more = useRef<HTMLButtonElement>(null)
  const link = ({ path, name, icon: Icon, period, gap }: Screen, rest: boolean) => (
    <NavLink
      key={name}
      className={({ isActive, isPending }) =>
        [(next ? isPending : isActive) && 'active', rest && 'nav-rest', gap && 'nav-gap']
          .filter(Boolean)
          .join(' ')
      }
      end={path === ''}
      to={companyPath(company, path) + (period ? keepPeriod(params) : '')}
      onClick={() => setOpen(false)}
    >
      <Icon size={18} aria-hidden="true" />
      {name}
    </NavLink>
  )
  const others = SCREENS.slice(IN_BAR)
  const inOthers = others.some(({ path }) => pathname.startsWith(companyPath(company, path)))
  return (
    // Escape closes what the button opened, from anywhere in it.
    // eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
    <nav
      aria-label="Main"
      className={open ? 'nav-open' : undefined}
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || !open) return
        setOpen(false)
        more.current?.focus()
      }}
    >
      {SCREENS.slice(0, IN_BAR).map((screen) => link(screen, false))}
      <button
        ref={more}
        type="button"
        className={inOthers ? 'nav-more active' : 'nav-more'}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <Ellipsis size={18} aria-hidden="true" />
        More
      </button>
      {others.map((screen) => link(screen, true))}
    </nav>
  )
}

export function Shell() {
  const { companyId } = useParams()
  const { pathname } = useLocation()
  const session = useSession()
  const me = useQuery(meQuery)
  const main = useRef<HTMLElement>(null)
  const last = useRef(pathname)

  // A new screen: move focus to it, as a page load would.
  useEffect(() => {
    if (last.current !== pathname) main.current?.focus({ preventScroll: true })
    last.current = pathname
  }, [pathname])

  if (me.isPending) return <Loading label="Opening your company" />
  if (me.isError) {
    return (
      <main className="alone">
        <ErrorBox error={me.error} retry={() => void me.refetch()} />
      </main>
    )
  }
  const company = me.data.companies.find((item) => item.id === companyId)
  if (!company) {
    return (
      <main className="alone">
        <Empty title="You cannot open this company">
          <p>It was deleted, or you are not a member of it.</p>
          <Link className="button button-main" to="/companies">
            See your companies
          </Link>
        </Empty>
      </main>
    )
  }

  return (
    // The key drops every open screen when the company changes, so one
    // company's figures can never stay on screen under another's name.
    <CompanyContext value={company} key={company.id}>
      <div className="shell">
        <a className="skip" href="#content">
          Skip to content
        </a>
        <header className="side">
          <Brand />
          <Link className="side-company" to="/companies">
            <strong>{company.name}</strong> <span>Switch company</span>
            <ChevronsUpDown size={16} aria-hidden="true" />
          </Link>
          <Navigation company={company} />
          <div className="side-foot">
            <span className="side-email">{session?.user.email}</span>
            <Button look="quiet" onClick={() => void auth.signOut({ scope: 'local' })}>
              <LogOut size={16} aria-hidden="true" />
              Sign out
            </Button>
          </div>
        </header>
        <div className="content">
          {company.is_demo && (
            <p className="demo">
              <strong>Demo company.</strong> Every figure and file here is invented.
            </p>
          )}
          <main id="content" ref={main} tabIndex={-1}>
            <Outlet />
          </main>
        </div>
      </div>
      <ScrollRestoration />
    </CompanyContext>
  )
}
