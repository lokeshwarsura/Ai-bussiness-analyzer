import { Button, Field, Panel, Problem } from '../../components/basics'
import type { Dataset, Schemas, UploadDetail } from '../../lib/api'

type LayoutIn = Schemas['LayoutIn']
type Props = {
  upload: UploadDetail
  kinds: Dataset[]
  busy: boolean
  change: (layout: LayoutIn) => void
}

/** What the file contains and where its table starts. A change matches the
    columns again. */
export function Contents({ upload, kinds, busy, change }: Props) {
  return (
    <>
      {upload.dataset && (
        <Field label="The file contains">
          {(field) => (
            <select
              {...field}
              value={upload.dataset ?? ''}
              disabled={busy}
              onChange={(event) => change({ dataset: event.target.value })}
            >
              {kinds.map((kind) => (
                <option key={kind.key} value={kind.key}>
                  {kind.label}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
      {upload.sheets.length > 1 && (
        <Field label="Sheet">
          {(field) => (
            <select
              {...field}
              value={upload.sheet ?? ''}
              disabled={busy}
              onChange={(event) => change({ sheet: event.target.value })}
            >
              {upload.sheets.map((sheet) => (
                <option key={sheet}>{sheet}</option>
              ))}
            </select>
          )}
        </Field>
      )}
      <Field label="Column names are in">
        {(field) => (
          <select
            {...field}
            value={upload.heading_row}
            disabled={busy}
            onChange={(event) => change({ heading_row: Number(event.target.value) })}
          >
            {upload.top_rows.map(({ row, text }) => (
              <option key={row} value={row}>
                Row {row}: {text}
              </option>
            ))}
          </select>
        )}
      </Field>
    </>
  )
}

const list = (names: string[]) => names.join(' or ')

type UnknownProps = Props & { problem?: string; children: React.ReactNode }

/** Asks what a file contains when the app cannot tell. */
export function Unknown({ upload, kinds, busy, change, problem, children }: UnknownProps) {
  const label = (key: string) => kinds.find((kind) => kind.key === key)?.label ?? key
  const possible = upload.guesses.filter((guess) => guess.fits)
  const shown = possible.length > 0 ? possible : upload.guesses
  return (
    <>
      <div className="notice notice-warn">
        <p>
          {possible.length > 0
            ? `This could be ${list(possible.map(({ dataset }) => label(dataset).toLowerCase()))}.`
            : 'We do not recognise this file. Nothing was imported. If it is one of the types below, choose it and match the columns yourself.'}
        </p>
      </div>
      <Panel title="What does this file contain?">
        <ul className="rows">
          {shown.map((guess) => (
            <li key={guess.dataset}>
              <div>
                <strong>{label(guess.dataset)}</strong>
                <p>{kinds.find((kind) => kind.key === guess.dataset)?.description}</p>
                {guess.missing.length > 0 && (
                  <p className="soft">Not found: {guess.missing.join(', ')}.</p>
                )}
              </div>
              <Button busy={busy} onClick={() => change({ dataset: guess.dataset })}>
                It contains {label(guess.dataset).toLowerCase()}
              </Button>
            </li>
          ))}
        </ul>
      </Panel>
      <Panel title="The start of your file">
        <div className="panel-body short-fields">
          <Contents upload={upload} kinds={kinds} busy={busy} change={change} />
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {upload.columns.map((column) => (
                  <th key={column} scope="col">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {upload.sample.map((row, at) => (
                <tr key={at}>
                  {row.map((cell, column) => (
                    <td key={column}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      {problem && <Problem>{problem}</Problem>}
      <div className="form-actions">{children}</div>
    </>
  )
}
