import { useEffect, useState, type ComponentType } from 'react'
import { useRouteError } from 'react-router'
import { Empty, Loading } from '../components/basics'

const RELOADED = 'analyzer-reloaded'
const PAUSE = 60_000

class FileGone extends Error {}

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

/**
 * After an update the files of the old version are gone, and whoever still has it
 * open asks for one of them. A reload brings the new version. Not twice in a row:
 * if it did not help, the reason is another one.
 */
export function Crashed() {
  const error = useRouteError()
  const [reloading] = useState(
    () =>
      error instanceof FileGone &&
      navigator.onLine &&
      Date.now() - Number(sessionStorage.getItem(RELOADED)) > PAUSE,
  )
  useEffect(() => {
    console.error(error)
    if (!reloading) return
    sessionStorage.setItem(RELOADED, String(Date.now()))
    window.location.reload()
  }, [error, reloading])

  if (reloading) return <Loading label="Opening the page" />
  return (
    <main className="alone">
      <Empty title="This screen stopped working">
        <p>Your data is safe. Reload the page to try again.</p>
        <a className="button button-main" href={window.location.href}>
          Reload
        </a>
      </Empty>
    </main>
  )
}
