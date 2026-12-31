import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import type { Schemas } from '../../lib/api'
import { openApp } from '../../test-app'
import { json, shop } from '../../test-data'

afterEach(() => vi.unstubAllGlobals())

type Invitation = Schemas['InvitationSent']

const invitation = (mail: Invitation['mail']): Invitation => ({
  id: 'invitation-1',
  email: 'new@example.test',
  role: 'viewer',
  expires_at: '2026-04-15T09:30:00Z',
  mail,
})

it.each([
  ['sent', 'We sent them an email.'],
  ['waiting', 'We are sending them an email.'],
  ['failed', 'The email could not be sent. Tell them to sign in here with that address.'],
  [null, 'This server does not send emails. Tell them to sign in here with that address.'],
] as const)('says what happened to the email of an invitation: %s', async (mail, words) => {
  openApp({ ...shop, role: 'owner' }, '/settings', {
    '/people': () => json({ members: [], invitations: [invitation(mail)] }),
  })
  expect(await screen.findByText(words, { exact: false })).toBeVisible()
})

it('tells the owner what to do after an invitation', async () => {
  openApp({ ...shop, role: 'owner' }, '/settings', {
    '/people': () => json({ members: [], invitations: [] }),
    '/invitations': () => json(invitation(null)),
  })
  await userEvent.type(await screen.findByLabelText('Email'), 'new@example.test')
  await userEvent.click(screen.getByRole('button', { name: 'Invite' }))
  await waitFor(() =>
    expect(screen.getByText(/new@example.test can now join/)).toHaveTextContent(
      'Tell them to sign in here with that address.',
    ),
  )
})
