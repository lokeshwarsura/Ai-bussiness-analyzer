import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { Page } from '../../components/page'
import type { Schemas } from '../../lib/api'
import { count, moment, percent, plural, range } from '../../lib/format'
import { datasets, uploads } from '../../lib/uploads'
import { Status } from './status'
import { UploadBox } from './upload-box'

export function Data() {
  const company = useCompany()
  return (
    <Page
      title="Dataset Management"
      lead={
        <p>
          The files behind every figure. Each import can be undone, and every figure follows.
        </p>
      }
      aside={
        canImport(company) && (
          <Link className="button" to={companyPath(company, '/data/new')}>
            Kinds of files and templates
          </Link>
        )
      }
    >
      {canImport(company) ? (
        <div className="adding">
          <UploadBox />
          <Completeness />
        </div>
      ) : (
        <Completeness />
      )}
      <Files />
    </Page>
  )
}

function Completeness() {
  const company = useCompany()
  const found = useQuery(uploads.completeness(company.id))
  return (
    <Panel title="What you have">
      {found.isPending && <Loading shape="rows" lines={6} />}
      {found.isError && <ErrorBox error={found.error} retry={() => void found.refetch()} />}
      {found.data && (
        <ul className="rows">
          {found.data.map((item) => (
            <Kind key={item.key} item={item} />
          ))}
        </ul>
      )}
    </Panel>
  )
}

function Kind({ item }: { item: Schemas['DatasetCompleteness'] }) {
  const company = useCompany()
  return (
    <li className="kind">
      <div>
        <strong>{item.label}</strong>
        <p className="soft">
          {item.records === 0 ? 'Nothing yet' : plural(item.records, 'record', 'records')}
        </p>
      </div>
      {item.records === 0 ? (
        <p className="soft">Unlocks: {item.unlocks.join(', ')}.</p>
      ) : (
        <div>
          {item.first_date && item.last_date && <p>{range(item.first_date, item.last_date)}</p>}
          <ul className="filled">
            {item.fields.map((field) => (
              <li
                key={field.label}
                className={field.filled === field.total ? undefined : 'filled-partly'}
              >
                {field.label}{' '}
                {field.filled === field.total
                  ? 'complete'
                  : `${percent(String(field.filled / field.total), 0)} filled`}
              </li>
            ))}
          </ul>
        </div>
      )}
      {canImport(company) && (
        <Link to={companyPath(company, `/data/new?dataset=${item.key}`)}>
          Add {item.label.toLowerCase()}
        </Link>
      )}
    </li>
  )
}

function Files() {
  const company = useCompany()
  const files = useQuery(uploads.list(company.id))
  const kinds = useQuery(datasets)
  const label = (key: string | null) =>
    key === null
      ? 'Not known yet'
      : (kinds.data?.find((item) => item.key === key)?.label ?? key)
  return (
    <Panel title="Files">
      {files.isPending && <Loading shape="rows" lines={6} />}
      {files.isError && <ErrorBox error={files.error} retry={() => void files.refetch()} />}
      {files.data?.length === 0 && (
        <p className="panel-body soft">
          No files yet. Each file you add is listed here, and an import can be undone at any time.
        </p>
      )}
      {files.data && files.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">File</th>
                <th scope="col">Contains</th>
                <th scope="col">Status</th>
                <th scope="col" className="number">
                  Rows
                </th>
                <th scope="col" className="number">
                  Problems
                </th>
                <th scope="col">Added</th>
              </tr>
            </thead>
            <tbody>
              {files.data.map((file) => (
                <tr key={file.id}>
                  <th scope="row">
                    <Link to={companyPath(company, `/data/uploads/${file.id}`)}>
                      {file.filename}
                    </Link>
                    {file.version && <span className="cell-note">Import {file.version}</span>}
                  </th>
                  <td>{label(file.dataset)}</td>
                  <td>
                    <Status value={file.status} />
                  </td>
                  <td className="number">
                    {file.valid_count === null ? '' : count(file.valid_count)}
                  </td>
                  <td className="number">
                    {file.rejected_count === null ? '' : count(file.rejected_count)}
                  </td>
                  <td className="date">{moment(file.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
