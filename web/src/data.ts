import { answer, ONLINE } from './online'
import { useCallback, useEffect, useRef, useState } from 'react'

export async function ask<T>(path: string, options?: RequestInit): Promise<T> {
  if (ONLINE) return (await answer(path, options)) as T
  let got: Response
  try {
    got = await fetch(path, options)
  } catch {
    throw new Error('The dashboard is not running. Start it with the Agent factory shortcut on your desktop.')
  }
  if (!got.ok)
    throw new Error(
      got.status === 404
        ? 'That was not found in the records.'
        : 'The dashboard could not read its database.',
    )
  return got.json() as Promise<T>
}

export const put = <T>(path: string, what?: unknown, method = 'PUT') =>
  ask<T>(path, {
    method,
    headers: { 'content-type': 'application/json', 'x-dashboard': '1' },
    body: what === undefined ? undefined : JSON.stringify(what),
  }).then((done) => {
    changes++
    answers.clear()
    going.clear()
    return done
  })

interface Got {
  text: string
  data: unknown
  at: number
}
const answers = new Map<string, Got>(),
  going = new Map<string, Promise<unknown>>(),
  MANY = 80
let changes = 0 // an answer that was asked for before a change is not kept

/** An answer from a moment ago, so that a page that was open before comes back at once. What agents do now is old sooner. */
export function recent(path: string) {
  const got = answers.get(path),
    lasts = path.startsWith('/api/live') ? 20000 : 5 * 60000
  return got && Date.now() - got.at < lasts ? got : null
}

/** Asks once, also when several parts of a page want the same. */
export function load<T>(path: string): Promise<T> {
  const same = going.get(path)
  if (same) return same as Promise<T>
  const before = changes,
    asked = ask<T>(path)
      .then((data) => {
        if (before === changes) {
          answers.delete(path)
          answers.set(path, { text: JSON.stringify(data), data, at: Date.now() })
          if (answers.size > MANY) answers.delete(answers.keys().next().value!)
        }
        return data
      })
      .finally(() => {
        if (going.get(path) === asked) going.delete(path)
      })
  going.set(path, asked)
  return asked
}

/** Reads a path now and every few seconds; no path, no reading. While refreshing, or if a refresh fails, the last good answer stays. */
export function useData<T>(path: string | null, every = 15000) {
  const [got, setGot] = useState<{ path: string; text: string; data: T } | null>(null)
  const [error, setError] = useState<{ path: string; message: string } | null>(null)
  const [turn, setTurn] = useState(0)
  useEffect(() => {
    if (!path) return
    let current = true
    const read = () => {
      if (document.hidden) return
      load<T>(path).then(
        (data) => {
          if (!current) return
          const text = JSON.stringify(data)
          setError(null)
          setGot((old) => (old?.path === path && old.text === text ? old : { path, text, data }))
        },
        (e: Error) => {
          if (current) setError({ path, message: e.message })
        },
      )
    }
    read()
    const timer = setInterval(read, every)
    document.addEventListener('visibilitychange', read)
    return () => {
      current = false
      clearInterval(timer)
      document.removeEventListener('visibilitychange', read)
    }
  }, [path, turn, every])
  const have = got && got.path === path ? got : path ? recent(path) : null
  return {
    data: have ? (have.data as T) : null,
    error: error && error.path === path ? error.message : '',
    again: useCallback(() => setTurn((n) => n + 1), []),
  }
}

const REST = 5 * 60000,
  signs = ['pointermove', 'pointerdown', 'keydown', 'wheel', 'visibilitychange']

/** Tells the server that the reader is here: after a rest, and at each import while they use the page. A page left open alone is not a visit. */
export function useVisit(imported: string | null | undefined) {
  const last = useRef(document.hidden ? 0 : Date.now())
  useEffect(() => {
    if (!imported) return
    const tell = () => {
      put('/api/visit', {}).catch(() => {})
    }
    const here = () => {
      if (document.hidden) return
      const rested = Date.now() - last.current > REST
      last.current = Date.now()
      if (rested) tell()
    }
    if (!document.hidden && Date.now() - last.current < REST) tell()
    signs.forEach((s) => document.addEventListener(s, here, { passive: true }))
    return () => signs.forEach((s) => document.removeEventListener(s, here))
  }, [imported])
}

/** The part of the address after #, such as /t/C-042. */
export function useRoute() {
  const read = () => {
    try {
      return decodeURI(location.hash.slice(1)) || '/'
    } catch {
      return 'unreadable'
    }
  }
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const change = () => setRoute(read())
    addEventListener('hashchange', change)
    return () => removeEventListener('hashchange', change)
  }, [])
  return route
}
