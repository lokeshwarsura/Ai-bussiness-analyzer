import { createContext, useContext } from 'react'
import { queryOptions } from '@tanstack/react-query'
import { api, call } from '../lib/api'
import type { Company, Role } from '../lib/api'

export const meQuery = queryOptions({
  queryKey: ['me'],
  queryFn: ({ signal }) => call(api.GET('/api/v1/me', { signal })),
})

export const CompanyContext = createContext<Company | null>(null)

/** The company in the address. Only used below the shell, which checks it. */
export function useCompany(): Company {
  const company = useContext(CompanyContext)
  if (!company) throw new Error('useCompany needs the shell around it')
  return company
}

// The API checks the role on every request. This only decides what to show.
export const canImport = (company: Company) => company.role !== 'viewer'
export const isOwner = (company: Company) => company.role === 'owner'

export const ROLES: Record<Role, { name: string; can: string }> = {
  viewer: { name: 'Viewer', can: 'Sees figures, files and reports, and asks the assistant' },
  analyst: { name: 'Analyst', can: 'Also adds, imports and undoes files, and makes reports' },
  owner: { name: 'Owner', can: 'Also manages people, exports and the company' },
}

export const companyPath = (company: { id: string }, rest = '') => `/c/${company.id}${rest}`

export const customerPath = (company: { id: string }, id: string) =>
  companyPath(company, `/customers/customer?id=${encodeURIComponent(id)}`)
