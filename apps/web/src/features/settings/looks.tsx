import { Panel } from '../../components/basics'
import { preferences, THEMES, usePreferences } from '../../lib/preferences'
import type { Preferences, Theme } from '../../lib/preferences'
import type { Part } from './profile'

const WIDTHS: { side: Preferences['side']; name: string; says: string }[] = [
  { side: null, name: 'As the window allows', says: 'Names in a wide window, symbols in a small one.' },
  { side: 'open', name: 'With names', says: 'Always, except on a phone.' },
  { side: 'narrow', name: 'Only symbols', says: 'More room for the figures.' },
]

/** These hold for one browser, because they are kept nowhere else. */
export function Appearance({ anchor, title }: Part) {
  const { theme, side } = usePreferences()
  return (
    <Panel title={title} anchor={anchor}>
      <div className="panel-body form">
        <fieldset className="kinds">
          <legend className="legend">Look</legend>
          {(Object.entries(THEMES) as [Theme, string][]).map(([key, name]) => (
            <label key={key} className="choice" htmlFor={`look-${key}`}>
              <input
                id={`look-${key}`}
                type="radio"
                name="look"
                checked={theme === key}
                onChange={() => preferences.set({ theme: key })}
              />
              <strong>{name}</strong>
            </label>
          ))}
        </fieldset>
        <fieldset className="kinds">
          <legend className="legend">Menu</legend>
          {WIDTHS.map(({ side: value, name, says }) => (
            <label key={name} className="choice" htmlFor={`menu-${value}`}>
              <input
                id={`menu-${value}`}
                type="radio"
                name="menu"
                checked={side === value}
                onChange={() => preferences.set({ side: value })}
              />
              <strong>{name}</strong>
              <span className="soft">{says}</span>
            </label>
          ))}
        </fieldset>
        <p className="soft">Kept in this browser. Other people and devices keep their own.</p>
      </div>
    </Panel>
  )
}

export function Notifications({ anchor, title }: Part) {
  const { bell } = usePreferences()
  return (
    <Panel title={title} anchor={anchor}>
      <div className="panel-body form">
        <label className="choice" htmlFor="count-notices">
          <input
            id="count-notices"
            type="checkbox"
            checked={bell}
            onChange={(event) => preferences.set({ bell: event.target.checked })}
          />
          <strong>Count new notices on the bell</strong>
          <span className="soft">
            The notices themselves stay under the bell either way. None are sent by email.
          </span>
        </label>
      </div>
    </Panel>
  )
}
