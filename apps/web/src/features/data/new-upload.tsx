import { useMutation, useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { Download } from 'lucide-react'
import { canImport, useCompany } from '../../app/company'
import { Button, ErrorBox, Loading, Panel, Problem } from '../../components/basics'
import { Page } from '../../components/page'
import { download } from '../../lib/api'
import { datasets } from '../../lib/uploads'
import { UploadBox } from './upload-box'

export function NewUpload() {
  const company = useCompany()
  const [params] = useSearchParams()
  const kinds = useQuery(datasets)
  const chosen = kinds.data?.find((item) => item.key === params.get('dataset'))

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
        <UploadBox dataset={chosen?.key} />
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
