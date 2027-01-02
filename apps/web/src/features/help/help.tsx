import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { screenName } from '../../app/screens'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import { PredictionMark } from '../../components/prediction'
import type { Schemas } from '../../lib/api'
import { listed } from '../../lib/format'
import { datasets as everyFile } from '../../lib/uploads'

const STEPS = [
  {
    name: 'Add your sales file',
    says: 'An Excel or CSV file as your shop or accounts give it. Nothing has to be renamed first.',
  },
  {
    name: 'Check what was recognised',
    says: 'Each column shows what it was taken for, with examples. Change what is wrong, and answer what could not be decided.',
  },
  {
    name: 'Look at the preview and import',
    says: 'You see how many rows will be used, and why others will not. An import can be undone.',
  },
  {
    name: 'Read the Overview',
    says: 'Then add products with their costs, subscriptions, reviews or advertising to see more.',
  },
]

const ANSWERS = [
  {
    asked: 'Where does a figure come from?',
    answer:
      'Press a figure that is underlined. It opens with its definition, its dates, how many records were used, which were left out and why, and the files they are from.',
  },
  {
    asked: 'Why does it say “Not available”?',
    answer:
      'Something it needs is missing from your files. The text beside it names what to add. No figure is ever filled in with a guess.',
  },
  {
    asked: 'Why is a figure different from my own report?',
    answer:
      'Open the figure and compare its definition and its dates first. Returns, tax and cancelled orders are the usual reasons. Then look at the rows that were left out in the file’s import.',
  },
  {
    asked: 'I imported the wrong file. What now?',
    answer: 'Open the file under Dataset Management and undo its import. Every figure follows.',
  },
  {
    asked: 'Who can see our data?',
    answer:
      'Only people an owner invited to this company. Owners find them under Settings, with a list of what was done. If an owner turned on the AI, its provider gets totals and names too. The AI Assistant lists them under “What is sent”.',
  },
  {
    asked: 'Does the AI work out my figures?',
    answer:
      'No. The app works them out, and the AI writes the words around them. A sentence with a number that is not from your data is not shown. The words can still be wrong, so check them before you rely on them.',
  },
]

const KEYS = [
  { keys: 'Ctrl K', does: 'Search screens, customers, products and orders' },
  { keys: '← →', does: 'Move through a chart once it has the focus' },
  { keys: 'Home End', does: 'Go to the start or the end of a chart' },
  { keys: 'Esc', does: 'Close what is open' },
  { keys: 'Tab', does: 'Go to the next control. The first one on every page skips the menu' },
]

export function Help() {
  const company = useCompany()
  return (
    <Page
      title="Help & Support"
      lead={<p>How to get from your files to figures you can rely on.</p>}
    >
      <Panel
        title="First steps"
        aside={
          canImport(company) && (
            <Link className="button button-main" to={companyPath(company, '/data/new?dataset=sales')}>
              Add sales
            </Link>
          )
        }
      >
        <ol className="first-steps">
          {STEPS.map(({ name, says }) => (
            <li key={name}>
              <strong>{name}</strong>
              <p className="soft">{says}</p>
            </li>
          ))}
        </ol>
      </Panel>
      <Files />
      <Panel title="Questions people ask">
        <div className="answers">
          {ANSWERS.map(({ asked, answer }) => (
            <details key={asked}>
              <summary>{asked}</summary>
              <p>{answer}</p>
            </details>
          ))}
          <details>
            <summary>What is a prediction here?</summary>
            <p>
              Anything marked <PredictionMark /> is an estimate from your own past, not something
              that happened. Each was tested, and{' '}
              <Link to={companyPath(company, '/models')}>{screenName('/models')}</Link> shows how
              right it was.
            </p>
          </details>
        </div>
      </Panel>
      <Panel title="Keys">
        <dl className="listing">
          {KEYS.map(({ keys, does }) => (
            <div key={keys}>
              <dt>
                {keys.split(' ').map((key) => (
                  <kbd key={key}>{key}</kbd>
                ))}
              </dt>
              <dd>{does}</dd>
            </div>
          ))}
        </dl>
      </Panel>
      <Panel title="When something does not work">
        <p className="panel-body">
          Try again first: what you imported is safe on the server. If it stays, tell an owner of
          your company what you pressed and what it said. There is no support desk behind this
          product.
        </p>
      </Panel>
    </Page>
  )
}

function Files() {
  const datasets = useQuery(everyFile)
  return (
    <Panel title="What each file unlocks">
      {datasets.isPending && <Loading shape="rows" lines={6} />}
      {datasets.isError && (
        <ErrorBox error={datasets.error} retry={() => void datasets.refetch()} />
      )}
      {datasets.data && (
        <ul className="rows">
          {datasets.data.map((file) => (
            <FileRow key={file.key} file={file} />
          ))}
        </ul>
      )}
    </Panel>
  )
}

function FileRow({ file }: { file: Schemas['DatasetOut'] }) {
  const company = useCompany()
  const needed = file.fields.filter((field) => field.required).map((field) => field.label)
  return (
    <li className="unlocking">
      <div className="file-row">
        <strong>{file.label}</strong>
        <p className="soft">{file.description}</p>
        {needed.length > 0 && <p className="soft">Needs {listed(needed)}.</p>}
      </div>
      <ul className="unlocks">
        {file.unlocks.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
      {canImport(company) && (
        <Link to={companyPath(company, `/data/new?dataset=${file.key}`)}>
          Add {file.label.toLowerCase()}
        </Link>
      )}
    </li>
  )
}
