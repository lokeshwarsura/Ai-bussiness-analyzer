import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { meQuery, ROLES, useCompany } from '../../app/company'
import { useSession } from '../../app/session'
import { Button, Dialog, ErrorBox, Field, Loading, Panel, Problem } from '../../components/basics'
import { api, call } from '../../lib/api'
import type { Role, Schemas } from '../../lib/api'
import { goesOn, moment } from '../../lib/format'
import type { Part } from './profile'

const TELL = 'Tell them to sign in here with that address.'

/** What happened to the email of an invitation. Without one, the owner has to tell them. */
function mailed(mail: Schemas['InvitationSent']['mail']) {
  if (mail === 'sent') return 'We sent them an email.'
  if (mail === 'waiting') return 'We are sending them an email.'
  if (mail === 'failed') return `The email could not be sent. ${TELL}`
  return `This server does not send emails. ${TELL}`
}

const ORDER: Role[] = ['viewer', 'analyst', 'owner']

function RoleOptions() {
  return ORDER.map((role) => (
    <option key={role} value={role}>
      {ROLES[role].name}
    </option>
  ))
}

export function People({ anchor, title }: Part) {
  const company = useCompany()
  const queries = useQueryClient()
  const path = { organisation_id: company.id }
  const people = useQuery({
    queryKey: ['people', company.id],
    queryFn: ({ signal }) =>
      call(api.GET('/api/v1/organisations/{organisation_id}/people', { params: { path }, signal })),
    refetchInterval: ({ state }) =>
      state.data?.invitations.some((item) => item.mail === 'waiting') ? 5000 : false,
  })
  const refresh = () =>
    Promise.all([
      queries.invalidateQueries({ queryKey: ['people', company.id] }),
      queries.invalidateQueries({ queryKey: ['activity', company.id] }),
      queries.invalidateQueries({ queryKey: meQuery.queryKey }),
    ])
  const invite = useMutation({
    mutationFn: (body: Schemas['InvitationIn']) =>
      call(
        api.POST('/api/v1/organisations/{organisation_id}/invitations', { params: { path }, body }),
      ),
    onSuccess: refresh,
  })
  const withdraw = useMutation({
    mutationFn: (invitation_id: string) =>
      call(
        api.DELETE('/api/v1/organisations/{organisation_id}/invitations/{invitation_id}', {
          params: { path: { ...path, invitation_id } },
        }),
      ),
    onSettled: refresh,
  })

  return (
    <Panel title={title} anchor={anchor}>
      {people.isPending && <Loading shape="rows" />}
      {people.isError && <ErrorBox error={people.error} retry={() => void people.refetch()} />}
      {people.data && (
        <ul className="rows">
          {people.data.members.map((member) => (
            <Member key={member.user_id} member={member} refresh={refresh} />
          ))}
          {people.data.invitations.map((item) => (
            <li key={item.id}>
              <div>
                <strong>{item.email}</strong>
                <p className="soft">
                  Invited as {ROLES[item.role].name.toLowerCase()}, until {moment(item.expires_at)}.{' '}
                  {mailed(item.mail)}
                </p>
              </div>
              <Button busy={withdraw.isPending} onClick={() => withdraw.mutate(item.id)}>
                Withdraw
              </Button>
            </li>
          ))}
        </ul>
      )}
      {withdraw.error && <Problem>{withdraw.error.message}</Problem>}
      <form
        className="form invite"
        onSubmit={(event) => {
          event.preventDefault()
          const form = event.currentTarget
          const values = new FormData(form)
          invite.mutate(
            { email: String(values.get('email')), role: values.get('role') as Role },
            { onSuccess: () => form.reset() },
          )
        }}
      >
        <h3>Invite someone</h3>
        <div className="filters">
          <Field label="Email">
            {(field) => (
              <input {...field} name="email" type="email" autoComplete="off" required />
            )}
          </Field>
          <Field label="Role">
            {(field) => (
              <select {...field} name="role" defaultValue="viewer">
                <RoleOptions />
              </select>
            )}
          </Field>
          <Button type="submit" busy={invite.isPending}>
            Invite
          </Button>
        </div>
        {invite.error && <Problem>{invite.error.message}</Problem>}
        {invite.data && (
          <p role="status">
            {invite.data.email} can now join. {mailed(invite.data.mail)}
          </p>
        )}
        <ul className="soft">
          {ORDER.map((role) => (
            <li key={role}>
              {ROLES[role].name}: {goesOn(ROLES[role].can)}.
            </li>
          ))}
        </ul>
      </form>
    </Panel>
  )
}

function Member({ member, refresh }: { member: Schemas['Member']; refresh: () => Promise<unknown> }) {
  const company = useCompany()
  const you = useSession()?.user.id === member.user_id
  const [role, setRole] = useState(member.role)
  const [removing, setRemoving] = useState(false)
  const params = { path: { organisation_id: company.id, user_id: member.user_id } }
  const change = useMutation({
    mutationFn: () =>
      call(
        api.PUT('/api/v1/organisations/{organisation_id}/members/{user_id}', {
          params,
          body: { role },
        }),
      ),
    onSuccess: refresh,
  })
  const remove = useMutation({
    mutationFn: () =>
      call(api.DELETE('/api/v1/organisations/{organisation_id}/members/{user_id}', { params })),
    onSuccess: refresh,
  })
  return (
    <li>
      <div>
        <strong>{member.email}</strong>
        {you && <span className="soft"> (you)</span>}
        {change.error && <Problem>{change.error.message}</Problem>}
      </div>
      <div className="form-actions">
        <select
          aria-label={`Role of ${member.email}`}
          className="fit"
          value={role}
          onChange={(event) => setRole(event.target.value as Role)}
        >
          <RoleOptions />
        </select>
        {role !== member.role && (
          <Button look="main" busy={change.isPending} onClick={() => change.mutate()}>
            Save role
          </Button>
        )}
        <Button onClick={() => setRemoving(true)}>{you ? 'Leave' : 'Remove'}</Button>
      </div>
      {removing && (
        <Dialog
          title={you ? 'Leave this company?' : `Remove ${member.email}?`}
          close={() => setRemoving(false)}
        >
          <p>
            {you
              ? 'You will no longer see its data. An owner can invite you again.'
              : 'They will no longer see this company. Files they imported stay.'}
          </p>
          {remove.error && <Problem>{remove.error.message}</Problem>}
          <div className="form-actions">
            <Button look="danger" busy={remove.isPending} onClick={() => remove.mutate()}>
              {you ? 'Leave' : 'Remove'}
            </Button>
            <Button onClick={() => setRemoving(false)}>Cancel</Button>
          </div>
        </Dialog>
      )}
    </li>
  )
}
