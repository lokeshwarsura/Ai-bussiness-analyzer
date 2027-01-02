import { CircleAlert, Info, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router'
import { CATEGORIES, PRIORITIES } from './find'
import type { Insight, Priority } from './find'

const ICONS = { high: TriangleAlert, medium: CircleAlert, low: Info }

export function PriorityMark({ value }: { value: Priority }) {
  const Icon = ICONS[value]
  return (
    <span className={`priority priority-${value}`}>
      <Icon size={14} aria-hidden="true" />
      {PRIORITIES[value].name}
      <span className="visually-hidden"> priority</span>
    </span>
  )
}

type ItemProps = {
  insight: Insight
  /** With its figures and what to do. Otherwise only what it says. */
  full?: boolean
}

export function InsightItem({ insight, full }: ItemProps) {
  const { category, priority, title, text, evidence, advice, link } = insight
  return (
    <li className={full ? 'insight insight-full' : 'insight'}>
      <p className="insight-marks">
        <PriorityMark value={priority} />
        <span className="soft">{CATEGORIES[category]}</span>
      </p>
      <div className="insight-words">
        <h3>{title}</h3>
        <p className="soft">{text}</p>
      </div>
      {full && evidence.length > 0 && (
        <dl className="insight-evidence">
          {evidence.map((item) => (
            <div key={item.label}>
              <dt>{item.label}</dt>
              <dd>{item.value}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className="insight-advice">
        {full && <p>{advice}</p>}
        {link && <Link to={link.to}>{link.text}</Link>}
      </div>
    </li>
  )
}
