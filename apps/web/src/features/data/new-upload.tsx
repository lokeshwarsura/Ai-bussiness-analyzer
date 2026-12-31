import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate, useSearchParams } from 'react-router'
import { Download } from 'lucide-react'
import { canImport, companyPath, useCompany } from '../../app/company'
import { Button, ErrorBox, Field, Loading, Panel, Problem } from '../../components/basics'
import { Page } from '../../components/page'
import { api, call, download } from '../../lib/api'
import { datasets, uploadLimits, uploads } from '../../lib/uploads'

export function NewUpload() {
  const company = useCompany()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [file, setFile] = useState<File>()
  const kinds = useQuery(datasets)
  const limits = useQuery(uploadLimits)
  const chosen = kinds.data?.find((item) => item.key === params.get('dataset'))

  const upload = useMutation({
    mutationFn: ({ dataset, content }: { dataset: string | undefined; content: File }) =>
      call(
        api.POST('/api/v1/organisations/{organisation_id}/uploads', {
          params: { path: { organisation_id: company.id } },
          // The generated type says string because OpenAPI has no file type.
          body: { dataset, file: content as unknown as string },
          bodySerializer: () => {
            const form = new FormData()
            if (dataset) form.set('dataset', dataset)
            form.set('file', content)
            return form
          },
        }),
      ),
    onSuccess: (created) => {
      queries.setQueryData(uploads.one(company.id, created.id).queryKey, created)
      void queries.invalidateQueries({ queryKey: uploads.list(company.id).queryKey })
      void navigate(companyPath(company, `/data/uploads/${created.id}`), { replace: true })
    },
  })
  const template = useMutation({
    mutationFn: (key: string) => download(`/api/v1/datasets/${key}/template`, `${key}-template.csv`),
  })

  if (!canImport(company)) {
    return (
      <Page title="Add a file">
        <p>You can view this company. Ask an analyst or owner to add files.</p>
      </Page>
    )
  }
  return (
    <Page title={chosen ? `Add ${chosen.label.toLowerCase()}` : 'Add a file'}>
      <div className="adding">
        <form
          className="panel form"
          onSubmit={(event) => {
            event.preventDefault()
            if (file) upload.mutate({ dataset: chosen?.key, content: file })
          }}
        >
          <Field
            label="Choose a file or drop it here"
            hint={`CSV or Excel (.xlsx), as your shop, till or accounting system exports it.${
              limits.data
                ? ` Up to ${limits.data.megabytes} MB and ${limits.data.rows.toLocaleString('en')} rows.`
                : ''
            }`}
          >
            {(field) => (
              <input
                {...field}
                className="drop"
                type="file"
                accept=".csv,.tsv,.txt,.xlsx"
                required
                onChange={(event) => {
                  upload.reset()
                  setFile(event.target.files?.[0])
                }}
              />
            )}
          </Field>
          {upload.error && <Problem>{upload.error.message}</Problem>}
          <div className="form-actions">
            <Button type="submit" look="main" busy={upload.isPending}>
              {upload.isPending ? 'Reading the file' : 'Upload file'}
            </Button>
          </div>
          <p className="soft">
            We work out what the file contains and show you. Nothing is imported until you confirm.
          </p>
        </form>
        <Panel title="What you can add">
          {kinds.isPending && <Loading shape="rows" lines={6} />}
          {kinds.isError && <ErrorBox error={kinds.error} retry={() => void kinds.refetch()} />}
          {kinds.data && (
            <ul className="rows">
              {kinds.data.map((item) => (
                <li key={item.key}>
                  <div>
                    <strong>{item.label}</strong>
                    <p>{item.description}</p>
                    <p className="soft">Unlocks: {item.unlocks.join(', ')}.</p>
                  </div>
                  <Button
                    look="quiet"
                    busy={template.isPending && template.variables === item.key}
                    onClick={() => template.mutate(item.key)}
                  >
                    <Download size={16} aria-hidden="true" />
                    Empty {item.label.toLowerCase()} template
                  </Button>
                </li>
              ))}
            </ul>
          )}
          {template.error && <Problem>{template.error.message}</Problem>}
        </Panel>
      </div>
    </Page>
  )
}
