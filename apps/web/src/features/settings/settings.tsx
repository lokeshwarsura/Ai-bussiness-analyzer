import { useState } from 'react'
import type { ComponentType } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { isOwner, meQuery, useCompany } from '../../app/company'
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
import { forgetFigures } from '../../lib/uploads'
import { AssistantSwitch } from '../assistant/about'
import { CompanyForm } from '../companies/company-form'
import { Activity } from './activity'
import { Application } from './application'
import { Appearance, Notifications } from './looks'
import { People } from './people'
import { CompanyFacts, Profile } from './profile'
import type { Part } from './profile'

export function SettingsPage() {
  const company = useCompany()
  const parts = PARTS.filter(({ owners }) => !owners || isOwner(company))
  return (
    <Page title="Settings">
      <div className="parts">
        <nav className="parts-list" aria-label="Parts of the settings">
          <ul>
            {parts.map(({ anchor, title }) => (
              <li key={anchor}>
                <Link to={`#${anchor}`}>{title}</Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="column">
          {parts.map(({ Shows, ...part }) => (
            <Shows key={part.anchor} anchor={part.anchor} title={part.title} />
          ))}
        </div>
      </div>
    </Page>
  )
}

const PARTS: (Part & { Shows: ComponentType<Part>; owners?: true })[] = [
  { anchor: 'profile', title: 'Profile', Shows: Profile },
  { anchor: 'company', title: 'Company', Shows: CompanyPart },
  { anchor: 'people', title: 'People', Shows: People, owners: true },
  { anchor: 'appearance', title: 'Appearance', Shows: Appearance },
  { anchor: 'notifications', title: 'Notifications', Shows: Notifications },
  { anchor: 'ai', title: 'AI', Shows: AssistantPart, owners: true },
  { anchor: 'data', title: 'Data management', Shows: DataPart, owners: true },
  { anchor: 'activity', title: 'Activity', Shows: Activity, owners: true },
  { anchor: 'about', title: 'About this application', Shows: Application },
]

function CompanyPart(part: Part) {
  return isOwner(useCompany()) ? <Details {...part} /> : <CompanyFacts {...part} />
}

function Details({ anchor, title }: Part) {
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
        forgetFigures(queries, company.id),
        queries.invalidateQueries({ queryKey: ['activity', company.id] }),
      ]),
  })
  return (
    <Panel title={title} anchor={anchor}>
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

function AssistantPart({ anchor, title }: Part) {
  const company = useCompany()
  const state = useQuery(assistant.state(company.id))
  if (state.data) return <AssistantSwitch title={title} anchor={anchor} state={state.data} />
  return (
    <Panel title={title} anchor={anchor}>
      {state.isError ? (
        <ErrorBox error={state.error} retry={() => void state.refetch()} />
      ) : (
        <Loading />
      )}
    </Panel>
  )
}

function DataPart({ anchor, title }: Part) {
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
    <Panel title={title} anchor={anchor}>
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
