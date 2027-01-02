import { useState } from 'react'
import type { ReactNode } from 'react'
import { Button, Panel } from './basics'

type Props = {
  title: string
  aside?: ReactNode
  /** What is drawn, in a sentence. */
  says?: ReactNode
  chart?: ReactNode
  /** The same figures in rows, for whoever wants to read or copy them. */
  table?: ReactNode
  old?: boolean
  /** Why there is no chart: it is on its way, it failed, or there is nothing to draw. */
  children?: ReactNode
}

/** A chart that can also be read as a table. */
export function ChartPanel({ title, aside, says, chart, table, old, children }: Props) {
  const [asTable, setAsTable] = useState(false)
  if (!chart) {
    return (
      <Panel title={title} aside={aside}>
        {children}
      </Panel>
    )
  }
  return (
    <Panel
      title={title}
      aside={
        <div className="panel-tools">
          {aside}
          <Button look="quiet" onClick={() => setAsTable(!asTable)}>
            {asTable ? 'Show as chart' : 'Show as table'}
          </Button>
        </div>
      }
    >
      <div className={old ? 'panel-body trend old' : 'panel-body trend'}>
        {says && <p className="soft">{says}</p>}
        {asTable ? <div className="table-wrap table-tall">{table}</div> : chart}
      </div>
    </Panel>
  )
}
