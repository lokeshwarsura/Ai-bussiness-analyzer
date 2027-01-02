import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, Outlet, ScrollRestoration, useLocation, useParams } from 'react-router'
import { Empty, ErrorBox, Loading } from '../components/basics'
import { CompanyContext, meQuery } from './company'
import { Side } from './navigation'
import { TopBar } from './top-bar'

export function Shell() {
  const { companyId } = useParams()
  const { pathname } = useLocation()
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
        <Side company={company} />
        <div className="content">
          <TopBar company={company} />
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
