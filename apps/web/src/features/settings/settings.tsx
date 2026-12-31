import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { isOwner, meQuery, ROLES, useCompany } from '../../app/company'
import {
  Button,
  Dialog,
  ErrorBox,
  Field,
  Loading,
  Panel,
  Problem,
} from '../../components/basics'
import { Page } from '../../components/page'
import { api, call, download } from '../../lib/api'
import type { Schemas } from '../../lib/api'
import { assistant } from '../../lib/assistant'
import { AssistantSwitch } from '../assistant/about'
import { CompanyForm } from '../companies/company-form'
import { Activity } from './activity'
import { People } from './people'

export function SettingsPage() {
  const company = useCompany()
  if (!isOwner(company)) {
    const role = ROLES[company.role]
    return (
      <Page title="Settings">
        <Panel title="Your access">
          <div className="panel-body">
            <p>
              Your role is {role.name.toLowerCase()}. {role.can}. An owner can change your role and
              the company details.
            </p>
          </div>
        </Panel>
      </Page>
    )
  }
  return (
    <Page title="Settings">
      <div className="narrow">
        <Details />
        <People />
        <AssistantPanel />
        <YourData />
        <Activity />
      </div>
    </Page>
  )
}

function Details() {
  const company = useCompany()
  const queries = useQueryClient()
  const save = useMutation({
    mutationFn: (body: Schemas['CompanyIn']) =>
      call(
        api.PUT('/api/v1/organisations/{organisation_id}', {
          params: { path: { organisation_id: company.id } },
          body,
        }),
      ),
    onSuccess: () =>
      Promise.all([
        queries.invalidateQueries({ queryKey: meQuery.queryKey }),
        queries.invalidateQueries({ queryKey: ['metrics', company.id] }),
        queries.invalidateQueries({ queryKey: ['activity', company.id] }),
      ]),
  })
  return (
    <Panel title="Company">
      <div className="panel-body narrow">
        <CompanyForm
          start={company}
          action="Save changes"
          busy={save.isPending}
          problem={save.error?.message}
          save={(body) => save.mutate(body)}
          extra={save.isSuccess && <span role="status">Changes saved</span>}
        />
      </div>
    </Panel>
  )
}

function AssistantPanel() {
  const company = useCompany()
  const state = useQuery(assistant.state(company.id))
  if (state.data) return <AssistantSwitch title="Assistant" state={state.data} />
  return (
    <Panel title="Assistant">
      {state.isError ? (
        <ErrorBox error={state.error} retry={() => void state.refetch()} />
      ) : (
        <Loading />
      )}
    </Panel>
  )
}

function YourData() {
  const company = useCompany()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const exported = useMutation({
    mutationFn: () => download(`/api/v1/organisations/${company.id}/export`, 'company-data.zip'),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['activity', company.id] }),
  })
  const remove = useMutation({
    mutationFn: (confirm_name: string) =>
      call(
        api.POST('/api/v1/organisations/{organisation_id}/delete', {
          params: { path: { organisation_id: company.id } },
          body: { confirm_name },
        }),
      ),
    onSuccess: async () => {
      await navigate('/companies', { replace: true })
      await queries.invalidateQueries({ queryKey: meQuery.queryKey })
    },
  })
  return (
    <Panel title="Your data">
      <ul className="rows">
        <li>
          <div>
            <strong>Export</strong>
            <p className="soft">Every current record, as CSV files in one ZIP file.</p>
            {exported.error && <Problem>{exported.error.message}</Problem>}
          </div>
          <Button busy={exported.isPending} onClick={() => exported.mutate()}>
            Export all data
          </Button>
        </li>
        <li>
          <div>
            <strong>Delete the company</strong>
            <p className="soft">Removes its files, records and people for good.</p>
          </div>
          <Button look="danger" onClick={() => setAsking(true)}>
            Delete company
          </Button>
        </li>
      </ul>
      {asking && (
        <Dialog title={`Delete ${company.name}?`} close={() => setAsking(false)}>
          <form
            className="form"
            onSubmit={(event) => {
              event.preventDefault()
              remove.mutate(String(new FormData(event.currentTarget).get('name')))
            }}
          >
            <p>
              This cannot be undone. All files, records, people and activity of this company are
              deleted. Export your data first if you may need it.
            </p>
            <Field label={`Type ${company.name} to confirm`}>
              {(field) => <input {...field} name="name" autoComplete="off" required />}
            </Field>
            {remove.error && <Problem>{remove.error.message}</Problem>}
            <div className="form-actions">
              <Button type="submit" look="danger" busy={remove.isPending}>
                Delete company
              </Button>
              <Button onClick={() => setAsking(false)}>Cancel</Button>
            </div>
          </form>
        </Dialog>
      )}
    </Panel>
  )
}
