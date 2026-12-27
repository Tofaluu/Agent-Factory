import { useCallback, useEffect, useState } from 'react'

export async function ask<T>(path: string, options?: RequestInit): Promise<T> {
  let answer: Response
  try { answer = await fetch(path, options) } catch { throw new Error('The dashboard is not running. Start it with the Agent factory shortcut on your desktop.') }
  if (!answer.ok) throw new Error(answer.status === 404 ? 'That was not found in the records.' : 'The dashboard could not read its database.')
  return answer.json() as Promise<T>
}

export const put = <T,>(path: string, what?: unknown, method = 'PUT') => ask<T>(path, { method, headers: { 'content-type': 'application/json', 'x-dashboard': '1' }, body: what === undefined ? undefined : JSON.stringify(what) })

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
      ask<T>(path).then(
        data => { if (!current) return; const text = JSON.stringify(data); setError(null); setGot(old => (old?.path === path && old.text === text ? old : { path, text, data })) },
        (e: Error) => { if (current) setError({ path, message: e.message }) })
    }
    read(); const timer = setInterval(read, every); document.addEventListener('visibilitychange', read)
    return () => { current = false; clearInterval(timer); document.removeEventListener('visibilitychange', read) }
  }, [path, turn, every])
  return { data: got && got.path === path ? got.data : null, error: error && error.path === path ? error.message : '', again: useCallback(() => setTurn(n => n + 1), []) }
}

/** The part of the address after #, such as /t/C-042. */
export function useRoute() {
  const read = () => { try { return decodeURI(location.hash.slice(1)) || '/' } catch { return 'unreadable' } }
  const [route, setRoute] = useState(read)
  useEffect(() => { const change = () => setRoute(read()); addEventListener('hashchange', change); return () => removeEventListener('hashchange', change) }, [])
  return route
}
