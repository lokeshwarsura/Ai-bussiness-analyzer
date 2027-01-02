import { CircleHelp, Frown, Meh, Smile } from 'lucide-react'
import type { Mood } from '../../lib/analyses'
import { MOODS } from '../../lib/analyses'

/** The colour of each in the charts, and its sign. */
export const LOOKS = {
  happy: { icon: Smile, colour: '--level-low' },
  mixed: { icon: Meh, colour: '--level-medium' },
  unhappy: { icon: Frown, colour: '--level-high' },
  not_judged: { icon: CircleHelp, colour: '--edge' },
} as const

export function MoodMark({ mood }: { mood: Mood }) {
  const Icon = LOOKS[mood].icon
  return (
    <span className={`priority mood-${mood}`}>
      <Icon size={14} aria-hidden="true" />
      {MOODS[mood]}
    </span>
  )
}
