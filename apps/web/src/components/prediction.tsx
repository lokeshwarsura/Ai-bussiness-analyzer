import { Telescope } from 'lucide-react'

/** Beside everything that a model expects, so that nobody takes it for a fact. */
export const PredictionMark = () => (
  <span className="mark mark-prediction">
    <Telescope size={14} aria-hidden="true" />
    Prediction
  </span>
)
