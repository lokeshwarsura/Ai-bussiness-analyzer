import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { Button, Dialog, ErrorBox, Loading, Panel, Problem } from '../../components/basics'
import { Page } from '../../components/page'
import { api, call } from '../../lib/api'
import type { Dataset, Schemas, UploadDetail } from '../../lib/api'
import { count, fileSize, listed, longDay, moment, money, plural } from '../../lib/format'
import { datasets, uploads } from '../../lib/uploads'
import { Unknown } from './contents'
import { Matching } from './matching'
import { Status } from './status'

export function UploadPage() {
  const company = useCompany()
  const queries = useQueryClient()
  const { uploadId = '' } = useParams()
  const upload = useQuery(uploads.one(company.id, uploadId))
  const kinds = useQuery(datasets)
  const status = upload.data?.status
  const last = useRef(status)

  // The button that started a step leaves the page with it. Move focus to the
  // new step, or keyboard users would start again from the top of the page.
  useEffect(() => {
    const moved = last.current !== undefined && last.current !== status
    if (moved && document.activeElement === document.body) {
      document.getElementById('content')?.focus({ preventScroll: true })
    }
    last.current = status
  }, [status])

  // An import or an undo changes every figure, so nothing old may stay cached.
  useEffect(() => {
    if (status !== 'committed' && status !== 'undone') return
    void queries.invalidateQueries({ queryKey: ['metrics', company.id] })
    for (const { queryKey } of [uploads.list(company.id), uploads.completeness(company.id)]) {
      void queries.invalidateQueries({ queryKey })
    }
  }, [status, company.id, queries])

  const error = upload.error ?? kinds.error
  if (error) {
    return (
      <Page title="File">
        <ErrorBox
          error={error}
          retry={() => {
            void upload.refetch()
            void kinds.refetch()
          }}
        />
      </Page>
    )
  }
  const dataset = kinds.data?.find((item) => item.key === upload.data?.dataset)
  if (!upload.data || !kinds.data) {
    return (
      <Page title="File">
        <Loading />
      </Page>
    )
  }
  return (
    <Page
      title={upload.data.filename}
      aside={<Link to={companyPath(company, '/data')}>All files</Link>}
    >
      <p className="soft">
        {dataset && `${dataset.label}, `}
        {fileSize(upload.data.file_size)}, added {moment(upload.data.created_at)}.{' '}
        <span role="status">
          <Status value={upload.data.status} />
        </span>
      </p>
      <Step
        key={[upload.data.dataset, upload.data.sheet, upload.data.heading_row].join('/')}
        upload={upload.data}
        dataset={dataset}
        kinds={kinds.data}
      />
    </Page>
  )
}

function useSteps(upload: UploadDetail) {
  const company = useCompany()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const params = { path: { organisation_id: company.id, upload_id: upload.id } }
  const onSuccess = (next: UploadDetail) =>
    queries.setQueryData(uploads.one(company.id, upload.id).queryKey, next)

  return {
    layout: useMutation({
      mutationFn: (body: Schemas['LayoutIn']) =>
        call(
          api.POST('/api/v1/organisations/{organisation_id}/uploads/{upload_id}/layout', {
            params,
            body,
          }),
        ),
      onSuccess,
    }),
    check: useMutation({
      mutationFn: (body: Schemas['CheckIn']) =>
        call(
          api.POST('/api/v1/organisations/{organisation_id}/uploads/{upload_id}/check', {
            params,
            body,
          }),
        ),
      onSuccess,
    }),
    commit: useMutation({
      mutationFn: (skip_rejected: boolean) =>
        call(
          api.POST('/api/v1/organisations/{organisation_id}/uploads/{upload_id}/commit', {
            params,
            body: { skip_rejected },
          }),
        ),
      onSuccess,
    }),
    undo: useMutation({
      mutationFn: () =>
        call(
          api.POST('/api/v1/organisations/{organisation_id}/uploads/{upload_id}/undo', { params }),
        ),
      onSuccess,
    }),
    again: useMutation({
      mutationFn: () =>
        call(
          api.POST('/api/v1/organisations/{organisation_id}/uploads/{upload_id}/again', { params }),
        ),
      onSuccess: (next: UploadDetail) => {
        queries.setQueryData(uploads.one(company.id, next.id).queryKey, next)
        void queries.invalidateQueries({ queryKey: uploads.list(company.id).queryKey })
        void navigate(companyPath(company, `/data/uploads/${next.id}`))
      },
    }),
    discard: useMutation({
      mutationFn: () =>
        call(
          api.DELETE('/api/v1/organisations/{organisation_id}/uploads/{upload_id}', { params }),
        ),
      onSuccess: () => {
        void queries.invalidateQueries({ queryKey: uploads.list(company.id).queryKey })
        void navigate(companyPath(company, '/data'), { replace: true })
      },
    }),
  }
}

type StepProps = { upload: UploadDetail; dataset: Dataset | undefined; kinds: Dataset[] }

function Step({ upload, dataset, kinds }: StepProps) {
  const company = useCompany()
  const steps = useSteps(upload)
  const [changing, setChanging] = useState(false)
  const { status } = upload

  if (status === 'checking' || status === 'committing') {
    return (
      <div className="notice">
        <p>
          {status === 'checking'
            ? 'Checking every row. A large file can take a minute.'
            : 'Importing the rows. A large file can take a minute.'}{' '}
          You can leave this page.
        </p>
        <progress className="progress" aria-hidden="true" />
      </div>
    )
  }
  if (status === 'committed') {
    return <Imported upload={upload} steps={steps} dataset={dataset} />
  }
  if (status === 'undone') {
    return (
      <div className="notice">
        <p>
          This import was undone{upload.undone_at && ` on ${moment(upload.undone_at)}`}. Its rows no
          longer count, and any rows it had replaced are back.
        </p>
      </div>
    )
  }
  if (!canImport(company)) {
    return <p>This file is not imported yet. An analyst or owner can finish it.</p>
  }

  const discard = (
    <Button look="danger" busy={steps.discard.isPending} onClick={() => steps.discard.mutate()}>
      Discard this file
    </Button>
  )
  if (status === 'ready' && !changing) {
    return (
      <Review upload={upload} steps={steps} change={() => setChanging(true)}>
        {discard}
      </Review>
    )
  }
  const busy = steps.check.isPending || steps.layout.isPending
  const problem = (steps.check.error ?? steps.layout.error ?? steps.discard.error)?.message
  const shared = { upload, kinds, busy, problem, change: steps.layout.mutate }
  if (!dataset) return <Unknown {...shared}>{discard}</Unknown>
  return (
    <>
      {status === 'failed' && (
        <div className="notice notice-bad" role="alert">
          <p>{upload.failure ?? 'This file could not be read.'} Nothing was imported.</p>
        </div>
      )}
      <Matching
        {...shared}
        dataset={dataset}
        check={(body) => steps.check.mutate(body, { onSuccess: () => setChanging(false) })}
      >
        {discard}
      </Matching>
    </>
  )
}

function Facts({ upload }: { upload: UploadDetail }) {
  const shown = (item: Schemas['PreviewItem']) => {
    if (item.unit === 'money') return money(item.value, item.currency ?? upload.currency)
    return item.unit === 'date' ? longDay(item.value) : count(item.value)
  }
  return (
    <dl className="facts">
      <div>
        <dt>Rows in the file</dt>
        <dd>{count(upload.row_count ?? 0)}</dd>
      </div>
      <div>
        <dt>{upload.status === 'committed' ? 'Rows imported' : 'Rows we can import'}</dt>
        <dd>{count(upload.valid_count ?? 0)}</dd>
      </div>
      <div>
        <dt>{upload.status === 'committed' ? 'Rows skipped' : 'Rows with problems'}</dt>
        <dd>{count(upload.rejected_count ?? 0)}</dd>
      </div>
      {upload.preview.map((item) => (
        <div key={item.label}>
          <dt>{item.label}</dt>
          <dd>{shown(item)}</dd>
        </div>
      ))}
    </dl>
  )
}

/** What could make the figures wrong although every row is fine. */
function Warnings({ upload }: { upload: UploadDetail }) {
  if (upload.warnings.length === 0) return null
  return (
    <div className="notice notice-warn">
      <ul className="notice-text bullets">
        {upload.warnings.map((warning) => (
          <li key={warning}>{warning}</li>
        ))}
      </ul>
    </div>
  )
}

const TAX: Record<string, string> = {
  included: ' They include tax.',
  excluded: ' They are before tax.',
}

type Steps = ReturnType<typeof useSteps>
type ReviewProps = {
  upload: UploadDetail
  steps: Steps
  change: () => void
  children: React.ReactNode
}

function Review({ upload, steps, change, children }: ReviewProps) {
  const [skip, setSkip] = useState(false)
  const valid = upload.valid_count ?? 0
  const rejected = upload.rejected_count ?? 0
  const problem = steps.commit.error ?? steps.discard.error
  return (
    <>
      {upload.already_imported && (
        <div className="notice notice-warn">
          <p>This exact file was imported before. Importing it again will not count it twice.</p>
        </div>
      )}
      <Warnings upload={upload} />
      <Panel title="Does this look right?">
        <div className="panel-body form">
          <Facts upload={upload} />
          {rejected > 0 && valid > 0 && (
            <label className="choice">
              <input
                type="checkbox"
                checked={skip}
                onChange={(event) => setSkip(event.target.checked)}
              />
              <span>
                Skip the {plural(rejected, 'row', 'rows')} with problems and import the rest.
                Figures will not include them.
              </span>
            </label>
          )}
          {valid === 0 && (
            <p>No row can be imported. The problems below say why. Fix the file or the columns.</p>
          )}
          {problem && <Problem>{problem.message}</Problem>}
          <div className="form-actions">
            <Button
              look="main"
              disabled={valid === 0 || (rejected > 0 && !skip)}
              busy={steps.commit.isPending}
              onClick={() => steps.commit.mutate(skip)}
            >
              Import {plural(valid, 'row', 'rows')}
            </Button>
            <Button onClick={change}>Change the columns</Button>
            {children}
          </div>
        </div>
      </Panel>
      {rejected > 0 && <RowProblems upload={upload} />}
    </>
  )
}

type ImportedProps = { upload: UploadDetail; steps: Steps; dataset: Dataset | undefined }

function Imported({ upload, steps, dataset }: ImportedProps) {
  const company = useCompany()
  const hasMoney = dataset?.uses_currency
  const label = (key: string) => dataset?.fields.find((field) => field.key === key)?.label ?? key
  const [asking, setAsking] = useState(false)
  const more = canImport(company) ? upload.now_readable.map(({ column }) => column) : []
  const again = canImport(company) && (
    <Button busy={steps.again.isPending} onClick={() => steps.again.mutate()}>
      Read this file again
    </Button>
  )
  return (
    <>
      {more.length > 0 && (
        <div className="notice">
          <p className="notice-text">
            The app can use {plural(more.length, 'more column', 'more columns')} of this file now:{' '}
            {listed(more)}. These figures stay until you import the new reading.
          </p>
          {again}
        </div>
      )}
      <Warnings upload={upload} />
      <Panel title={`Import ${upload.version}`}>
        <div className="panel-body form">
          <Facts upload={upload} />
          <p className="soft">
            {upload.committed_at && `Imported ${moment(upload.committed_at)}. `}
            {hasMoney &&
              (upload.mapping.currency
                ? `The column ${upload.mapping.currency} gives the currency of the amounts.`
                : `Amounts are in ${upload.currency}.`)}
            {hasMoney && upload.tax && TAX[upload.tax]}
            {Object.entries(upload.fixed_values).map(
              ([key, value]) => ` ${label(key)} was typed as ${value} for every row.`,
            )}
          </p>
          <div className="form-actions">
            <Link className="button button-main" to={companyPath(company)}>
              See the figures
            </Link>
            {more.length === 0 && again}
            {canImport(company) && (
              <Button look="danger" onClick={() => setAsking(true)}>
                Undo this import
              </Button>
            )}
          </div>
          {steps.again.error && <Problem>{steps.again.error.message}</Problem>}
        </div>
      </Panel>
      {(upload.rejected_count ?? 0) > 0 && <RowProblems upload={upload} />}
      {asking && (
        <Dialog title="Undo this import?" close={() => setAsking(false)}>
          <p>
            Its {plural(upload.valid_count ?? 0, 'row stops', 'rows stop')} counting in every
            figure. Rows it replaced from earlier files come back. The file stays in your history.
          </p>
          {steps.undo.error && <Problem>{steps.undo.error.message}</Problem>}
          <div className="form-actions">
            <Button look="danger" busy={steps.undo.isPending} onClick={() => steps.undo.mutate()}>
              Undo this import
            </Button>
            <Button onClick={() => setAsking(false)}>Keep it</Button>
          </div>
        </Dialog>
      )}
    </>
  )
}

function RowProblems({ upload }: { upload: UploadDetail }) {
  const company = useCompany()
  const errors = useQuery(uploads.errors(company.id, upload.id))
  return (
    <Panel title="Rows with problems">
      {errors.isPending && <Loading />}
      {errors.isError && <ErrorBox error={errors.error} retry={() => void errors.refetch()} />}
      {errors.data && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Row</th>
                  <th scope="col">Column</th>
                  <th scope="col">Value</th>
                  <th scope="col">Problem</th>
                </tr>
              </thead>
              <tbody>
                {errors.data.items.map((item, index) => (
                  <tr key={index}>
                    <th scope="row">{item.row_number}</th>
                    <td>{item.column_name}</td>
                    <td>{item.value}</td>
                    <td>{item.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {errors.data.items.length < errors.data.stored && (
            <p className="panel-body soft">
              Showing the first {count(errors.data.items.length)} problems. Fix these and check the
              file again to see the rest.
            </p>
          )}
        </>
      )}
    </Panel>
  )
}
