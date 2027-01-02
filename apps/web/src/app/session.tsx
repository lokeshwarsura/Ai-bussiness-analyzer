import { createContext, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { Session } from '@supabase/auth-js'
import { useQueryClient } from '@tanstack/react-query'
import { Navigate, Outlet, useLocation } from 'react-router'
import { Loading } from '../components/basics'
import { auth } from '../lib/session'

/** undefined while we find out, null when signed out. */
const SessionContext = createContext<Session | null | undefined>(undefined)

export const useSession = () => useContext(SessionContext)

export function SessionProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient()
  const [session, setSession] = useState<Session | null>()
  const person = useRef<string | undefined>(undefined)

  useEffect(() => {
    const { data } = auth.onAuthStateChange((_event, next) => {
      // The next person on this computer must not see the last one's data.
      if (person.current !== next?.user.id) queries.clear()
      person.current = next?.user.id
      setSession(next)
    })
    return () => data.subscription.unsubscribe()
  }, [queries])

  return <SessionContext value={session}>{children}</SessionContext>
}

export function RequireSession() {
  const session = useSession()
  const location = useLocation()
  if (session === undefined) return <Loading label="Signing in" />
  if (session === null) {
    const from = location.pathname + location.search
    return (
      <>
        {/* Until the file of that screen is here. */}
        <Loading label="Opening the sign-in page" />
        <Navigate to="/sign-in" replace state={{ from }} />
      </>
    )
  }
  return <Outlet />
}
