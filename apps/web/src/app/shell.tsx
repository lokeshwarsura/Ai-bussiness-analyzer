import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Link,
  NavLink,
  Outlet,
  ScrollRestoration,
  useLocation,
  useParams,
  useSearchParams,
} from 'react-router'
import {
  FileSpreadsheet,
  LayoutDashboard,
  LogOut,
  Package,
  ReceiptText,
  Settings,
  Users,
} from 'lucide-react'
import { Button, Empty, ErrorBox, Loading } from '../components/basics'
import { keepPeriod } from '../lib/scope'
import { auth } from '../lib/session'
import { CompanyContext, companyPath, meQuery } from './company'
import { useSession } from './session'

const SCREENS = [
  { path: '', name: 'Overview', icon: LayoutDashboard, period: true },
  { path: '/sales', name: 'Sales', icon: ReceiptText, period: true },
  { path: '/customers', name: 'Customers', icon: Users, period: true },
  { path: '/products', name: 'Products', icon: Package, period: true },
  { path: '/data', name: 'Data', icon: FileSpreadsheet, period: false },
  { path: '/settings', name: 'Settings', icon: Settings, period: false },
]

export function Shell() {
  const { companyId } = useParams()
  const [params] = useSearchParams()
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
          <div className="side-company">
            <strong>{company.name}</strong>
            <Link to="/companies">Switch company</Link>
          </div>
          <nav aria-label="Main">
            {SCREENS.map(({ path, name, icon: Icon, period }) => (
              <NavLink
                key={name}
                end={path === ''}
                to={companyPath(company, path) + (period ? keepPeriod(params) : '')}
              >
                <Icon size={18} aria-hidden="true" />
                {name}
              </NavLink>
            ))}
          </nav>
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
