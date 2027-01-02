import type { Figure, Schemas } from '../lib/api'
import { FigureView } from './working'

export type Measure = {
  key: string
  label: string
  value: string | null
  unit?: Figure['unit']
  /** What it was made from, in words. */
  note?: string
  reason?: string
}

type Origin = Schemas['Provenance']

/** A figure that a screen makes from two counts the server sent with their origin. */
export const ownFigure = (measure: Measure, provenance: Origin): Figure => ({
  key: measure.key,
  label: measure.label,
  unit: measure.unit ?? 'ratio',
  currency: null,
  value: measure.value,
  reason: measure.reason ?? null,
  needs_upload: null,
  coverage: null,
  coverage_of: 'revenue',
  provenance,
  comparisons: [],
})

type Props = { measures: Measure[]; provenance: Origin; className?: string }

export function Measures({ measures, provenance, className = '' }: Props) {
  return (
    <div className={`strip ${className}`.trim()}>
      {measures.map((measure) => (
        <FigureView key={measure.key} figure={ownFigure(measure, provenance)} said inside>
          {measure.note && <p className="figure-note">{measure.note}</p>}
        </FigureView>
      ))}
    </div>
  )
}
