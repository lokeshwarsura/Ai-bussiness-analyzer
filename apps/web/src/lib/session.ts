import { GoTrueClient } from '@supabase/auth-js'

// The sign-in service. Locally it sits behind the same address as this page.
// With a hosted Supabase project, set both variables when building.
const url = import.meta.env.VITE_AUTH_URL ?? `${window.location.origin}/auth/v1`
const key = import.meta.env.VITE_AUTH_KEY

export const auth = new GoTrueClient({
  url,
  headers: key ? { apikey: key } : {},
  storageKey: 'analyzer-session',
  flowType: 'pkce',
  detectSessionInUrl: true,
  autoRefreshToken: true,
  persistSession: true,
})

/** Messages from the service, in the product's words. */
export function signInProblem(error: { code?: string; message: string }): string {
  switch (error.code) {
    case 'invalid_credentials':
      return 'That email and password do not match.'
    case 'email_not_confirmed':
      return 'Confirm your email first. Use the link we sent you.'
    case 'weak_password':
      return 'Use at least 10 characters for the password.'
    case 'same_password':
      return 'Choose a password you have not used here before.'
    case 'over_email_send_rate_limit':
    case 'over_request_rate_limit':
      return 'Too many attempts. Wait a minute and try again.'
    case 'email_address_invalid':
    case 'validation_failed':
      return 'Check the email address.'
    default:
      return 'Sign-in is not available right now. Try again in a moment.'
  }
}
