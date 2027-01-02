import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { companyPath, meQuery, ROLES } from '../../app/company'
import { useSession } from '../../app/session'
import { Look } from '../../app/top-bar'
import { Button, ErrorBox, Loading, Panel, Problem } from '../../components/basics'
import { Brand } from '../../components/brand'
import { api, call } from '../../lib/api'
import type { Company, Schemas } from '../../lib/api'
import { PRODUCT } from '../../lib/product'
import { auth } from '../../lib/session'
import { CompanyForm } from './company-form'

export function Companies() {
  const session = useSession()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const me = useQuery(meQuery)
  const [adding, setAdding] = useState(false)

  async function open(company: Company) {
    await queries.invalidateQueries({ queryKey: meQuery.queryKey })
    void navigate(companyPath(company))
  }
  const create = useMutation({
    mutationFn: (body: Schemas['CompanyIn']) => call(api.POST('/api/v1/organisations', { body })),
    onSuccess: open,
  })
  const demo = useMutation({
    mutationFn: () => call(api.POST('/api/v1/demo-company')),
    onSuccess: open,
  })
  const accept = useMutation({
    mutationFn: (id: string) =>
      call(
        api.POST('/api/v1/invitations/{invitation_id}/accept', {
          params: { path: { invitation_id: id } },
        }),
      ),
    onSuccess: open,
  })
  const decline = useMutation({
    mutationFn: (id: string) =>
      call(
        api.POST('/api/v1/invitations/{invitation_id}/decline', {
          params: { path: { invitation_id: id } },
        }),
      ),
    onSettled: () => queries.invalidateQueries({ queryKey: meQuery.queryKey }),
  })

  const companies = me.data?.companies ?? []
  const invitations = me.data?.invitations ?? []
  const first = companies.length === 0
  const hasDemo = companies.some((company) => company.is_demo && company.role === 'owner')
  const demoButton = !hasDemo && (
    <Button busy={demo.isPending} onClick={() => demo.mutate()}>
      {demo.isPending ? 'Preparing the demo' : 'Open a demo company'}
    </Button>
  )
  const title = first ? 'Set up your company' : 'Your companies'

  return (
    <>
      <header className="top-bar">
        <Brand />
        <div className="signed-in">
          <span className="soft">{session?.user.email}</span>
          <Look />
          <Button look="quiet" onClick={() => void auth.signOut({ scope: 'local' })}>
            Sign out
          </Button>
        </div>
      </header>
      <main className="alone">
        <title>{`${title}, ${PRODUCT}`}</title>
        {me.isPending && <Loading label="Loading your companies" />}
        {me.isError && <ErrorBox error={me.error} retry={() => void me.refetch()} />}
        {me.data && (
          <>
            <h1>{title}</h1>

            {invitations.length > 0 && (
              <Panel title="Invitations">
                <ul className="rows">
                  {invitations.map((item) => (
                    <li key={item.id}>
                      <div>
                        <strong>{item.company_name}</strong>
                        <p className="soft">
                          {ROLES[item.role].name}. {ROLES[item.role].can}.
                        </p>
                      </div>
                      <div className="form-actions">
                        <Button
                          look="main"
                          busy={accept.isPending}
                          onClick={() => accept.mutate(item.id)}
                        >
                          Join
                        </Button>
                        <Button busy={decline.isPending} onClick={() => decline.mutate(item.id)}>
                          Decline
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
                {(accept.error ?? decline.error) && (
                  <Problem>{(accept.error ?? decline.error)?.message}</Problem>
                )}
              </Panel>
            )}

            {!first && (
              <div className="panel">
                <ul className="rows">
                  {companies.map((company) => (
                    <li key={company.id} className="company">
                      <div>
                        <Link to={companyPath(company)}>{company.name}</Link>
                        {company.is_demo && <p className="soft">Demo company with invented data</p>}
                      </div>
                      <span className="soft">{ROLES[company.role].name}</span>
                      <ChevronRight size={18} aria-hidden="true" />
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {first || adding ? (
              <Panel title={first ? 'Company details' : 'New company'}>
                <div className="panel-body">
                  <CompanyForm
                    action="Create company"
                    busy={create.isPending}
                    problem={create.error?.message}
                    save={(body) => create.mutate(body)}
                  />
                </div>
              </Panel>
            ) : (
              <div className="form-actions">
                <Button look="main" onClick={() => setAdding(true)}>
                  Add a company
                </Button>
                {demoButton}
              </div>
            )}

            {first && (
              <div className="notice">
                <p>
                  Want to look around first? The demo company is separate and its data is invented.
                </p>
                {demoButton}
              </div>
            )}
            {demo.error && <Problem>{demo.error.message}</Problem>}
          </>
        )}
      </main>
    </>
  )
}
