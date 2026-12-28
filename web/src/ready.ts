import { chosenDays } from './bottlenecks/days'
import { comparePaths } from './Compare'
import { load, recent } from './data'
import { useEffect, useState } from 'react'

const PATIENCE = 700 // ms; a page that takes longer is shown while it still loads

/** What a page reads before it can be shown whole. */
export function needs(route: string): string[] {
  const days = '?days=' + chosenDays(),
    [, kind = '', name = ''] = route.match(/^\/([^/]*)\/?(.*)$/) ?? [],
    id = encodeURIComponent(decode(name))
  switch (kind) {
    case '':
      return ['/api/now', '/api/live?hours=2', '/api/conclusions?days=7']
    case 'time':
      return ['/api/time' + days, '/api/conclusions' + days]
    case 'tokens':
      return ['/api/costs' + days]
    case 'reviews':
      return ['/api/patterns' + days]
    case 'compare':
      return comparePaths()
    case 'reasons':
      return ['/api/reasons']
    case 'find':
      return ['/api/names']
    case 't':
      return ['/api/tickets/' + id]
    case 's':
      return ['/api/session?id=' + id]
    case 'command':
      return ['/api/command?name=' + id + '&days=' + chosenDays()]
    default:
      return []
  }
}

function decode(text: string) {
  try {
    return decodeURIComponent(text)
  } catch {
    return text
  }
}

const missing = (route: string) => needs(route).filter((path) => !recent(path))

/** The route to show: the last one until everything for the new one is there, so that no page is built up in front of
 * the reader. Null while the first page loads. */
export function useReady(asked: string) {
  const [shown, setShown] = useState<string | null>(null),
    there = shown === asked || !missing(asked).length
  useEffect(() => {
    if (there) return setShown(asked)
    let current = true
    const show = () => current && setShown(asked),
      timer = setTimeout(show, PATIENCE)
    // Some paths depend on an earlier answer, so look once more.
    fetchAll(asked)
      .then(() => fetchAll(asked))
      .then(show, show)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [asked, there])
  return there ? asked : shown
}

const fetchAll = (route: string) => Promise.all(missing(route).map((path) => load(path)))

/** Loads a page as soon as the mouse, a finger or the keyboard reaches its link. */
export function useAhead() {
  useEffect(() => {
    const reach = (event: Event) => {
      const link = event.target instanceof Element ? event.target.closest('a[href^="#/"]') : null
      if (link) fetchAll(link.getAttribute('href')!.slice(1)).catch(() => {})
    }
    const signs = ['pointerover', 'pointerdown', 'focusin']
    signs.forEach((sign) => document.addEventListener(sign, reach, { passive: true }))
    return () => signs.forEach((sign) => document.removeEventListener(sign, reach))
  }, [])
}
