import { Button, Empty, Field } from '../../components/basics'
import { count } from '../../lib/format'
import type { Scope } from '../../lib/scope'
import { CATEGORIES, PRIORITIES } from './find'
import type { Category, Priority } from './find'

type Sorted = { category: Category; priority: Priority }

const known = <Name extends string>(names: Record<Name, unknown>, name: string | null) =>
  name !== null && name in names ? (name as Name) : null

/** What is left of a list after the two filters. They stand in the address, so a
 * filtered list can be sent to somebody. */
export function sift<Item extends Sorted>({ params }: Scope, items: Item[]) {
  const about = known(CATEGORIES, params.get('about'))
  const priority = known(PRIORITIES, params.get('priority'))
  return items.filter(
    (item) => (!about || item.category === about) && (!priority || item.priority === priority),
  )
}

export function Sift({ scope, items }: { scope: Scope; items: Sorted[] }) {
  const about = known(CATEGORIES, scope.params.get('about'))
  const priority = known(PRIORITIES, scope.params.get('priority'))
  const inCategory = items.filter((item) => !about || item.category === about)
  const levels = Object.entries(PRIORITIES) as [Priority, { name: string }][]
  return (
    <div className="sift">
      <div className="choices" role="group" aria-label="Priority">
        <button
          type="button"
          aria-pressed={priority === null}
          onClick={() => scope.change({ priority: null })}
        >
          All {count(inCategory.length)}
        </button>
        {levels.map(([key, { name }]) => (
          <button
            key={key}
            type="button"
            aria-pressed={priority === key}
            onClick={() => scope.change({ priority: key })}
          >
            {name} {count(inCategory.filter((item) => item.priority === key).length)}
          </button>
        ))}
      </div>
      <Field label="About">
        {(field) => (
          <select
            {...field}
            value={about ?? ''}
            onChange={(event) => scope.change({ about: event.target.value || null })}
          >
            <option value="">Everything</option>
            {Object.entries(CATEGORIES).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        )}
      </Field>
    </div>
  )
}

/** When the filters leave nothing, although there is something. */
export function SiftedOut({ scope }: { scope: Scope }) {
  return (
    <Empty title="Nothing fits these filters">
      <Button onClick={() => scope.change({ about: null, priority: null })}>Show all</Button>
    </Empty>
  )
}
