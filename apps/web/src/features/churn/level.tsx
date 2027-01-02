import { CircleAlert, CircleCheck, TriangleAlert } from 'lucide-react'
import type { Schemas } from '../../lib/api'
import { percent } from '../../lib/format'

type Levels = Schemas['RiskLevel'][]
export type Level = Schemas['RiskLevel']['level']

export const LEVELS: Record<Level, string> = { high: 'High', medium: 'Medium', low: 'Low' }

const ICONS = { high: TriangleAlert, medium: CircleAlert, low: CircleCheck }

export function LevelMark({ level }: { level: Level }) {
  const Icon = ICONS[level]
  return (
    <span className={`priority level-${level}`}>
      <Icon size={14} aria-hidden="true" />
      {LEVELS[level]}
    </span>
  )
}

/** The levels come with the lowest chance of each, the highest level first. */
export const levelOf = (chance: string, levels: Levels) =>
  levels.find((item) => Number(chance) >= Number(item.at_least))?.level

/** The chances of a level in words, such as "20% to 50%". */
export function chances(levels: Levels, index: number) {
  const least = percent(levels[index]!.at_least, 0)
  const above = levels[index - 1]
  if (!above) return `${least} or more`
  const most = percent(above.at_least, 0)
  return Number(levels[index]!.at_least) === 0 ? `Below ${most}` : `${least} to ${most}`
}
