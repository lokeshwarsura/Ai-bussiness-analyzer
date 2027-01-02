import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { FileSpreadsheet, FileUp } from 'lucide-react'
import { companyPath, useCompany } from '../../app/company'
import { Button, Field, Problem } from '../../components/basics'
import { api, call } from '../../lib/api'
import { count, fileSize } from '../../lib/format'
import { uploadLimits, uploads } from '../../lib/uploads'

/** One file, chosen or dropped. `dataset` says what it is taken for. Without it the
 * server works that out. */
export function UploadBox({ dataset }: { dataset?: string }) {
  const company = useCompany()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [file, setFile] = useState<File>()
  const [over, setOver] = useState(false)
  const limits = useQuery(uploadLimits)

  const upload = useMutation({
    mutationFn: (content: File) =>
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

  return (
    <form
      className="panel form"
      onSubmit={(event) => {
        event.preventDefault()
        if (file) upload.mutate(file)
      }}
    >
      <Field
        label="Choose a file or drop it here"
        hint={`CSV or Excel (.xlsx), as your shop, till or accounting system exports it.${
          limits.data
            ? ` Up to ${limits.data.megabytes} MB and ${count(limits.data.rows)} rows.`
            : ''
        }`}
      >
        {(field) => (
          <div className={over ? 'drop drop-over' : 'drop'}>
            {file ? (
              <FileSpreadsheet size={28} aria-hidden="true" />
            ) : (
              <FileUp size={28} aria-hidden="true" />
            )}
            <strong>{file ? file.name : 'Drop a file, or press to choose'}</strong>
            {file && <span className="soft">{fileSize(file.size)}. Press to choose another.</span>}
            {/* It lies over the whole box, so the browser takes what is dropped on it. */}
            <input
              {...field}
              type="file"
              accept=".csv,.tsv,.txt,.xlsx,.xls"
              required
              onDragEnter={() => setOver(true)}
              onDragLeave={() => setOver(false)}
              onDrop={() => setOver(false)}
              onChange={(event) => {
                upload.reset()
                setFile(event.target.files?.[0])
              }}
            />
          </div>
        )}
      </Field>
      {upload.error && <Problem>{upload.error.message}</Problem>}
      <div className="form-actions">
        <Button type="submit" look="main" busy={upload.isPending}>
          {upload.isPending ? 'Reading the file' : 'Upload file'}
        </Button>
        {upload.isPending && <progress aria-label="Sending and reading the file" />}
      </div>
      <p className="soft">
        We work out what the file contains and show you. Nothing is imported until you confirm.
      </p>
    </form>
  )
}
