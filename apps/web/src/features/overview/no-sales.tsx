import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { canImport, companyPath, useCompany } from '../../app/company'
import { Empty, ErrorBox, Loading } from '../../components/basics'
import { uploads } from '../../lib/uploads'

const DEMO_CHECKS = 30

/** Shown by Overview and Sales while a company has no sales to count. */
export function NoSales() {
  const company = useCompany()
  const queries = useQueryClient()
  const files = useQuery({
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
  const sales = files.data?.filter((file) => file.dataset === 'sales') ?? []
  const imported = sales.some((file) => file.status === 'committed')

  // The figures we have were asked for before the import. Ask again, and draw no
  // conclusion about the sales until the new answer is here.
  const [asked, setAsked] = useState(false)
  useEffect(() => {
    if (!imported) return
    void queries
      .invalidateQueries({ queryKey: ['metrics', company.id] })
      .then(() => setAsked(true))
  }, [imported, company.id, queries])

  if (files.isPending) return <Loading />
  if (files.isError) return <ErrorBox error={files.error} retry={() => void files.refetch()} />

  if (sales.some((file) => file.status === 'committing') || (company.is_demo && files.data.length === 0)) {
    return (
      <Empty title={company.is_demo ? 'Preparing the demo' : 'Importing your sales'}>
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
      <Empty title={`No sales in ${company.currency} yet`}>
        <p>
          Your imported sales are in another currency, so they are not counted. Undo the import and
          choose {company.currency}, or change the currency of the company.
        </p>
        <Link className="button button-main" to={companyPath(company, '/data')}>
          See your files
        </Link>
      </Empty>
    )
  }
  return (
    <Empty title="Add your sales to see your figures">
      <p>
        Export your sales from your shop, billing or accounting system as Excel or CSV, with one row
        for each line of an order. We check the file and show you what it contains before anything
        is imported.
      </p>
      {canImport(company) ? (
        <Link className="button button-main" to={companyPath(company, '/data/new?dataset=sales')}>
          Add sales
        </Link>
      ) : (
        <p>You can view this company. Ask an analyst or owner to add its sales.</p>
      )}
    </Empty>
  )
}
