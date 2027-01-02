import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import type { Company } from '../lib/api'
import { countFiles, demoChecks, uploads } from '../lib/uploads'

/** Above every page of the demo. Its files appear all at once, when every one is
 * imported. Until then this says so, and afterwards it fills the open page. */
export function DemoLabel({ company }: { company: Company }) {
  const queries = useQueryClient()
  const list = useQuery({
    ...uploads.list(company.id),
    refetchInterval: ({ state }) =>
      state.data?.length === 0 ? demoChecks(state.dataUpdateCount) : false,
    // Follows every look, also one that found nothing new.
    notifyOnChangeProps: ['data', 'dataUpdatedAt'],
  })
  const empty = list.data?.length === 0
  const looks = queries.getQueryState(uploads.list(company.id).queryKey)?.dataUpdateCount ?? 0

  const [waited, setWaited] = useState(false)
  if (empty && !waited) setWaited(true)
  const arrived = waited && !empty ? list.data : undefined
  useEffect(() => {
    // Everything on screen was asked for while there was nothing to count.
    if (!arrived) return
    void countFiles(queries, company.id, arrived)
    void queries.invalidateQueries({
      predicate: ({ queryKey }) => queryKey.includes(company.id) && queryKey[0] !== 'metrics',
    })
  }, [arrived, company.id, queries])

  return (
    <p className="demo">
      <strong>Demo company.</strong> Every figure and file here is invented.{' '}
      <span role="status">
        {empty &&
          (demoChecks(looks)
            ? 'They are being prepared now, which can take a few minutes. The pages fill by themselves.'
            : 'They are still not ready. Reload the page to look again.')}
      </span>
    </p>
  )
}
