import { StrictMode, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { AllPage } from './All'
import { BottlenecksPage } from './bottlenecks/Bottlenecks'
import { CommandPage } from './bottlenecks/CommandPage'
import { ComparePage } from './Compare'
import { put, useData, useRoute, useVisit } from './data'
import { FindPage } from './FindPage'
import { LivePage } from './live/Live'
import { Waiting } from './parts'
import { ReasonsPage } from './Reasons'
import { Notify } from './Side'
import { Safe } from './Safe'
import { SessionPage } from './SessionPage'
import { StoryPage } from './Story'
import { CODE, ONLINE } from './online'
import { useAhead, useReady } from './ready'
import { Theme } from './Theme'
import './style.css'
import type { Now } from './types'

const pages = [
    ['/', 'Live'],
    ['/all', 'Tickets'],
    ['/time', 'Bottlenecks'],
    ['/compare', 'Compare'],
  ] as const,
  renamed: Record<string, string> = { '/costs': '/tokens', '/patterns': '/reviews', '/bottlenecks': '/time' },
  bottlenecks = ['/time', '/tokens', '/reviews']

function App() {
  const asked = useRoute(),
    next = renamed[asked] ?? asked,
    ready = useReady(next),
    route = ready ?? next,
    { data, error, again } = useData<Now>('/api/now'),
    main = useRef<HTMLElement>(null),
    before = useRef(route),
    [, tick] = useState(0)
  const ticket = route.match(/^\/t\/([A-Z]+-\d+)$/)?.[1],
    command = route.match(/^\/command\/(.+)$/)?.[1],
    session = route.match(/^\/s\/(.+)$/)?.[1],
    asking = route.match(/^\/find(?:\/(.*))?$/),
    name =
      ticket ??
      (session && 'Conversation') ??
      (asking && 'Search') ??
      (command && decodeURIComponent(command)) ??
      (route === '/reasons'
        ? 'Reasons'
        : bottlenecks.includes(route)
          ? 'Bottlenecks'
          : pages.find((p) => p[0] === route)?.[1]),
    alerts = data?.attention.length ?? 0
  useEffect(() => {
    document.title =
      (alerts ? `(${alerts}) ` : '') + (name && name !== 'Live' ? name + ' - ' : '') + 'Agent factory'
  }, [name, alerts])
  useEffect(() => {
    const slash = (event: KeyboardEvent) => {
      const at = event.target as HTMLElement
      if (event.key !== '/' || event.ctrlKey || event.metaKey || /^(INPUT|SELECT|TEXTAREA)$/.test(at.tagName))
        return
      event.preventDefault()
      location.hash = '#/find'
    }
    addEventListener('keydown', slash)
    return () => removeEventListener('keydown', slash)
  }, [])
  useEffect(() => {
    if (before.current !== route) {
      before.current = route
      scrollTo(0, 0)
      if (!route.startsWith('/find')) main.current?.focus({ preventScroll: true })
    }
  }, [route])
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 30000)
    return () => clearInterval(timer)
  }, []) // keeps "5 minutes ago" true
  const [stopped, setStopped] = useState(false),
    stop = () =>
      put('/api/stop', undefined, 'POST').then(
        () => setStopped(true),
        () => setStopped(true),
      )
  useVisit(data?.imported_at)
  useAhead()
  const bare = !!data?.imported_at && !data.tickets.length // only session logs: nothing to list or compare by ticket
  const old = data?.imported_at && Date.now() - Date.parse(data.imported_at) > 5 * 60000
  if (stopped)
    return (
      <main>
        <h1>The dashboard has stopped</h1>
        <p className="big">You can close this tab. To start it again, run the same command as before.</p>
      </main>
    )
  return (
    <>
      <header>
        <a className="home" href="#/">
          Agent factory
        </a>
        <nav aria-label="Pages">
          {pages
            .filter(([to]) => !bare || (to !== '/all' && to !== '/compare'))
            .map(([to, label]) => (
              <a
                key={to}
                href={'#' + to}
                aria-current={
                  route === to ||
                  (to === '/time' && (bottlenecks.includes(route) || route === '/reasons' || command)) ||
                  (to === '/all' && ticket)
                    ? 'page'
                    : undefined
                }
              >
                {label}
              </a>
            ))}
        </nav>
        <p>
          {data?.demo && <b>Made-up data. </b>}
          {error ? 'Not connected' : ''}
        </p>
        <a className="search" href="#/find" aria-current={asking ? 'page' : undefined} title="Search ( / )">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M11 11l3.5 3.5M12 7A5 5 0 1 1 2 7a5 5 0 0 1 10 0Z" />
          </svg>
          <span>Search</span>
        </a>
        <Theme />
      </header>
      <main ref={main} tabIndex={-1}>
        {error && data && (
          <p className="warn" role="alert">
            {error} What you see is the last answer.
          </p>
        )}
        {data?.reading_github && !data.problem && (
          <p className="warn">Reading GitHub for the first time. Its tickets appear in a minute or two.</p>
        )}
        {!error && (data?.problem || old) && (
          <p className="warn" role="alert">
            {data?.problem.includes(' ') ? data.problem : 'The last reading of the records failed'}. This may
            be out of date.
          </p>
        )}
        {(data?.unread ?? 0) >= 20 && (
          <p className="warn">
            {data!.unread.toLocaleString('en')} lines in this week’s logs could not be read, so some numbers
            are too low. A newer version of this app may help.
          </p>
        )}
        <Safe key={route}>
          {data && !data.imported_at ? (
            <>
              <h1>Reading the records for the first time</h1>
              <p className="big">This can take a minute. The page fills in by itself.</p>
            </>
          ) : !ready ? (
            <Waiting error={error} />
          ) : ticket ? (
            <StoryPage key={ticket} id={ticket} />
          ) : command ? (
            <CommandPage key={command} name={decodeURIComponent(command)} />
          ) : session ? (
            <SessionPage key={session} id={decodeURIComponent(session)} />
          ) : asking ? (
            <FindPage asked={decodeURIComponent(asking[1] ?? '')} tickets={data?.tickets ?? []} />
          ) : bottlenecks.includes(route) ? (
            <BottlenecksPage tab={bare && route === '/reviews' ? '/time' : route} bare={bare} />
          ) : route === '/compare' ? (
            <ComparePage />
          ) : route === '/reasons' ? (
            <ReasonsPage />
          ) : route !== '/' && route !== '/all' ? (
            <>
              <h1>There is no such page</h1>
              <p>
                <a href="#/">Go to Live</a>
              </p>
            </>
          ) : !data ? (
            <Waiting error={error} />
          ) : route === '/all' ? (
            <AllPage tickets={data.tickets} />
          ) : (
            <LivePage data={data} again={again} />
          )}
        </Safe>
      </main>
      <footer>
        {data && data.notify !== null && <Notify on={data.notify} changed={again} />}
        {ONLINE ? (
          <a href={CODE}>Use it for your own agents</a>
        ) : (
          <button type="button" className="plain" onClick={stop}>
            Stop the dashboard
          </button>
        )}
        <span className="quiet">Only reads. Never stops an agent.</span>
      </footer>
    </>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
