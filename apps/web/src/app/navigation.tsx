import { useId, useRef, useState } from 'react'
import { Link, NavLink, useNavigation, useSearchParams } from 'react-router'
import { ChevronsUpDown, PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { Brand } from '../components/brand'
import type { Company } from '../lib/api'
import { preferences, useMedia, usePreferences } from '../lib/preferences'
import { keepPeriod } from '../lib/scope'
import { companyPath } from './company'
import { GROUPS } from './screens'

type Props = {
  company: Company
  /** Only the icons. Their names are read out, and shown beside them. */
  narrow?: boolean
  /** Called when a screen was chosen. */
  chosen?: () => void
}

/** The name of an icon that somebody points at or reaches with the keyboard. */
function useNames(narrow: boolean | undefined) {
  const frame = useRef<HTMLDivElement>(null)
  const [named, setNamed] = useState<{ text: string; top: number } | null>(null)
  const show = (text: string) => (event: { currentTarget: HTMLElement }) => {
    if (!narrow) return
    const { top, height } = event.currentTarget.getBoundingClientRect()
    setNamed({ text, top: top + height / 2 - (frame.current?.getBoundingClientRect().top ?? 0) })
  }
  const hide = () => setNamed(null)
  const on = (text: string) => ({
    onMouseEnter: show(text),
    onMouseLeave: hide,
    onFocus: show(text),
    onBlur: hide,
  })
  const tooltip = narrow && named && (
    <p className="side-name" role="tooltip" style={{ top: named.top }}>
      {named.text}
    </p>
  )
  return { frame, on, hide, tooltip }
}

export function Navigation({ company, narrow, chosen }: Props) {
  const [params] = useSearchParams()
  // The screen that was chosen is marked at once, also while it is on its way.
  const { location: next } = useNavigation()
  const { frame, on, hide, tooltip } = useNames(narrow)
  const id = useId()
  return (
    <div className="side-frame" ref={frame}>
      <div className="side-scroll" onScroll={hide}>
        <Link className="side-company" to="/companies" {...on(company.name)} onClick={chosen}>
          <span className="side-letter" aria-hidden="true">
            {[...company.name][0]}
          </span>
          <span className="side-words">
            <strong>{company.name}</strong> <span>Switch company</span>
          </span>
          <ChevronsUpDown size={16} aria-hidden="true" />
        </Link>
        {/* Escape closes the name beside an icon. */}
        {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions */}
        <nav aria-label="Main" onKeyDown={(event) => event.key === 'Escape' && hide()}>
          {GROUPS.map((group) => (
            <div key={group.name} className="side-group">
              <p id={`${id}${group.name}`}>{group.name}</p>
              <ul aria-labelledby={`${id}${group.name}`}>
                {group.screens.map(({ path, name, icon: Icon, period }) => (
                  <li key={name}>
                    <NavLink
                      className={({ isActive, isPending }) =>
                        (next ? isPending : isActive) ? 'active' : undefined
                      }
                      end={path === ''}
                      to={companyPath(company, path) + (period ? keepPeriod(params) : '')}
                      {...on(name)}
                      onClick={chosen}
                    >
                      <Icon size={18} aria-hidden="true" />
                      <span className="side-words">{name}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      </div>
      {tooltip}
    </div>
  )
}

/** The menu at the side. Without a choice it is narrow where the window is. */
export function Side({ company }: { company: Company }) {
  const { side } = usePreferences()
  const small = useMedia('(max-width: 80rem)')
  const narrow = side ? side === 'narrow' : small
  const Icon = narrow ? PanelLeftOpen : PanelLeftClose
  const says = narrow ? 'Make the menu wide' : 'Make the menu narrow'
  return (
    <div className={narrow ? 'side side-narrow' : 'side'}>
      <div className="side-head">
        <Brand />
        <button
          type="button"
          className="icon-button"
          aria-label={says}
          title={says}
          onClick={() => preferences.set({ side: narrow ? 'open' : 'narrow' })}
        >
          <Icon size={18} aria-hidden="true" />
        </button>
      </div>
      <Navigation company={company} narrow={narrow} />
    </div>
  )
}
