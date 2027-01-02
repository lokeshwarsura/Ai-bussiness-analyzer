import { useContext } from 'react'
import { Link } from 'react-router'
import { LoaderCircle } from 'lucide-react'
import { companyPath, useCompany } from '../../app/company'
import { screenName } from '../../app/screens'
import { Button, Panel } from '../../components/basics'
import { WorkingContext } from '../../components/working'
import { range } from '../../lib/format'
import { inDates } from '../../lib/scope'
import type { Question, Reply } from '../../lib/assistant'

type Paragraph = Reply['paragraphs'][number]
type Source = Reply['sources'][number]

type QuestionProps = {
  question: Question
  /** Left out when no question can be asked now. */
  again?: () => void
  /** Focus moves here, because the button that asked is gone. */
  arrive: boolean
}

export function QuestionPanel({ question, again, arrive }: QuestionProps) {
  const { status, answer, failure } = question
  return (
    <Panel title={question.question} arrive={arrive}>
      <div className="panel-body answer">
        {status === 'waiting' && (
          <p className="status">
            <LoaderCircle size={16} aria-hidden="true" />
            Looking up your figures. This can take a minute.
          </p>
        )}
        {status === 'answered' && answer && <Text answer={answer} />}
        {status === 'rejected' && (
          <p>
            The model wrote a figure that did not come from your data, so its answer is not shown.
            {answer && answer.sources.length > 0 && ' The screens below have what it looked up.'}
          </p>
        )}
        {status === 'failed' && <p>{failure}</p>}
        {answer && status !== 'waiting' && <Sources sources={answer.sources} />}
        {(status === 'rejected' || status === 'failed') && again && (
          <div>
            <Button onClick={again}>
              Ask again<span className="visually-hidden">: {question.question}</span>
            </Button>
          </div>
        )}
      </div>
    </Panel>
  )
}

/** Items that follow each other are one list. */
function blocks(paragraphs: Paragraph[]) {
  const found: Paragraph[][] = []
  for (const paragraph of paragraphs) {
    const last = found.at(-1)
    if (paragraph.kind === 'item' && last?.[0]?.kind === 'item') last.push(paragraph)
    else found.push([paragraph])
  }
  return found
}

export function Text({ answer }: { answer: Reply }) {
  return blocks(answer.paragraphs).map((block, index) =>
    block[0]?.kind === 'heading' ? (
      <h3 key={index}>
        <Parts parts={block[0].parts} figures={answer.figures} />
      </h3>
    ) : block[0]?.kind === 'item' ? (
      <ul key={index}>
        {block.map((item, place) => (
          <li key={place}>
            <Parts parts={item.parts} figures={answer.figures} />
          </li>
        ))}
      </ul>
    ) : (
      <p key={index}>
        <Parts parts={block[0]?.parts ?? []} figures={answer.figures} />
      </p>
    ),
  )
}

type PartsProps = { parts: Paragraph['parts']; figures: Reply['figures'] }

/** Every figure in an answer explains itself, as it does on the other screens. */
function Parts({ parts, figures }: PartsProps) {
  const { open } = useContext(WorkingContext)
  return parts.map((part, index) => {
    const figure = part.figure == null ? undefined : figures[part.figure]
    if (!figure) return part.text
    return (
      <button
        key={index}
        type="button"
        className="figure-inline"
        title={figure.label}
        aria-label={`${figure.text}, ${figure.label}, see how this was worked out`}
        onClick={() => open(figure)}
      >
        {figure.text}
      </button>
    )
  })
}

export function Sources({ sources }: { sources: Source[] }) {
  const company = useCompany()
  if (sources.length === 0) return <p className="soft">Nothing was looked up for this.</p>
  return (
    <ul className="sources" aria-label="Looked up for this answer">
      {sources.map(({ title, screen, period, only }, index) => {
        const dates = period && range(period.start, period.end)
        const limits = only.length > 0 && `only ${only.map((item) => item.name).join(', ')}`
        const search = period
          ? inDates(period, Object.fromEntries(only.map((item) => [item.kind, item.key])))
          : ''
        return (
          <li key={index}>
            {[title, dates, limits].filter(Boolean).join(', ')}{' '}
            <Link to={companyPath(company, `/${screen}${search}`)}>
              Open in {screenName(`/${screen}`)}
              <span className="visually-hidden">: {title}</span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
