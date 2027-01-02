import { useState } from 'react'
import { Link, useLocation } from 'react-router'
import { LogOut, Menu, Moon, Sun, UserRound } from 'lucide-react'
import { Button, Dialog } from '../components/basics'
import { Dropdown } from '../components/dropdown'
import type { Company } from '../lib/api'
import { preferences, useLook } from '../lib/preferences'
import { auth } from '../lib/session'
import { companyPath, ROLES } from './company'
import { Navigation } from './navigation'
import { Notices } from './notices'
import { whereIs } from './screens'
import { SearchBox } from './search'
import { useSession } from './session'

export function TopBar({ company }: { company: Company }) {
  const [menu, setMenu] = useState(false)
  return (
    <header className="top">
      <button
        type="button"
        className="icon-button top-menu"
        aria-label="Open the menu"
        onClick={() => setMenu(true)}
      >
        <Menu size={20} aria-hidden="true" />
      </button>
      {menu && (
        <Dialog title="Menu" look="menu" close={() => setMenu(false)}>
          <Navigation company={company} chosen={() => setMenu(false)} />
        </Dialog>
      )}
      <Here company={company} />
      <div className="top-tools">
        <SearchBox company={company} />
        <Look />
        <Notices company={company} />
        <Account company={company} />
      </div>
    </header>
  )
}

function Here({ company }: { company: Company }) {
  const { pathname } = useLocation()
  const { screen, below } = whereIs(pathname.slice(companyPath(company).length))
  return (
    <nav className="here" aria-label="Where you are">
      <ol>
        <li className="here-company">
          <Link to={companyPath(company)}>{company.name}</Link>
        </li>
        <li>
          {below ? (
            <Link to={companyPath(company, screen.path)}>{screen.name}</Link>
          ) : (
            <span aria-current="page">{screen.name}</span>
          )}
        </li>
        {below && (
          <li>
            <span aria-current="page">{below}</span>
          </li>
        )}
      </ol>
    </nav>
  )
}

export function Look() {
  const shown = useLook()
  const other = shown === 'dark' ? 'light' : 'dark'
  const Icon = other === 'light' ? Sun : Moon
  return (
    <button
      type="button"
      className="icon-button top-look"
      aria-label={`Use the ${other} look`}
      title={`Use the ${other} look`}
      onClick={() => preferences.set({ theme: other })}
    >
      <Icon size={18} aria-hidden="true" />
    </button>
  )
}

function Account({ company }: { company: Company }) {
  const email = useSession()?.user.email ?? ''
  return (
    <Dropdown
      label="Your account"
      className="top-account"
      button={
        <span className="letter" aria-hidden="true">
          {[...email][0]?.toUpperCase() ?? <UserRound size={18} />}
        </span>
      }
    >
      {(close) => (
        <>
          <p className="account-who">
            <strong>{email}</strong>
            <span className="soft">
              {ROLES[company.role].name} of {company.name}
            </span>
          </p>
          <ul className="account-links">
            <li>
              <Link to={companyPath(company, '/settings')} onClick={close}>
                Settings
              </Link>
            </li>
            <li>
              <Link to="/companies">Switch company</Link>
            </li>
            <li>
              <Link to={companyPath(company, '/help')} onClick={close}>
                Help & Support
              </Link>
            </li>
          </ul>
          <Button look="quiet" onClick={() => void auth.signOut({ scope: 'local' })}>
            <LogOut size={16} aria-hidden="true" />
            Sign out
          </Button>
        </>
      )}
    </Dropdown>
  )
}
