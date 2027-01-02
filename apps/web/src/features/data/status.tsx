import { CircleAlert, CircleCheck, CircleDashed, CircleHelp, LoaderCircle, Undo2 } from 'lucide-react'
import type { Upload } from '../../lib/api'

const STATUS = {
  draft: { word: 'Not checked yet', icon: CircleDashed, look: '' },
  checking: { word: 'Checking', icon: LoaderCircle, look: '' },
  needs_answer: { word: 'Needs an answer', icon: CircleHelp, look: '' },
  ready: { word: 'Ready to import', icon: CircleDashed, look: '' },
  committing: { word: 'Importing', icon: LoaderCircle, look: '' },
  committed: { word: 'Imported', icon: CircleCheck, look: 'status-good' },
  failed: { word: 'Failed', icon: CircleAlert, look: 'status-bad' },
  undone: { word: 'Undone', icon: Undo2, look: '' },
} as const

export function Status({ value }: { value: Upload['status'] }) {
  const { word, icon: Icon, look } = STATUS[value]
  return (
    <span className={`status ${look}`}>
      <Icon size={16} aria-hidden="true" />
      {word}
    </span>
  )
}
