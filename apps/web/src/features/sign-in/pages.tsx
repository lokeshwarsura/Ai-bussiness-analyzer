import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { useSession } from '../../app/session'
import { Loading } from '../../components/basics'
import { auth } from '../../lib/session'
import { Frame, SignInForm } from './form'

const here = (path: string) => window.location.origin + path

// Read once: the sign-in client tidies the address after it has used the link.
const linkFailed = /[?&#]error(_code)?=/.test(window.location.search + window.location.hash)

export function SignIn() {
  const session = useSession()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? '/'
  if (session) return <Navigate to={from} replace />
  return (
    <Frame title="Sign in">
      <SignInForm
        ask={['email', 'password']}
        action="Sign in"
        send={(values) => auth.signInWithPassword(values)}
      />
      <p>
        <Link to="/forgot-password">Forgot your password?</Link>
      </p>
      <p>
        New here? <Link to="/sign-up">Create an account</Link>
      </p>
    </Frame>
  )
}

export function SignUp() {
  const session = useSession()
  const [sentTo, setSentTo] = useState<string>()
  if (session) return <Navigate to="/" replace />
  if (sentTo) {
    return (
      <Frame title="Check your email">
        <p>
          We sent a link to <strong>{sentTo}</strong>. Open it to confirm your address and finish
          creating your account.
        </p>
        <p>
          Nothing there? Look in your spam folder. If you already have an account, no email is sent:{' '}
          <Link to="/sign-in">sign in</Link> or <Link to="/forgot-password">reset your password</Link>
          .
        </p>
      </Frame>
    )
  }
  return (
    <Frame title="Create an account">
      <p>See your sales figures, and trace each one back to your own files.</p>
      <SignInForm
        ask={['email', 'new-password']}
        action="Create account"
        send={(values) =>
          auth.signUp({ ...values, options: { emailRedirectTo: here('/confirmed') } })
        }
        done={(values) => setSentTo(values.email)}
      />
      <p>
        Have an account? <Link to="/sign-in">Sign in</Link>
      </p>
    </Frame>
  )
}

export function ForgotPassword() {
  const [sentTo, setSentTo] = useState<string>()
  if (sentTo) {
    return (
      <Frame title="Check your email">
        <p>
          If <strong>{sentTo}</strong> has an account, we sent it a link to choose a new password.
          Open the link in this browser.
        </p>
      </Frame>
    )
  }
  return (
    <Frame title="Reset your password">
      <SignInForm
        ask={['email']}
        action="Send the link"
        send={({ email }) =>
          auth.resetPasswordForEmail(email, { redirectTo: here('/new-password') })
        }
        done={(values) => setSentTo(values.email)}
      />
      <p>
        <Link to="/sign-in">Back to sign in</Link>
      </p>
    </Frame>
  )
}

/** The end of the link in the "reset your password" email. */
export function NewPassword() {
  const session = useSession()
  const navigate = useNavigate()
  if (session === undefined) return <Loading label="Checking your link" />
  if (session === null) {
    return (
      <Frame title="This link cannot be used here">
        <p>
          It has expired, was used before, or was opened in another browser than the one that asked
          for it.
        </p>
        <Link className="button button-main" to="/forgot-password">
          Send a new link
        </Link>
      </Frame>
    )
  }
  return (
    <Frame title="Choose a new password">
      <p>For {session.user.email}. Other devices will be signed out.</p>
      <SignInForm
        ask={['new-password']}
        action="Save password"
        send={async ({ password }) => {
          const result = await auth.updateUser({ password })
          if (!result.error) await auth.signOut({ scope: 'others' })
          return result
        }}
        done={() => void navigate('/', { replace: true })}
      />
    </Frame>
  )
}

/** The end of the link in the "confirm your email" email. */
export function Confirmed() {
  const session = useSession()
  if (session === undefined) return <Loading label="Checking your link" />
  if (session) return <Navigate to="/" replace />
  if (linkFailed) {
    return (
      <Frame title="This link no longer works">
        <p>It has expired or was used before. If you confirmed your email already, sign in.</p>
        <p>
          <Link className="button button-main" to="/sign-in">
            Sign in
          </Link>
        </p>
        <p>
          Otherwise <Link to="/sign-up">create the account again</Link> to get a new link.
        </p>
      </Frame>
    )
  }
  return (
    <Frame title="Your email is confirmed">
      <p>Sign in to continue.</p>
      <Link className="button button-main" to="/sign-in">
        Sign in
      </Link>
    </Frame>
  )
}
