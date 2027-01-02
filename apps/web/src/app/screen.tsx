import { useEffect, type ComponentType } from 'react'
import { Outlet, useNavigation, useRouteError } from 'react-router'
import { Button, Empty, Loading } from '../components/basics'
import { useLook } from '../lib/preferences'
import { useWaking } from '../lib/server'

const RELOADED = 'analyzer-reloaded'
const PAUSE = 60_000

/**
 * After an update the files of the old version are gone, and whoever still has it
 * open asks for one of them. A reload brings the new version. Not twice in a row:
 * if it did not help, the reason is another one.
 */
class FileGone extends Error {
  reload = navigator.onLine && notJustNow()
}

function notJustNow() {
  try {
    if (Date.now() - Number(sessionStorage.getItem(RELOADED)) < PAUSE) return false
    sessionStorage.setItem(RELOADED, String(Date.now()))
    return true
  } catch {
    // The browser keeps no notes for us, so we could not stop a second time.
    return false
  }
}

/** A screen is fetched when somebody opens it, so the first one is there sooner. */
export function screen<Name extends string>(
  file: () => Promise<Record<Name, ComponentType>>,
  name: Name,
) {
  return async () => {
    try {
      return { Component: (await file())[name] }
    } catch (cause) {
      throw new FileGone('The file of this screen did not load', { cause })
    }
  }
}

/** On a free plan the server sleeps when nobody uses it. */
function Waking() {
  if (!useWaking()) return null
  return (
    <p className="waking" role="status">
      <strong>The server is starting.</strong> It rests when nobody uses it, and needs about a
      minute. This page goes on by itself.
    </p>
  )
}

/** Every page, and a sign that the next one is on its way. */
export function Pages() {
  useLook()
  const { state } = useNavigation()
  return (
    <>
      <Waking />
      {state === 'loading' && (
        <p className="opening" role="status">
          <span className="visually-hidden">Opening the page</span>
        </p>
      )}
      <Outlet />
    </>
  )
}

/** `inside` the frame of a company there already is a main part. */
export function Crashed({ inside }: { inside?: boolean }) {
  const error = useRouteError()
  const reloading = error instanceof FileGone && error.reload
  useEffect(() => {
    console.error(error)
    if (reloading) window.location.reload()
  }, [error, reloading])

  if (reloading) return <Loading label="Opening the page" />
  const message = (
    <Empty whole title="This screen stopped working">
      <p>Your data is safe. Reload the page to try again.</p>
      <Button look="main" onClick={() => window.location.reload()}>
        Reload
      </Button>
    </Empty>
  )
  return inside ? message : <main className="alone">{message}</main>
}
