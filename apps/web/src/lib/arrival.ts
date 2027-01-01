import { useEffect, useRef } from 'react'
import { useIsFetching, useQueryClient } from '@tanstack/react-query'
import { useLocation } from 'react-router'
import { useCompany } from '../app/company'

/** Moves to this part of the screen when a link asked for it. The parts above it
 * grow as they load, so it waits for them. */
export function useArrival(anchor: string) {
  const company = useCompany()
  const { hash, key } = useLocation()
  const queries = useQueryClient()
  const loading = useIsFetching({ queryKey: ['metrics', company.id] })
  const arrival = useRef<string>(undefined)
  useEffect(() => {
    if (hash !== `#${anchor}` || arrival.current === key) return
    // On the first run `loading` is still 0: it was read before any request
    // began. So ask again here; `loading` only says when to look.
    if (queries.isFetching({ queryKey: ['metrics', company.id] }) > 0) return
    arrival.current = key
    document.getElementById(anchor)?.scrollIntoView()
  }, [anchor, hash, key, loading, queries, company.id])
}
