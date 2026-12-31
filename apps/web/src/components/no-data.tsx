import { useEffect, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../app/company'
import { uploads } from '../lib/uploads'
import { Empty, ErrorBox, Loading } from './basics'

const DEMO_CHECKS = 30

type Props = {
  dataset: 'sales' | 'marketing'
  /** What the files hold, as in "your sales". */
  name: string
  title: string
  /** What to put in the file. Only for people who may add one. */
  children: ReactNode
  /** A drawing next to the words. */
  beside?: ReactNode
}

/** Shown by a screen while a company has nothing for it to count. */
export function NoData({ dataset, name, title, children, beside }: Props) {
  const company = useCompany()
  const queries = useQueryClient()
  const list = useQuery({
    ...uploads.list(company.id),
    staleTime: 0,
    refetchInterval: ({ state }) => {
      const importing = state.data?.some((file) => file.status === 'committing')
      // The demo's files appear all at once, when every one is imported.
      const preparing =
        company.is_demo && state.data?.length === 0 && state.dataUpdateCount < DEMO_CHECKS
      return importing || preparing ? 1000 : false
    },
  })
  const files = list.data?.filter((file) => file.dataset === dataset) ?? []
  const imported = files.some((file) => file.status === 'committed')

  // The figures we have were asked for before the import. Ask again, and draw no
  // conclusion about the files until the new answer is here.
  const [asked, setAsked] = useState(false)
  useEffect(() => {
    if (!imported) return
    void queries
      .invalidateQueries({ queryKey: ['metrics', company.id] })
      .then(() => setAsked(true))
  }, [imported, company.id, queries])

  if (list.isPending) return <Loading />
  if (list.isError) return <ErrorBox error={list.error} retry={() => void list.refetch()} />

  const preparing = company.is_demo && list.data.length === 0
  if (preparing || files.some((file) => file.status === 'committing')) {
    return (
      <Empty title={company.is_demo ? 'Preparing the demo' : `Importing your ${name}`}>
        <p role="status">
          The figures appear here by themselves. This usually takes less than a minute. If nothing
          changes, reload the page.
        </p>
      </Empty>
    )
  }
  if (imported && !asked) return <Loading label="Working out your figures" lines={6} />
  if (imported) {
    return (
      <Empty title={`No ${name} in ${company.currency} yet`}>
        <p>
          What you imported is in another currency, so it is not counted. Undo the import and choose{' '}
          {company.currency}, or change the currency of the company.
        </p>
        <Link className="button button-main" to={companyPath(company, '/data')}>
          See your files
        </Link>
      </Empty>
    )
  }
  return (
    <Empty title={title} beside={beside}>
      {canImport(company) ? (
        <>
          {children}
          <Link
            className="button button-main"
            to={companyPath(company, `/data/new?dataset=${dataset}`)}
          >
            Add {dataset}
          </Link>
        </>
      ) : (
        <p>You can view this company. Ask an analyst or owner to add its {name}.</p>
      )}
    </Empty>
  )
}
