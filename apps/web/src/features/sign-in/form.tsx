import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { AuthError } from '@supabase/auth-js'
import { Button, Field, Problem } from '../../components/basics'
import { Brand, TracedDrawing } from '../../components/brand'
import { PRODUCT } from '../../lib/product'
import { signInProblem } from '../../lib/session'

/** The page around every screen outside a company. */
export function Frame({ title, children }: { title: string; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null)
  const last = useRef(title)
  // The form was replaced by its result, so read the result out.
  useEffect(() => {
    if (last.current !== title) heading.current?.focus()
    last.current = title
  }, [title])
  return (
    <div className="entry">
      <header className="cover">
        <Brand />
        <div className="cover-body">
          <TracedDrawing />
          <p className="cover-title">Every number can show you where it came from.</p>
          <p>
            Bring your sales as Excel or CSV. Press any figure to see the rows of your own files
            behind it.
          </p>
        </div>
      </header>
      <main>
        <title>{`${title}, ${PRODUCT}`}</title>
        <h1 ref={heading} tabIndex={-1}>
          {title}
        </h1>
        {children}
      </main>
    </div>
  )
}

type Values = { email: string; password: string }

type Props = {
  ask: ('email' | 'password' | 'new-password')[]
  action: string
  email?: string
  send: (values: Values) => Promise<{ error: AuthError | null }>
  done?: (values: Values) => void
}

/** Email and password go to the sign-in service, never to our own API. */
export function SignInForm({ ask, action, email, send, done }: Props) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string>()
  const fresh = ask.includes('new-password')

  async function submit(form: FormData) {
    const values = {
      email: String(form.get('email') ?? '').trim(),
      password: String(form.get('password') ?? ''),
    }
    setBusy(true)
    setProblem(undefined)
    const { error } = await send(values)
    setBusy(false)
    if (error) setProblem(signInProblem(error))
    else done?.(values)
  }

  return (
    <form
      className="form"
      onSubmit={(event) => {
        event.preventDefault()
        void submit(new FormData(event.currentTarget))
      }}
    >
      {ask.includes('email') && (
        <Field label="Email">
          {(field) => (
            <input
              {...field}
              name="email"
              type="email"
              autoComplete="email"
              required
              defaultValue={email}
            />
          )}
        </Field>
      )}
      {(ask.includes('password') || fresh) && (
        <Field
          label={fresh && !ask.includes('email') ? 'New password' : 'Password'}
          hint={fresh ? 'At least 10 characters.' : undefined}
        >
          {(field) => (
            <input
              {...field}
              name="password"
              type="password"
              autoComplete={fresh ? 'new-password' : 'current-password'}
              minLength={fresh ? 10 : undefined}
              required
            />
          )}
        </Field>
      )}
      {problem && <Problem>{problem}</Problem>}
      <Button type="submit" look="main" busy={busy}>
        {action}
      </Button>
    </form>
  )
}
