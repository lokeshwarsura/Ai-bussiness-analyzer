import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate, useSearchParams } from 'react-router'
import { Download } from 'lucide-react'
import { canImport, companyPath, useCompany } from '../../app/company'
import { Button, ErrorBox, Field, Loading, Problem } from '../../components/basics'
import { Page } from '../../components/page'
import { api, call, download } from '../../lib/api'
import { datasets, uploads } from '../../lib/uploads'

export function NewUpload() {
  const company = useCompany()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [file, setFile] = useState<File>()
  const kinds = useQuery(datasets)
  const chosen = kinds.data?.find((item) => item.key === params.get('dataset'))

  const upload = useMutation({
    mutationFn: ({ dataset, content }: { dataset: string; content: File }) =>
      call(
        api.POST('/api/v1/organisations/{organisation_id}/uploads', {
          params: { path: { organisation_id: company.id } },
          // The generated type says string because OpenAPI has no file type.
          body: { dataset, file: content as unknown as string },
          bodySerializer: () => {
            const form = new FormData()
            form.set('dataset', dataset)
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
    <Page title="Add a file">
      {kinds.isPending && <Loading lines={6} />}
      {kinds.isError && <ErrorBox error={kinds.error} retry={() => void kinds.refetch()} />}
      {kinds.data && (
        <form
          className="form narrow"
          onSubmit={(event) => {
            event.preventDefault()
            if (chosen && file) upload.mutate({ dataset: chosen.key, content: file })
          }}
        >
          <fieldset>
            <legend className="legend">What does the file contain?</legend>
            {kinds.data.map((item) => (
              <label key={item.key} className="choice">
                <input
                  type="radio"
                  name="dataset"
                  value={item.key}
                  required
                  checked={chosen?.key === item.key}
                  onChange={() => setParams({ dataset: item.key }, { replace: true })}
                />
                <span>
                  <strong>{item.label}</strong>
                </span>
                <span className="soft">
                  {item.description} Unlocks: {item.unlocks.join(', ')}.
                </span>
              </label>
            ))}
          </fieldset>
          <Field
            label="File"
            hint="CSV or Excel (.xlsx), up to 25 MB and 200,000 rows. The first row must hold the column names. Nothing is imported until you confirm."
          >
            {(field) => (
              <input
                {...field}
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
          {(upload.error ?? template.error) && (
            <Problem>{(upload.error ?? template.error)?.message}</Problem>
          )}
          <div className="form-actions">
            <Button type="submit" look="main" busy={upload.isPending}>
              {upload.isPending ? 'Uploading' : 'Upload file'}
            </Button>
            {chosen && (
              <Button busy={template.isPending} onClick={() => template.mutate(chosen.key)}>
                <Download size={16} aria-hidden="true" />
                Get an empty {chosen.label.toLowerCase()} template
              </Button>
            )}
          </div>
        </form>
      )}
    </Page>
  )
}
