import { useId } from 'react'
import type { Schemas, UploadDetail } from '../../lib/api'

// Column names never start with a space, so this cannot be one.
const TYPED = ' typed'

type Props = {
  field: Schemas['FieldOut']
  required: boolean
  note: string | false
  upload: UploadDetail
  column: string
  /** The value for every row, once the person chose to type one. */
  typed: string | undefined
  choose: (column: string) => void
  type: (value: string) => void
}

/** Which column holds one field, or the value that all rows share. */
export function Match({ field, required, note, upload, column, typed, choose, type }: Props) {
  const id = useId()
  return (
    <div className="match">
      <div>
        <label htmlFor={id}>
          {field.label}
          {note && <span className="field-optional"> ({note})</span>}
        </label>
        {field.help && (
          <p className="field-hint" id={`${id}-help`}>
            {field.help}
          </p>
        )}
      </div>
      <select
        id={id}
        value={typed === undefined ? column : TYPED}
        required={required}
        aria-describedby={`${field.help ? `${id}-help ` : ''}${id}-sample`}
        onChange={(event) => (event.target.value === TYPED ? type('') : choose(event.target.value))}
      >
        <option value="">Not in this file</option>
        {field.one_value && <option value={TYPED}>The same for every row</option>}
        {upload.columns.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      {typed === undefined ? (
        <p className="match-sample" id={`${id}-sample`}>
          <Sample upload={upload} field={field.key} column={column} />
        </p>
      ) : (
        <input
          id={`${id}-sample`}
          aria-label={`${field.label} for every row`}
          required
          maxLength={200}
          autoComplete="off"
          inputMode={field.key === 'quantity' ? 'decimal' : 'text'}
          placeholder={field.label}
          value={typed}
          onChange={(event) => type(event.target.value)}
        />
      )}
    </div>
  )
}

function Sample({ upload, field, column }: { upload: UploadDetail; field: string; column: string }) {
  if (!column) {
    const possible = upload.unclear[field]
    if (!possible) return null
    return (
      <strong className="match-unclear">
        {possible.join(' or ')}? Please choose.
      </strong>
    )
  }
  const position = upload.columns.indexOf(column)
  const samples = upload.sample.map((row) => row[position]).filter(Boolean)
  return samples.length > 0 ? `Such as ${samples.slice(0, 3).join(', ')}` : 'Empty in the first rows'
}
